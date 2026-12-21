"""Thin wrapper around the official Google Gen AI SDK (google-genai).

Responsibilities: build the client, call the model with a JSON schema at
temperature 0, enforce the 20-second timeout, retry once, and never log
student text or the API key.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any, Callable, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel

from app import config
from app.usage_limit import LiveBudget

logger = logging.getLogger("bujhi.gemini")

T = TypeVar("T")


class ModelOutputError(ValueError):
    """The model replied but its output was unusable.

    The message is a short machine code (for example 'not_json'), never student text.
    """


class LiveAIUnavailable(Exception):
    """Live AI could not be used. `reason` is 'not_configured' or 'unavailable'."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


_client_lock = threading.Lock()
_client: genai.Client | None = None
_client_key: str | None = None


def _get_client(api_key: str) -> genai.Client:
    global _client, _client_key
    with _client_lock:
        if _client is None or _client_key != api_key:
            _client = genai.Client(
                api_key=api_key,
                # The SDK expects milliseconds here.
                http_options=types.HttpOptions(timeout=int(config.GEMINI_TIMEOUT_SECONDS * 1000)),
            )
            _client_key = api_key
        return _client


def is_configured() -> bool:
    """True when both GEMINI_API_KEY and GEMINI_MODEL are set to real values."""
    return bool(config.get_gemini_api_key() and config.get_gemini_model())


def _accepts_temperature(model: str) -> bool:
    """Gemini 3.6 Flash ignores custom temperature (Google's model documentation),
    so we do not send one. Other models get temperature 0 for steadier diagnoses."""
    return not model.lower().startswith("gemini-3.6")


def request_text(*, system_instruction: str, user_prompt: str, response_schema: type[BaseModel]) -> str:
    """Make ONE attempt and return the raw JSON text. Raises on any failure."""
    api_key = config.get_gemini_api_key()
    model = config.get_gemini_model()
    if not api_key or not model:
        raise LiveAIUnavailable("not_configured")

    settings: dict[str, Any] = {
        "system_instruction": system_instruction,
        "response_mime_type": "application/json",
        "response_schema": response_schema,
    }
    if _accepts_temperature(model):
        settings["temperature"] = 0

    client = _get_client(api_key)
    response = client.models.generate_content(
        model=model,
        contents=user_prompt,
        config=types.GenerateContentConfig(**settings),
    )
    text = response.text
    if not text or not text.strip():
        raise ModelOutputError("empty_response")
    return text


def _is_retryable(exc: Exception) -> bool:
    """Retry rate limits, server errors and network problems, not our own mistakes."""
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", None)
        return code == 429 or (isinstance(code, int) and code >= 500)
    return True


def _describe(exc: Exception) -> str:
    """A log-safe description: error type and HTTP code only, never the message text."""
    if isinstance(exc, genai_errors.APIError):
        return f"{type(exc).__name__} code={getattr(exc, 'code', '?')}"
    return type(exc).__name__


def generate_validated(
    *,
    system_instruction: str,
    user_prompt: str,
    response_schema: type[BaseModel],
    parse: Callable[[str], T],
    budget: LiveBudget | None = None,
) -> T:
    """Call Gemini and return parse(raw_text), with at most ONE retry.

    A retry happens after a transient API/network error OR after output that
    `parse` rejects by raising ModelOutputError. If both attempts fail,
    LiveAIUnavailable('unavailable') is raised and the caller falls back to a
    saved example. A successful-looking diagnosis is never invented.

    `budget` is the server-wide live-question limit. One slot is reserved
    before the call and given back if no usable answer was produced, so only
    answers that were actually delivered use up the budget. When the budget is
    empty, LiveAIUnavailable('limit_reached') is raised and Gemini is not called.
    """
    if not is_configured():
        raise LiveAIUnavailable("not_configured")
    if budget is not None and not budget.try_reserve():
        raise LiveAIUnavailable("limit_reached")

    succeeded = False
    problem = "unknown"
    try:
        for attempt in range(config.GEMINI_RETRIES + 1):
            try:
                raw = request_text(
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                    response_schema=response_schema,
                )
                result = parse(raw)
                succeeded = True
                return result
            except LiveAIUnavailable:
                raise
            except ModelOutputError as exc:
                problem = f"bad_model_output:{exc}"
            except Exception as exc:  # noqa: BLE001 - any SDK/network failure is handled the same way
                problem = _describe(exc)
                if not _is_retryable(exc):
                    break
            if attempt < config.GEMINI_RETRIES:
                time.sleep(config.GEMINI_RETRY_DELAY_SECONDS)

        logger.error("Gemini request failed (%s)", problem)
        raise LiveAIUnavailable("unavailable")
    finally:
        if budget is not None and not succeeded:
            budget.refund()


def extract_json(raw_text: str) -> Any:
    """Parse JSON from model text, tolerating markdown fences and stray prose."""
    text = raw_text.strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = text.find(opener), text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue
    raise ModelOutputError("not_json")