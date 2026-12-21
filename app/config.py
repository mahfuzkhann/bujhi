"""Central configuration for Bujhi.

All tunable limits live here so they are easy to find. Secrets (the Gemini API
key) and the model name are read from environment variables only. They are
never hardcoded and never logged.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Reads a local .env file if present. Real environment variables win over it.
load_dotenv(BASE_DIR / ".env")

CONTENT_PATH = BASE_DIR / "content.json"
DEMO_CACHE_PATH = BASE_DIR / "demo_cache.json"
STATIC_DIR = BASE_DIR / "static"

# --- Limits required by the project brief -----------------------------------
MAX_ANSWER_CHARS = 1200              # backend validation is authoritative
GEMINI_TIMEOUT_SECONDS = 20          # per attempt
GEMINI_RETRIES = 1                   # one retry, never more
GEMINI_RETRY_DELAY_SECONDS = 1.0
RATE_LIMIT_MAX_REQUESTS = 20         # per IP ...
RATE_LIMIT_WINDOW_SECONDS = 60       # ... per minute
CACHE_MAX_ENTRIES = 500              # in-memory only, never written to disk

# Exact text the brief requires when the live API cannot be used.
FALLBACK_NOTICE = "Live AI is busy, showing a saved example."
# Shown instead when the server-wide live-question budget is used up.
LIMIT_NOTICE = "The live AI limit for this demo has been reached, showing a saved example."

# Server-wide cap on live Gemini requests (see app/usage_limit.py). Override with
# the LIVE_QUESTION_LIMIT environment variable.
LIVE_QUESTION_LIMIT_DEFAULT = 30


def _read_env(name: str) -> str | None:
    """Return a cleaned environment variable, or None if unset or a placeholder."""
    value = os.getenv(name, "").strip()
    if not value or value.lower().startswith("your_"):
        return None
    return value


def get_gemini_api_key() -> str | None:
    return _read_env("GEMINI_API_KEY")


def get_gemini_model() -> str | None:
    return _read_env("GEMINI_MODEL")


def get_live_question_limit() -> int:
    """How many live Gemini requests the whole server may make in total.

    Read from LIVE_QUESTION_LIMIT (a whole number, 0 or more). 0 turns live AI
    off completely. A missing or invalid value falls back to the default (30).
    """
    raw = os.getenv("LIVE_QUESTION_LIMIT", "").strip()
    try:
        value = int(raw)
    except ValueError:
        return LIVE_QUESTION_LIMIT_DEFAULT
    return value if value >= 0 else LIVE_QUESTION_LIMIT_DEFAULT


def trust_proxy_headers() -> bool:
    """True only when the operator says a trusted reverse proxy is in front."""
    return os.getenv("TRUST_PROXY_HEADERS", "").strip().lower() in {"1", "true", "yes"}