"""Hints: validation of the model's reply and the guard against leaking the final answer."""
import json

import pytest

from app.gemini_client import ModelOutputError
from app.hints import answer_leak_tokens, generate_hints, parse_hints_output, usable_misconception_id
from app.schemas import HintRequest


def test_leak_tokens_are_the_answer_numbers_not_already_in_the_question(content):
    assert answer_leak_tokens(content.questions["T5a"]) == {"28"}
    assert answer_leak_tokens(content.questions["T2a"]) == {"1/2"}
    assert answer_leak_tokens(content.questions["T4a"]) == {"40/100", "0.4"} or "40/100" in answer_leak_tokens(content.questions["T4a"])


def test_a_hint_that_states_the_answer_is_dropped_with_all_later_hints():
    raw = json.dumps({"hints": ["Think about groups.", "So the answer is about 28%.", "Now divide."]})
    assert parse_hints_output(raw, {"28"}) == ["Think about groups."]


def test_bangla_digits_are_checked_too():
    raw = json.dumps({"hints": ["ফলাফল প্রায় ২৮ শতাংশ।"]})
    with pytest.raises(ModelOutputError, match="no_usable_hints"):
        parse_hints_output(raw, {"28"})


def test_at_most_three_hints_of_at_most_three_sentences():
    long_hint = "One. Two. Three. Four. Five."
    raw = json.dumps({"hints": [long_hint, "b", "c", "d", "e"]})
    hints = parse_hints_output(raw, set())
    assert len(hints) == 3 and hints[0] == "One. Two. Three."


def test_bare_list_and_blank_entries_are_handled():
    assert parse_hints_output(json.dumps(["  ", "Look again.", 7]), set()) == ["Look again."]


@pytest.mark.parametrize("raw", ['{"hints": "oops"}', '{"hints": []}', "not json", '{"hints": ["  "]}'])
def test_unusable_hint_replies_raise(raw):
    with pytest.raises(ModelOutputError):
        parse_hints_output(raw, set())


def test_only_valid_misconceptions_are_passed_on(content):
    twist = content.questions["T5a"]
    assert usable_misconception_id(content, twist, "M2") == "M2"
    assert usable_misconception_id(content, twist, "M6") is None      # belongs to C4
    assert usable_misconception_id(content, twist, "other") is None
    assert usable_misconception_id(content, twist, None) is None


def test_generate_hints_calls_gemini_once_and_caches(content, install_fake):
    fake = install_fake(json.dumps({"hints": ["First nudge.", "Second nudge."]}))
    request = HintRequest(concept_id="C5", twist_question_id="T5a", twist_answer="my answer", language="en")
    assert generate_hints(content, request) == ["First nudge.", "Second nudge."]
    assert generate_hints(content, request) == ["First nudge.", "Second nudge."]
    assert fake.calls == 1
    assert "untrusted" in fake.last_kwargs["system_instruction"]