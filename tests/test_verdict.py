"""The verdict and the confidence sentence are decided by Python code, not by the model."""
import pytest

from app.verdict import compute_verdict, confidence_sentence


@pytest.mark.parametrize(
    "recall, twist, expected",
    [
        (False, False, "foundation_gap"),
        (False, True, "foundation_gap"),   # recall wrong always wins, even if the twist looks right
        (True, True, "understood"),
        (True, False, "memorized_maybe"),
    ],
)
def test_verdict_truth_table(recall, twist, expected):
    assert compute_verdict(recall, twist) == expected


@pytest.mark.parametrize("bad", [(1, True), (True, 0), ("true", True), (None, False)])
def test_verdict_rejects_non_booleans(bad):
    with pytest.raises(TypeError):
        compute_verdict(*bad)


@pytest.mark.parametrize("confidence", [4, 5])
@pytest.mark.parametrize("verdict", ["memorized_maybe", "foundation_gap"])
def test_overconfident_sentence(confidence, verdict):
    assert confidence_sentence(confidence, verdict, "en") == (
        f"You were {confidence}/5 confident, but the twist answer shows a gap."
    )


@pytest.mark.parametrize("confidence", [1, 2])
def test_doubting_sentence(confidence):
    assert confidence_sentence(confidence, "understood", "en") == "You understood it, but you doubted yourself."


@pytest.mark.parametrize(
    "confidence, verdict",
    [(3, "memorized_maybe"), (3, "understood"), (4, "understood"), (5, "understood"), (1, "foundation_gap"), (2, "memorized_maybe")],
)
def test_no_sentence_when_neither_rule_applies(confidence, verdict):
    assert confidence_sentence(confidence, verdict, "en") is None


def test_bangla_sentences_use_bangla_digits():
    sentence = confidence_sentence(5, "foundation_gap", "bn")
    assert "৫" in sentence and "5" not in sentence
    assert confidence_sentence(2, "understood", "bn") != confidence_sentence(2, "understood", "en")


def test_banglish_sentences():
    assert confidence_sentence(4, "memorized_maybe", "banglish").startswith("Tumi 5 er moddhe 4 confident")
    assert "bujhecho" in confidence_sentence(1, "understood", "banglish")


@pytest.mark.parametrize("bad", [0, 6, -1, 3.5, "4", True, None])
def test_invalid_confidence_rejected(bad):
    with pytest.raises(ValueError):
        confidence_sentence(bad, "understood", "en")


def test_unsupported_language_rejected():
    with pytest.raises(ValueError):
        confidence_sentence(5, "memorized_maybe", "fr")


def test_third_person_notes_for_saved_examples():
    assert confidence_sentence(5, "memorized_maybe", "en", third_person=True) == "The student was 5/5 confident, but the twist answer shows a gap."
    assert confidence_sentence(2, "understood", "en", third_person=True) == "The student understood it, but doubted themselves."
    assert confidence_sentence(3, "understood", "en", third_person=True) is None          # same rules, same cut-offs
    assert "৫" in confidence_sentence(5, "foundation_gap", "bn", third_person=True)
    assert "Shikkharthi" in confidence_sentence(4, "memorized_maybe", "banglish", third_person=True)
    # the default stays second person, for a student's own result
    assert confidence_sentence(5, "memorized_maybe", "en").startswith("You were")