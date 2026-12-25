"""Pydantic models for requests, responses and validated model output."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from app.config import MAX_ANSWER_CHARS
from app.verdict import Verdict

Language = Literal["en", "bn", "banglish"]
Source = Literal["live", "saved_example"]
Confidence = Annotated[int, Field(strict=True, ge=1, le=5)]
IdStr = Annotated[str, Field(min_length=1, max_length=20)]


def clean_answer(value: object) -> str:
    """Shared answer check (frontend limits are only a convenience).

    Raises ValueError with a student-friendly message.
    """
    if not isinstance(value, str):
        raise ValueError("Your answer must be text.")
    text = value.strip()
    if not text:
        raise ValueError("Please write an answer before submitting.")
    if len(text) > MAX_ANSWER_CHARS:
        raise ValueError(
            f"Your answer is too long ({len(text)} characters). The limit is {MAX_ANSWER_CHARS} characters."
        )
    return text


# ---------------------------------------------------------------- requests
class DiagnoseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concept_id: IdStr
    recall_question_id: IdStr
    twist_question_id: IdStr
    recall_answer: str
    twist_answer: str
    confidence: Confidence
    language: Language

    @field_validator("recall_answer", "twist_answer", mode="before")
    @classmethod
    def _check_answer(cls, value: object) -> str:
        return clean_answer(value)


class HintRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concept_id: IdStr
    twist_question_id: IdStr
    twist_answer: str
    language: Language
    misconception_id: str | None = Field(default=None, max_length=20)
    seen_twist_ids: list[IdStr] = Field(default_factory=list, max_length=20)

    @field_validator("twist_answer", mode="before")
    @classmethod
    def _check_answer(cls, value: object) -> str:
        return clean_answer(value)


# ------------------------------------------------- what Gemini must return
class GeminiDiagnosisSchema(BaseModel):
    """Plain schema sent to Gemini as response_schema (no extra constraints)."""

    recall_correct: bool
    twist_correct: bool
    misconception_id: str
    evidence: str
    explanation: str
    why: str


class GeminiHintsSchema(BaseModel):
    hints: list[str]


class ModelDiagnosis(BaseModel):
    """Strict validated form of Gemini's diagnosis (exactly these 6 fields)."""

    model_config = ConfigDict(extra="forbid")

    recall_correct: StrictBool
    twist_correct: StrictBool
    misconception_id: str = Field(min_length=1)
    evidence: str
    explanation: str = Field(min_length=1)
    why: str = Field(min_length=1)


# --------------------------------------------------------------- responses
class MisconceptionInfo(BaseModel):
    id: str
    name: str
    name_bn: str


class SavedExampleInfo(BaseModel):
    """Describes the saved sample a result came from (never the student's own answer)."""

    id: str
    label_en: str
    label_bn: str
    answer_language: Language
    recall_answer: str
    twist_answer: str
    confidence: int


class DiagnoseResponse(BaseModel):
    source: Source
    notice: str | None = None
    fallback_reason: Literal["not_configured", "unavailable", "limit_reached"] | None = None
    verdict: Verdict
    recall_correct: bool
    twist_correct: bool
    misconception_id: str
    misconception: MisconceptionInfo | None = None
    evidence: str
    explanation: str
    why: str
    confidence: int
    confidence_sentence: str | None = None
    example: SavedExampleInfo | None = None


class HintResponse(BaseModel):
    source: Source
    notice: str | None = None
    fallback_reason: Literal["not_configured", "unavailable", "limit_reached"] | None = None
    hints: list[str]
    retest_question_id: str | None = None
    example: SavedExampleInfo | None = None


class LocalizedText(BaseModel):
    """A short text in both interface languages (Bangla is an unreviewed draft)."""

    en: str = Field(min_length=1)
    bn: str = Field(min_length=1)


class WorkedExample(BaseModel):
    """The saved 'count it out' walk-through shown with a demo sample (never produced by the model)."""

    title: LocalizedText
    lines: list[LocalizedText] = Field(min_length=1, max_length=8)
    conclusion: LocalizedText


class DemoSampleOut(BaseModel):
    id: str
    label_en: str
    label_bn: str
    concept_id: str
    recall_question_id: str
    twist_question_id: str
    answer_language: Language
    recall_answer: str
    twist_answer: str
    confidence: int
    result: DiagnoseResponse
    hints: list[str]
    retest_question_id: str
    worked_example: WorkedExample | None = None


class DemoListResponse(BaseModel):
    samples: list[DemoSampleOut]


class UsageResponse(BaseModel):
    """How much of the server-wide live-AI budget is left."""

    limit: int
    used: int
    remaining: int