"""Loads and validates content.json, the single source of truth for all
concepts, misconceptions and questions. Nothing educational is hardcoded in
Python or JavaScript.

Known inconsistencies in the supplied data (for example T5a targeting a
misconception that belongs to another concept) are reported as WARNINGS and
handled safely. See ContentStore.misconceptions_for_question().
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app import config

logger = logging.getLogger("bujhi.content")

# "none" and "other" are special values in the model output, so no content item may use them.
RESERVED_MISCONCEPTION_IDS = frozenset({"none", "other"})
QUESTION_TYPES = ("recall", "twist")
MIN_RECALL_PER_CONCEPT = 1
MIN_TWIST_PER_CONCEPT = 2  # at least two so a different twist exists for the re-test

# Which content.json field is shown to the student for each answer language.
# Banglish students see the English question (they type Bangla in Latin letters).
QUESTION_TEXT_FIELD_BY_LANGUAGE = {"en": "text_en", "bn": "text_bn", "banglish": "text_en"}


class ContentError(Exception):
    """content.json (or demo data) is missing or invalid."""


class ContentLookupError(ValueError):
    """A request referred to an unknown or mismatched concept/question."""


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------
def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _label(kind: str, item: Any, index: int) -> str:
    item_id = item.get("id") if isinstance(item, dict) else None
    return f"{kind} {item_id}" if _is_text(item_id) else f"{kind}[{index}]"


def _require_text(report: ValidationReport, item: dict, key: str, where: str) -> None:
    if not _is_text(item.get(key)):
        report.errors.append(f"{where}: '{key}' is missing or empty.")


def _require_bn_flag(report: ValidationReport, item: dict, where: str) -> None:
    if not isinstance(item.get("bn_reviewed"), bool):
        report.errors.append(f"{where}: 'bn_reviewed' must be true or false.")


def _report_cycles(graph: dict[str, list[str]], report: ValidationReport) -> None:
    visiting: set[str] = set()
    done: set[str] = set()

    def visit(node: str, path: list[str]) -> None:
        if node in done:
            return
        if node in visiting:
            report.errors.append("Prerequisite cycle: " + " -> ".join(path + [node]))
            return
        visiting.add(node)
        for neighbour in graph.get(node, []):
            visit(neighbour, path + [node])
        visiting.discard(node)
        done.add(node)

    for start in graph:
        visit(start, [])


def validate_content(data: Any) -> ValidationReport:
    """Check content.json. Errors stop the app; warnings are known quirks."""
    report = ValidationReport()
    if not isinstance(data, dict):
        report.errors.append("content.json must contain a JSON object at the top level.")
        return report

    if not _is_text(data.get("topic")):
        report.errors.append("'topic' is missing or empty.")

    sections: dict[str, list] = {}
    for key in ("concepts", "misconceptions", "questions"):
        value = data.get(key)
        if isinstance(value, list) and value:
            sections[key] = value
        else:
            report.errors.append(f"'{key}' must be a non-empty list.")
            sections[key] = []

    seen_ids: dict[str, str] = {}

    def claim_id(item: dict, kind: str, where: str) -> str | None:
        item_id = item.get("id")
        if not _is_text(item_id):
            report.errors.append(f"{where}: 'id' is missing or empty.")
            return None
        if item_id in RESERVED_MISCONCEPTION_IDS:
            report.errors.append(f"{where}: id '{item_id}' is reserved for model output.")
            return None
        if item_id in seen_ids:
            report.errors.append(
                f"Duplicate id '{item_id}' (already used by a {seen_ids[item_id]}, used again by a {kind})."
            )
            return None
        seen_ids[item_id] = kind
        return item_id

    # ---- concepts ----
    concept_ids: set[str] = set()
    concept_items: list[tuple[str, dict]] = []
    for index, concept in enumerate(sections["concepts"]):
        where = _label("concept", concept, index)
        if not isinstance(concept, dict):
            report.errors.append(f"{where}: must be a JSON object.")
            continue
        concept_id = claim_id(concept, "concept", where)
        _require_text(report, concept, "name", where)
        _require_text(report, concept, "name_bn", where)
        _require_bn_flag(report, concept, where)
        if not isinstance(concept.get("requires"), list):
            report.errors.append(f"{where}: 'requires' must be a list (use [] for none).")
        if concept_id:
            concept_ids.add(concept_id)
            concept_items.append((concept_id, concept))

    graph: dict[str, list[str]] = {}
    for concept_id, concept in concept_items:
        valid: list[str] = []
        requires = concept.get("requires")
        if isinstance(requires, list):
            for required in requires:
                if not isinstance(required, str) or required not in concept_ids:
                    report.errors.append(f"concept {concept_id}: prerequisite {required!r} is not a known concept id.")
                elif required == concept_id:
                    report.errors.append(f"concept {concept_id}: a concept cannot require itself.")
                else:
                    valid.append(required)
        graph[concept_id] = valid
    _report_cycles(graph, report)

    # ---- misconceptions ----
    misconception_concept: dict[str, str] = {}
    for index, misconception in enumerate(sections["misconceptions"]):
        where = _label("misconception", misconception, index)
        if not isinstance(misconception, dict):
            report.errors.append(f"{where}: must be a JSON object.")
            continue
        misconception_id = claim_id(misconception, "misconception", where)
        for key in ("wrong_belief", "name", "name_bn", "insight", "insight_bn"):
            _require_text(report, misconception, key, where)
        _require_bn_flag(report, misconception, where)
        linked_concept = misconception.get("concept_id")
        if not isinstance(linked_concept, str) or linked_concept not in concept_ids:
            report.errors.append(f"{where}: 'concept_id' {linked_concept!r} is not a known concept id.")
        if misconception_id and isinstance(linked_concept, str):
            misconception_concept[misconception_id] = linked_concept

    # ---- questions ----
    recall_count = {cid: 0 for cid in concept_ids}
    twist_count = {cid: 0 for cid in concept_ids}
    targeted_in_own_concept: set[str] = set()

    for index, question in enumerate(sections["questions"]):
        where = _label("question", question, index)
        if not isinstance(question, dict):
            report.errors.append(f"{where}: must be a JSON object.")
            continue
        claim_id(question, "question", where)
        for key in ("text_en", "text_bn", "reference_reasoning"):
            _require_text(report, question, key, where)
        _require_bn_flag(report, question, where)

        concept_id = question.get("concept_id")
        if not isinstance(concept_id, str) or concept_id not in concept_ids:
            report.errors.append(f"{where}: 'concept_id' {concept_id!r} is not a known concept id.")
            concept_id = None

        question_type = question.get("type")
        if question_type not in QUESTION_TYPES:
            report.errors.append(f"{where}: 'type' must be 'recall' or 'twist', not {question_type!r}.")
        elif concept_id:
            if question_type == "recall":
                recall_count[concept_id] += 1
            else:
                twist_count[concept_id] += 1

        if question_type == "twist" and "targets" not in question:
            report.errors.append(f"{where}: twist questions need a 'targets' list.")
        if "targets" in question:
            targets = question["targets"]
            if not isinstance(targets, list):
                report.errors.append(f"{where}: 'targets' must be a list.")
                targets = []
            if question_type == "twist" and not targets:
                report.warnings.append(
                    f"{where}: 'targets' is empty, so every misconception of its concept will be offered."
                )
            for target in targets:
                if not isinstance(target, str) or target not in misconception_concept:
                    report.errors.append(f"{where}: targets unknown misconception {target!r}.")
                elif concept_id and misconception_concept[target] != concept_id:
                    report.warnings.append(
                        f"{where} (concept {concept_id}) targets {target}, which belongs to concept "
                        f"{misconception_concept[target]}. Kept as supplied; the diagnosis only offers "
                        f"misconceptions from the question's own concept."
                    )
                elif concept_id:
                    targeted_in_own_concept.add(target)

    # ---- coverage ----
    for concept_id, _ in concept_items:
        if recall_count[concept_id] < MIN_RECALL_PER_CONCEPT:
            report.errors.append(f"concept {concept_id}: needs at least {MIN_RECALL_PER_CONCEPT} recall question.")
        if twist_count[concept_id] < MIN_TWIST_PER_CONCEPT:
            report.errors.append(
                f"concept {concept_id}: needs at least {MIN_TWIST_PER_CONCEPT} twist questions "
                f"(the re-test must use a different one)."
            )
    for misconception_id in misconception_concept:
        if misconception_id not in targeted_in_own_concept:
            report.warnings.append(f"misconception {misconception_id} is not targeted by any twist question of its own concept.")

    return report


# --------------------------------------------------------------------------
# Loaded content
# --------------------------------------------------------------------------
class ContentStore:
    """Validated content with convenient lookups. Build it with load_content()."""

    def __init__(self, data: dict[str, Any], warnings: list[str] | None = None) -> None:
        self.data = data
        self.warnings = list(warnings or [])
        self.topic: str = data["topic"]
        self.concepts: dict[str, dict] = {c["id"]: c for c in data["concepts"]}
        self.misconceptions: dict[str, dict] = {m["id"]: m for m in data["misconceptions"]}
        self.questions: dict[str, dict] = {q["id"]: q for q in data["questions"]}

    # ---- lookups ----
    def questions_for(self, concept_id: str, question_type: str) -> list[dict]:
        return [
            q for q in self.data["questions"]
            if q["concept_id"] == concept_id and q["type"] == question_type
        ]

    def first_question(self, concept_id: str, question_type: str) -> dict | None:
        found = self.questions_for(concept_id, question_type)
        return found[0] if found else None

    def get_twist(self, concept_id: str, twist_question_id: str) -> dict:
        if concept_id not in self.concepts:
            raise ContentLookupError("Unknown concept.")
        twist = self.questions.get(twist_question_id)
        if twist is None or twist["type"] != "twist" or twist["concept_id"] != concept_id:
            raise ContentLookupError("The twist question does not match this concept.")
        return twist

    def get_pair(self, concept_id: str, recall_question_id: str, twist_question_id: str) -> tuple[dict, dict, dict]:
        """Return (concept, recall_question, twist_question) or raise ContentLookupError."""
        twist = self.get_twist(concept_id, twist_question_id)
        recall = self.questions.get(recall_question_id)
        if recall is None or recall["type"] != "recall" or recall["concept_id"] != concept_id:
            raise ContentLookupError("The recall question does not match this concept.")
        return self.concepts[concept_id], recall, twist

    # ---- misconception matching (the safety rule) ----
    def misconceptions_for_question(self, question: dict) -> list[dict]:
        """Misconceptions Gemini may choose from for this question.

        Rule: only misconceptions that belong to the SAME concept as the
        question. Targets pointing at another concept (T5a/T5b -> M6, which is
        a C4 misconception) are ignored, so a C5 diagnosis can never return an
        unrelated C4 misconception. If no valid target remains, all
        misconceptions of the question's concept are offered.
        """
        concept_id = question["concept_id"]
        own: list[dict] = []
        for target in question.get("targets", []):
            misconception = self.misconceptions.get(target)
            if misconception and misconception["concept_id"] == concept_id and misconception not in own:
                own.append(misconception)
        if own:
            return own
        return [m for m in self.data["misconceptions"] if m["concept_id"] == concept_id]

    def pick_retest_question(
        self,
        concept_id: str,
        current_twist_id: str,
        misconception_id: str | None,
        seen_twist_ids: list[str],
    ) -> str | None:
        """Choose a NEW twist question of the same concept (deterministic).

        Prefers a question that targets the diagnosed misconception; never
        returns the current twist or any already-seen twist.
        """
        excluded = set(seen_twist_ids) | {current_twist_id}
        candidates = [q for q in self.questions_for(concept_id, "twist") if q["id"] not in excluded]
        if not candidates:
            return None
        if misconception_id:
            for candidate in candidates:
                if misconception_id in candidate.get("targets", []):
                    return candidate["id"]
        return candidates[0]["id"]

    # ---- what the browser may see ----
    def public_payload(self) -> dict[str, Any]:
        """Content for the frontend. reference_reasoning and targets are never included."""
        return {
            "topic": self.topic,
            "max_answer_chars": config.MAX_ANSWER_CHARS,
            "question_text_field": dict(QUESTION_TEXT_FIELD_BY_LANGUAGE),
            "concepts": [
                {
                    "id": c["id"],
                    "name": c["name"],
                    "name_bn": c["name_bn"],
                    "requires": list(c["requires"]),
                    "bn_reviewed": c.get("bn_reviewed", False),
                }
                for c in self.data["concepts"]
            ],
            "misconceptions": [
                {
                    "id": m["id"],
                    "concept_id": m["concept_id"],
                    "name": m["name"],
                    "name_bn": m["name_bn"],
                    "insight": m["insight"],
                    "insight_bn": m["insight_bn"],
                    "bn_reviewed": m.get("bn_reviewed", False),
                }
                for m in self.data["misconceptions"]
            ],
            "questions": [
                {
                    "id": q["id"],
                    "concept_id": q["concept_id"],
                    "type": q["type"],
                    "text_en": q["text_en"],
                    "text_bn": q["text_bn"],
                    "bn_reviewed": q.get("bn_reviewed", False),
                }
                for q in self.data["questions"]
            ],
        }


def load_content(path: Path | None = None) -> ContentStore:
    """Read and validate content.json. Raises ContentError with a clear message."""
    path = path or config.CONTENT_PATH
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ContentError(f"Cannot read {path.name}: {exc.strerror}.") from exc
    except json.JSONDecodeError as exc:
        raise ContentError(
            f"{path.name} is not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})."
        ) from exc

    report = validate_content(data)
    if report.errors:
        raise ContentError(f"{path.name} failed validation:\n - " + "\n - ".join(report.errors))
    return ContentStore(data, report.warnings)