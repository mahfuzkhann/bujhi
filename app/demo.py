"""Saved examples (demo_cache.json) used by the Judge Demo and as a fallback.

Nothing here calls Gemini. The verdict and confidence sentence are still
produced by the same Python code as live results, from the cached model fields.

Expected demo_cache.json shape:
{
  "version": 1,
  "note": "...",
  "samples": [
    {
      "id": "c5_memorizing", "label_en": "...", "label_bn": "...",
      "concept_id": "C5", "recall_question_id": "R5", "twist_question_id": "T5a",
      "answer_language": "en", "recall_answer": "...", "twist_answer": "...",
      "confidence": 5,
      "model_output": {recall_correct, twist_correct, misconception_id, evidence, explanation, why},
      "hints": ["...", "...", "..."], "retest_question_id": "T5b",
      "worked_example": {"title": {"en": "...", "bn": "..."}, "lines": [{"en": "...", "bn": "..."}],
                         "conclusion": {"en": "...", "bn": "..."}}      (optional)
    }
  ]
}
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app import config
from app.content import ContentError, ContentLookupError, ContentStore
from app.diagnosis import build_diagnose_response
from app.schemas import (
    DemoListResponse,
    DemoSampleOut,
    Language,
    ModelDiagnosis,
    SavedExampleInfo,
    WorkedExample,
    clean_answer,
)

logger = logging.getLogger("bujhi.demo")


class DemoSample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    label_en: str = Field(min_length=1)
    label_bn: str = Field(min_length=1)
    concept_id: str
    recall_question_id: str
    twist_question_id: str
    answer_language: Language
    recall_answer: str
    twist_answer: str
    confidence: Annotated[int, Field(ge=1, le=5)]
    model_output: ModelDiagnosis
    hints: list[str] = Field(min_length=1, max_length=3)
    retest_question_id: str
    worked_example: WorkedExample | None = None

    @field_validator("recall_answer", "twist_answer", mode="before")
    @classmethod
    def _check_answer(cls, value: object) -> str:
        return clean_answer(value)

    def to_info(self) -> SavedExampleInfo:
        return SavedExampleInfo(
            id=self.id,
            label_en=self.label_en,
            label_bn=self.label_bn,
            answer_language=self.answer_language,
            recall_answer=self.recall_answer,
            twist_answer=self.twist_answer,
            confidence=self.confidence,
        )


class DemoCacheFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int
    note: str = ""
    samples: list[DemoSample] = Field(min_length=1)


class DemoLibrary:
    """Holds the validated samples (possibly none if demo_cache.json is absent)."""

    def __init__(self, samples: list[DemoSample]) -> None:
        self.samples = samples

    @property
    def available(self) -> bool:
        return bool(self.samples)

    def find_for_twist(self, twist_question_id: str, language: str) -> DemoSample | None:
        """Best saved example for a question: same language first, then any."""
        matches = [s for s in self.samples if s.twist_question_id == twist_question_id]
        for sample in matches:
            if sample.answer_language == language:
                return sample
        return matches[0] if matches else None

    def to_response(self, content: ContentStore) -> DemoListResponse:
        items: list[DemoSampleOut] = []
        for sample in self.samples:
            result = build_diagnose_response(
                content,
                sample.model_output,
                confidence=sample.confidence,
                language=sample.answer_language,
                source="saved_example",
            )
            items.append(
                DemoSampleOut(
                    id=sample.id,
                    label_en=sample.label_en,
                    label_bn=sample.label_bn,
                    concept_id=sample.concept_id,
                    recall_question_id=sample.recall_question_id,
                    twist_question_id=sample.twist_question_id,
                    answer_language=sample.answer_language,
                    recall_answer=sample.recall_answer,
                    twist_answer=sample.twist_answer,
                    confidence=sample.confidence,
                    result=result,
                    hints=list(sample.hints),
                    retest_question_id=sample.retest_question_id,
                    worked_example=sample.worked_example,
                )
            )
        return DemoListResponse(samples=items)


def _check_sample(sample: DemoSample, content: ContentStore) -> None:
    """Make sure one sample is consistent with content.json."""
    where = f"demo sample '{sample.id}'"
    try:
        _, _, twist = content.get_pair(sample.concept_id, sample.recall_question_id, sample.twist_question_id)
    except ContentLookupError as exc:
        raise ContentError(f"{where}: {exc}") from exc

    allowed_ids = {m["id"] for m in content.misconceptions_for_question(twist)}
    output = sample.model_output
    if output.twist_correct and output.misconception_id != "none":
        raise ContentError(f"{where}: misconception_id must be 'none' when twist_correct is true.")
    if not output.twist_correct and output.misconception_id not in allowed_ids | {"other"}:
        raise ContentError(f"{where}: misconception_id '{output.misconception_id}' is not allowed for {twist['id']}.")

    retest = content.questions.get(sample.retest_question_id)
    if (
        retest is None
        or retest["type"] != "twist"
        or retest["concept_id"] != sample.concept_id
        or retest["id"] == sample.twist_question_id
    ):
        raise ContentError(f"{where}: retest_question_id must be a different twist question of the same concept.")

    if any(not hint.strip() for hint in sample.hints):
        raise ContentError(f"{where}: hints must not be empty.")


def load_demo_library(content: ContentStore, path: Path | None = None) -> DemoLibrary:
    """Load demo_cache.json. A missing file disables the demo; a bad file stops startup."""
    path = path or config.DEMO_CACHE_PATH
    if not path.exists():
        logger.warning("%s not found: the saved-example demo is disabled.", path.name)
        return DemoLibrary([])

    try:
        parsed = DemoCacheFile.model_validate_json(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ContentError(f"Cannot read {path.name}: {exc.strerror}.") from exc
    except ValidationError as exc:
        raise ContentError(f"{path.name} is invalid:\n{exc}") from exc

    seen: set[str] = set()
    for sample in parsed.samples:
        if sample.id in seen:
            raise ContentError(f"{path.name}: duplicate sample id '{sample.id}'.")
        seen.add(sample.id)
        _check_sample(sample, content)
    return DemoLibrary(parsed.samples)