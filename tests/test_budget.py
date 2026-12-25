"""The server-wide live-AI budget (default 30): after it is used up, no more Gemini calls."""
import pytest

from app import config
from app.usage_limit import LiveBudget
from tests.conftest import body, diag_json


# ------------------------------------------------------------- unit
def test_default_limit_is_30(monkeypatch):
    monkeypatch.delenv("LIVE_QUESTION_LIMIT", raising=False)
    assert config.get_live_question_limit() == 30


@pytest.mark.parametrize("raw, expected", [("5", 5), ("0", 0), (" 12 ", 12), ("abc", 30), ("", 30), ("-3", 30), ("2.5", 30)])
def test_limit_comes_from_the_environment(monkeypatch, raw, expected):
    monkeypatch.setenv("LIVE_QUESTION_LIMIT", raw)
    assert config.get_live_question_limit() == expected


def test_budget_reserve_refund_and_snapshot():
    budget = LiveBudget(2)
    assert budget.try_reserve() and budget.try_reserve()
    assert budget.try_reserve() is False
    assert budget.snapshot() == {"limit": 2, "used": 2, "remaining": 0}
    budget.refund()
    assert budget.snapshot() == {"limit": 2, "used": 1, "remaining": 1}
    budget.refund(); budget.refund()                       # refunding below zero is harmless
    assert budget.snapshot()["used"] == 0


def test_zero_budget_never_reserves():
    assert LiveBudget(0).try_reserve() is False


def test_negative_budget_is_rejected():
    with pytest.raises(ValueError):
        LiveBudget(-1)


# --------------------------------------------------------------- API
def distinct(n: int) -> dict:
    """A request whose answer text differs per n, so the answer cache cannot serve it."""
    return body(twist_answer=f"Answer number {n}: a flagged essay is 95% likely to be AI-written.")


def test_after_the_limit_gemini_is_not_called_and_a_saved_example_is_shown(make_client, install_fake):
    fake = install_fake(diag_json(evidence=""))
    client = make_client(LiveBudget(2))

    assert client.post("/api/diagnose", json=distinct(1)).json()["source"] == "live"
    assert client.post("/api/diagnose", json=distinct(2)).json()["source"] == "live"
    assert fake.calls == 2

    third = client.post("/api/diagnose", json=distinct(3)).json()
    assert fake.calls == 2                                                    # no further API call
    assert third["source"] == "saved_example"
    assert third["fallback_reason"] == "limit_reached"
    assert third["notice"] == config.LIMIT_NOTICE
    assert third["example"]["id"] == "c5_memorizing"                         # clearly a sample, not the student's answer
    assert third["confidence_sentence"].startswith("The student was")        # worded about the sample, not about the visitor


def test_cached_answers_do_not_use_up_the_budget(make_client, install_fake):
    fake = install_fake(diag_json(evidence=""))
    client = make_client(LiveBudget(1))
    for _ in range(3):
        assert client.post("/api/diagnose", json=distinct(1)).json()["source"] == "live"
    assert fake.calls == 1 and client.get("/api/usage").json() == {"limit": 1, "used": 1, "remaining": 0}


def test_cached_answer_is_still_served_after_the_limit(make_client, install_fake):
    install_fake(diag_json(evidence=""))
    client = make_client(LiveBudget(1))
    client.post("/api/diagnose", json=distinct(1))
    assert client.post("/api/diagnose", json=distinct(2)).json()["source"] == "saved_example"
    assert client.post("/api/diagnose", json=distinct(1)).json()["source"] == "live"   # free: it was cached


def test_failed_requests_give_the_slot_back(make_client, install_fake):
    fake = install_fake(RuntimeError("boom"))
    client = make_client(LiveBudget(5))
    result = client.post("/api/diagnose", json=distinct(1)).json()
    assert result["source"] == "saved_example" and result["fallback_reason"] == "unavailable"
    assert result["notice"] == "Live AI is busy, showing a saved example."
    assert client.get("/api/usage").json()["used"] == 0 and fake.calls == 2   # one retry, no slot kept


def test_not_configured_does_not_use_the_budget(make_client, install_fake, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    fake = install_fake(diag_json())
    client = make_client(LiveBudget(5))
    result = client.post("/api/diagnose", json=distinct(1)).json()
    assert result["fallback_reason"] == "not_configured" and fake.calls == 0
    assert client.get("/api/usage").json()["used"] == 0


def test_limit_zero_turns_live_ai_off(make_client, install_fake):
    fake = install_fake(diag_json())
    result = make_client(LiveBudget(0)).post("/api/diagnose", json=distinct(1)).json()
    assert result["fallback_reason"] == "limit_reached" and fake.calls == 0


def test_hints_share_the_same_budget(make_client, install_fake):
    fake = install_fake('{"hints": ["Look at how many essays are AI-written to begin with."]}')
    client = make_client(LiveBudget(1))
    payload = dict(concept_id="C5", twist_question_id="T5a", twist_answer="my answer", language="en")
    first = client.post("/api/hint", json=payload).json()
    assert first["source"] == "live" and fake.calls == 1
    second = client.post("/api/hint", json={**payload, "twist_answer": "a different answer"}).json()
    assert second["source"] == "saved_example" and second["notice"] == config.LIMIT_NOTICE and fake.calls == 1
    assert second["retest_question_id"] == "T5b" and len(second["hints"]) == 3


def test_question_without_a_saved_example_returns_503_after_the_limit(make_client, install_fake):
    fake = install_fake(diag_json())
    client = make_client(LiveBudget(0))
    response = client.post("/api/diagnose", json=body(
        concept_id="C3", recall_question_id="R3", twist_question_id="T3a", twist_answer="8 out of 40"))
    assert response.status_code == 503 and "limit" in response.json()["detail"].lower() and fake.calls == 0


def test_usage_endpoint(make_client):
    assert make_client(LiveBudget(30)).get("/api/usage").json() == {"limit": 30, "used": 0, "remaining": 30}


def test_demo_and_content_endpoints_need_no_budget_or_key(make_client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY"); monkeypatch.delenv("GEMINI_MODEL")
    client = make_client(LiveBudget(0))
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/content").status_code == 200
    samples = client.get("/api/demo").json()["samples"]
    assert {s["id"] for s in samples} >= {"c5_memorizing", "c5_understood"}