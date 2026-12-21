"""Shared test helpers. No test uses a real API key or the network."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app import cache, config, gemini_client
from app.content import load_content
from app.demo import load_demo_library
from app.main import create_app
from app.usage_limit import LiveBudget


@pytest.fixture(scope="session")
def content():
    return load_content()


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    """Fresh caches, no retry delay, and fake credentials for every test."""
    cache.DIAGNOSIS_CACHE.clear()
    cache.HINT_CACHE.clear()
    monkeypatch.setattr(config, "GEMINI_RETRY_DELAY_SECONDS", 0)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.delenv("TRUST_PROXY_HEADERS", raising=False)
    yield


class FakeGemini:
    """Stands in for gemini_client.request_text. Records calls, returns or raises queued outputs.

    When the queue has one item left it is repeated forever.
    """

    def __init__(self, *outputs):
        self.outputs = list(outputs)
        self.calls = 0
        self.last_kwargs: dict = {}

    def __call__(self, **kwargs):
        self.calls += 1
        self.last_kwargs = kwargs
        item = self.outputs.pop(0) if len(self.outputs) > 1 else self.outputs[0]
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def install_fake(monkeypatch):
    def install(*outputs) -> FakeGemini:
        fake = FakeGemini(*outputs)
        monkeypatch.setattr(gemini_client, "request_text", fake)
        return fake

    return install


def diag_json(**overrides) -> str:
    """A valid model reply for T5a; override fields to build variations."""
    data = {
        "recall_correct": True,
        "twist_correct": False,
        "misconception_id": "M2",
        "evidence": "95% likely",
        "explanation": "Think about how common AI-written essays are. Then count the flagged essays.",
        "why": "This may suggest the base rate was overlooked.",
    }
    data.update(overrides)
    return json.dumps(data)


TWIST_ANSWER = "I think a flagged essay is 95% likely to be AI-written."


def body(**overrides) -> dict:
    """A valid /api/diagnose request body for the C5 / T5a pair."""
    data = {
        "concept_id": "C5",
        "recall_question_id": "R5",
        "twist_question_id": "T5a",
        "recall_answer": "P(A|B) = P(A and B) / P(B)",
        "twist_answer": TWIST_ANSWER,
        "confidence": 4,
        "language": "en",
    }
    data.update(overrides)
    return data


@pytest.fixture
def make_client(content):
    def make(budget: LiveBudget | None = None) -> TestClient:
        app = create_app(content=content, demo=load_demo_library(content), budget=budget)
        return TestClient(app)

    return make