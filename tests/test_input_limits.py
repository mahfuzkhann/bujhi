"""Input validation (length, type, range) and per-IP rate limiting at the API boundary."""
import pytest

from app.config import MAX_ANSWER_CHARS
from app.rate_limit import RateLimiter
from app.schemas import clean_answer
from tests.conftest import body, diag_json


# ------------------------------------------------------ clean_answer
def test_answer_is_trimmed():
    assert clean_answer("  hello  ") == "hello"


def test_answer_at_the_limit_is_accepted():
    assert len(clean_answer("a" * MAX_ANSWER_CHARS)) == MAX_ANSWER_CHARS


def test_limit_is_1200_characters():
    assert MAX_ANSWER_CHARS == 1200


def test_answer_over_the_limit_is_rejected_with_a_clear_message():
    with pytest.raises(ValueError, match="1200"):
        clean_answer("a" * (MAX_ANSWER_CHARS + 1))


def test_padding_spaces_do_not_count_toward_the_limit():
    assert clean_answer(" " * 500 + "a" * MAX_ANSWER_CHARS + " " * 500) == "a" * MAX_ANSWER_CHARS


@pytest.mark.parametrize("empty", ["", "   ", "\n\t "])
def test_empty_answer_is_rejected(empty):
    with pytest.raises(ValueError):
        clean_answer(empty)


@pytest.mark.parametrize("not_text", [None, 5, ["a"], {"a": 1}])
def test_non_text_answer_is_rejected(not_text):
    with pytest.raises(ValueError):
        clean_answer(not_text)


def test_bangla_text_is_counted_in_characters():
    assert len(clean_answer("আ" * MAX_ANSWER_CHARS)) == MAX_ANSWER_CHARS
    with pytest.raises(ValueError):
        clean_answer("আ" * (MAX_ANSWER_CHARS + 1))


# --------------------------------------------------------- the API
def test_backend_accepts_an_answer_of_exactly_1200_characters(make_client, install_fake):
    install_fake(diag_json(evidence=""))
    response = make_client().post("/api/diagnose", json=body(twist_answer="a" * 1200))
    assert response.status_code == 200 and response.json()["source"] == "live"


def test_backend_rejects_an_answer_of_1201_characters(make_client, install_fake):
    fake = install_fake(diag_json())
    response = make_client().post("/api/diagnose", json=body(twist_answer="a" * 1201))
    assert response.status_code == 422
    assert "1200" in response.json()["detail"]
    assert fake.calls == 0                                     # rejected before any AI call
    assert "aaaa" not in response.text                         # the answer is never echoed back


def test_backend_rejects_an_overlong_recall_answer(make_client, install_fake):
    install_fake(diag_json())
    assert make_client().post("/api/diagnose", json=body(recall_answer="b" * 1201)).status_code == 422


@pytest.mark.parametrize("field", ["recall_answer", "twist_answer"])
def test_backend_rejects_blank_answers(make_client, install_fake, field):
    install_fake(diag_json())
    response = make_client().post("/api/diagnose", json=body(**{field: "   "}))
    assert response.status_code == 422


@pytest.mark.parametrize("bad_confidence", [0, 6, -1, 3.5, "4", True, None])
def test_backend_rejects_invalid_confidence(make_client, install_fake, bad_confidence):
    install_fake(diag_json())
    assert make_client().post("/api/diagnose", json=body(confidence=bad_confidence)).status_code == 422


def test_backend_rejects_an_unknown_language(make_client, install_fake):
    install_fake(diag_json())
    assert make_client().post("/api/diagnose", json=body(language="fr")).status_code == 422


def test_backend_rejects_unexpected_fields(make_client, install_fake):
    install_fake(diag_json())
    assert make_client().post("/api/diagnose", json=body(verdict="understood")).status_code == 422


def test_backend_rejects_missing_fields(make_client, install_fake):
    install_fake(diag_json())
    data = body()
    del data["confidence"]
    assert make_client().post("/api/diagnose", json=data).status_code == 422


def test_backend_rejects_mismatched_question_ids(make_client, install_fake):
    install_fake(diag_json())
    response = make_client().post("/api/diagnose", json=body(recall_question_id="R2"))   # R2 belongs to C2
    assert response.status_code == 400


def test_hint_endpoint_rejects_an_overlong_answer(make_client, install_fake):
    install_fake('{"hints": ["a"]}')
    payload = dict(concept_id="C5", twist_question_id="T5a", twist_answer="x" * 1201, language="en")
    assert make_client().post("/api/hint", json=payload).status_code == 422


# ------------------------------------------------------ rate limiting
def test_rate_limiter_blocks_after_the_limit_and_recovers():
    now = [0.0]
    limiter = RateLimiter(max_requests=3, window_seconds=60, clock=lambda: now[0])
    assert [limiter.check("a")[0] for _ in range(3)] == [True, True, True]
    allowed, retry_after = limiter.check("a")
    assert allowed is False and 1 <= retry_after <= 60
    assert limiter.check("b")[0] is True            # other clients are unaffected
    now[0] = 61.0
    assert limiter.check("a")[0] is True            # the window has passed


def test_default_limit_is_20_per_minute():
    limiter = RateLimiter()
    assert (limiter.max_requests, limiter.window_seconds) == (20, 60)


def test_api_returns_429_with_retry_after(make_client, install_fake):
    install_fake(diag_json())
    client = make_client()
    client.app.state.limiter = RateLimiter(max_requests=2, window_seconds=60)
    assert [client.post("/api/diagnose", json=body()).status_code for _ in range(2)] == [200, 200]
    blocked = client.post("/api/diagnose", json=body())
    assert blocked.status_code == 429 and "Retry-After" in blocked.headers


def test_forwarded_header_is_ignored_unless_trusted(make_client, install_fake, monkeypatch):
    install_fake(diag_json())
    client = make_client()
    client.app.state.limiter = RateLimiter(max_requests=1, window_seconds=60)
    assert client.post("/api/diagnose", json=body(), headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 200
    assert client.post("/api/diagnose", json=body(), headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 429


def test_forwarded_header_is_used_behind_a_trusted_proxy(make_client, install_fake, monkeypatch):
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
    install_fake(diag_json())
    client = make_client()
    client.app.state.limiter = RateLimiter(max_requests=1, window_seconds=60)
    first = client.post("/api/diagnose", json=body(), headers={"X-Forwarded-For": "1.1.1.1, 10.0.0.1"})
    other = client.post("/api/diagnose", json=body(), headers={"X-Forwarded-For": "2.2.2.2"})
    again = client.post("/api/diagnose", json=body(), headers={"X-Forwarded-For": "1.1.1.1"})
    assert (first.status_code, other.status_code, again.status_code) == (200, 200, 429)