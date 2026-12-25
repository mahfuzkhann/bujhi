"""Deterministic verdict and confidence sentence.

THIS FILE CONTAINS NO AI. The final verdict is decided here, in plain Python,
from two booleans. Gemini never decides or overrides it.
"""
from __future__ import annotations

from typing import Literal

Verdict = Literal["understood", "memorized_maybe", "foundation_gap"]

_BANGLA_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")

# {x} is replaced with the student's confidence score (1-5).
_GAP_SENTENCES = {
    "en": "You were {x}/5 confident, but the twist answer shows a gap.",
    "bn": "তুমি ৫-এর মধ্যে {x} নিশ্চিত ছিলে, কিন্তু টুইস্ট প্রশ্নের উত্তরে একটি ফাঁক দেখা যাচ্ছে।",
    "banglish": "Tumi 5 er moddhe {x} confident chile, kintu twist answer-e ekta gap dekha jachche.",
}
_DOUBT_SENTENCES = {
    "en": "You understood it, but you doubted yourself.",
    "bn": "তুমি বিষয়টি বুঝেছ, কিন্তু নিজের ওপর সন্দেহ করেছ।",
    "banglish": "Tumi bishoyta bujhecho, kintu nijer upor shondeho korechho.",
}


# The same two notes, worded about "the student" for saved examples (never shown as a visitor's own result).
_GAP_SENTENCES_THIRD = {
    "en": "The student was {x}/5 confident, but the twist answer shows a gap.",
    "bn": "শিক্ষার্থী ৫-এর মধ্যে {x} নিশ্চিত ছিল, কিন্তু টুইস্ট প্রশ্নের উত্তরে একটি ফাঁক দেখা যাচ্ছে।",
    "banglish": "Shikkharthi 5 er moddhe {x} confident chilo, kintu twist answer-e ekta gap dekha jachche.",
}
_DOUBT_SENTENCES_THIRD = {
    "en": "The student understood it, but doubted themselves.",
    "bn": "শিক্ষার্থী বিষয়টি বুঝেছে, কিন্তু নিজের ওপর সন্দেহ করেছে।",
    "banglish": "Shikkharthi bishoyta bujhechhe, kintu nijer upor shondeho korechhe.",
}


def compute_verdict(recall_correct: bool, twist_correct: bool) -> Verdict:
    """Return the verdict for the two correctness flags.

    1. recall wrong                  -> foundation_gap
    2. recall right and twist right  -> understood
    3. recall right and twist wrong  -> memorized_maybe
    """
    if not isinstance(recall_correct, bool) or not isinstance(twist_correct, bool):
        raise TypeError("recall_correct and twist_correct must be booleans.")
    if not recall_correct:
        return "foundation_gap"
    if twist_correct:
        return "understood"
    return "memorized_maybe"


def confidence_sentence(confidence: int, verdict: str, language: str, third_person: bool = False) -> str | None:
    """Return the confidence note, or None when neither rule applies.

    `third_person=True` words the note about "the student" (used for saved examples).

    * confidence >= 4 and verdict != understood -> "You were X/5 confident, ..."
    * confidence <= 2 and verdict == understood -> "You understood it, ..."
    * otherwise no interpretation is forced.
    """
    if isinstance(confidence, bool) or not isinstance(confidence, int) or not 1 <= confidence <= 5:
        raise ValueError("confidence must be a whole number from 1 to 5.")
    if language not in _GAP_SENTENCES:
        raise ValueError(f"Unsupported language: {language!r}.")

    if confidence >= 4 and verdict != "understood":
        score = str(confidence)
        if language == "bn":
            score = score.translate(_BANGLA_DIGITS)
        return (_GAP_SENTENCES_THIRD if third_person else _GAP_SENTENCES)[language].format(x=score)
    if confidence <= 2 and verdict == "understood":
        return (_DOUBT_SENTENCES_THIRD if third_person else _DOUBT_SENTENCES)[language]
    return None