"""The Judge Demo teaches by example, so its saved data must be correct, neutral in voice and consistent."""
import re

import pytest

from app.demo import load_demo_library
from app.diagnosis import limit_sentences

HEDGES = ("may suggest", "possible", "consistent with", "not proof", "cannot show", "cannot confirm")


@pytest.fixture(scope="module")
def library(content):
    return load_demo_library(content)


def sample(library, sample_id):
    return next(s for s in library.samples if s.id == sample_id)


def worked_text(example, language="en"):
    return " ".join([getattr(example.title, language)] + [getattr(line, language) for line in example.lines] + [getattr(example.conclusion, language)])


# ------------------------------------------------ the mathematics shown to visitors
def test_t5a_worked_example_uses_the_dataset_numbers(library):
    # 1,000 essays; 2% AI-written = 20; 95% of them flagged = 19; 980 human; 5% flagged = 49; 68 flagged in total.
    assert (1000 * 0.02, 1000 * 0.02 * 0.95, 1000 - 20, 980 * 0.05) == (20, 19, 980, 49)
    assert 19 + 49 == 68 and round(100 * 19 / 68, 1) == 27.9
    for sample_id in ("c5_memorizing", "c5_understood"):
        text = worked_text(sample(library, sample_id).worked_example)
        for fragment in ("1,000 essays", "20 are AI-written (2%)", "flags 19 of them (95%)", "980 are human-written",
                         "wrongly flags 49 of them (5%)", "68 essays are flagged (19 + 49)", "Only 19 of those 68",
                         "19 ÷ 68 ≈ 27.9%, about 28%", "Not 95%"):
            assert fragment in text, (sample_id, fragment)


def test_t5b_worked_example_uses_the_dataset_numbers(library):
    assert (1000 * 0.01, 10 * 0.9, 990 * 0.10, 9 + 99) == (10, 9, 99, 108)
    assert round(100 * 9 / 108, 1) == 8.3
    text = worked_text(sample(library, "c5_retest_understood").worked_example)
    for fragment in ("1,000 people", "10 have the disease (1%)", "catches 9 of them (90%)", "990 are healthy",
                     "wrongly flags 99 of them (10%)", "108 test positive (9 + 99)", "Only 9 of those 108", "9 ÷ 108 ≈ 8.3%", "Not 90%"):
        assert fragment in text, fragment


def test_t2a_worked_example_gives_one_in_two(library):
    assert "1 in 2" in worked_text(sample(library, "c2_gamblers_fallacy").worked_example)


def test_worked_examples_are_complete_in_both_languages(library):
    for s in library.samples:
        assert s.worked_example is not None, s.id
        assert re.search(r"[\u0980-\u09FF]", worked_text(s.worked_example, "bn")), s.id   # Bangla script is present


def test_worked_examples_agree_with_the_reference_answers(content, library):
    assert "19 / (19 + 49)" in content.questions["T5a"]["reference_reasoning"]
    assert "9 / (9 + 99)" in content.questions["T5b"]["reference_reasoning"]


# ------------------------------------------------ voice, hedging and honesty
def test_saved_feedback_is_about_the_sample_student_not_the_visitor(library):
    for s in library.samples:
        out = s.model_output
        assert not re.search(r"\byou(r|rs)?\b", out.explanation + " " + out.why, re.I), s.id


def test_saved_feedback_is_short_and_hedged(library):
    for s in library.samples:
        out = s.model_output
        assert not limit_sentences(out.explanation, 3)[1], s.id            # at most 3 sentences
        assert not limit_sentences(out.why, 2)[1], s.id                    # at most 2 sentences
        assert any(h in out.why.lower() for h in HEDGES), s.id             # never claims certainty


def test_saved_feedback_and_hints_do_not_give_away_the_answer(library):
    for s in library.samples:
        text = " ".join([s.model_output.explanation, s.model_output.why] + list(s.hints))
        if s.twist_question_id == "T5a":
            assert "28" not in text and "27.9" not in text and "19/68" not in text, s.id
        if s.twist_question_id == "T5b":
            assert "8.3" not in text and "1/12" not in text and "9/108" not in text, s.id
        if s.twist_question_id == "T2a":
            assert "1/2" not in text and "50%" not in text, s.id


def test_the_demo_story_matches_the_code_verdict(content, library):
    by_id = {s.id: s.result for s in library.to_response(content).samples}
    memorizing = by_id["c5_memorizing"]
    assert (memorizing.recall_correct, memorizing.twist_correct, memorizing.verdict) == (True, False, "memorized_maybe")
    assert memorizing.misconception_id == "M2" and memorizing.confidence == 5
    understood = by_id["c5_understood"]
    assert (understood.recall_correct, understood.twist_correct, understood.verdict) == (True, True, "understood")


def test_saved_examples_word_the_confidence_note_in_the_third_person(content, library):
    for s in library.to_response(content).samples:
        if s.result.confidence_sentence:
            assert s.result.confidence_sentence.startswith("The student"), s.id
            assert s.result.source == "saved_example"


def test_the_demo_api_carries_the_worked_example(make_client):
    samples = make_client().get("/api/demo").json()["samples"]
    memorizing = next(s for s in samples if s["id"] == "c5_memorizing")
    assert set(memorizing["worked_example"]) == {"title", "lines", "conclusion"}
    assert set(memorizing["worked_example"]["conclusion"]) == {"en", "bn"}


# ------------------------------------------------ the key learning insight
def test_every_misconception_has_an_insight_in_both_languages(content):
    for m in content.misconceptions.values():
        assert len(m["insight"].split()) >= 8 and re.search(r"[\u0980-\u09FF]", m["insight_bn"]), m["id"]
        assert m["insight"].strip().endswith("."), m["id"]


def test_the_base_rate_insight_separates_accuracy_from_the_chance_a_flag_is_right(content):
    insight = content.misconceptions["M2"]["insight"]
    assert "95% accurate does not mean a flagged essay is 95% likely to be AI-written" in insight
    assert "false alarms" in insight


def test_insights_are_public_but_answers_are_not(content):
    payload = content.public_payload()
    assert all("insight" in m and "insight_bn" in m for m in payload["misconceptions"])
    assert "reference_reasoning" not in str(payload) and "About 28%" not in str(payload)