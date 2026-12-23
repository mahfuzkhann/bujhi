"""Evaluate Bujhi's diagnosis against human labels.

Usage (from the project root, with the virtual environment active):
    python eval/run_eval.py                      # real labelled rows only
    python eval/run_eval.py --include-examples   # also the 10 illustrative EXAMPLE rows
    python eval/run_eval.py --csv my.csv --out my_results.md

Input  : eval/labeled_answers.csv with the columns
             source, question_id, language, student_answer,
             human_twist_correct, human_misconception_id
Output : eval/results.md

This script calls the SAME diagnosis function the web app uses
(app.diagnosis.diagnose_answers), so it measures what students actually get.
It needs GEMINI_API_KEY and GEMINI_MODEL, but only when there is at least one
row to evaluate. The web server's live-question counter is a separate in-memory
counter and does not apply to this script, so the script has its own cap:
--max-calls (default: LIVE_QUESTION_LIMIT, normally 30). Evaluation stops once that
many live Gemini calls have been made; rows already answered from the cache are free.

Rows with source=example are illustrative, written by the project author.
They are NOT real human evaluation data and are excluded unless you pass
--include-examples. If no real rows exist, the report says so and reports no numbers.
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import config, diagnosis  # noqa: E402
from app.content import ContentError, ContentLookupError, ContentStore, load_content  # noqa: E402
from app.gemini_client import LiveAIUnavailable  # noqa: E402
from app.schemas import clean_answer  # noqa: E402
from app.usage_limit import LiveBudget  # noqa: E402

REQUIRED_COLUMNS = [
    "source", "question_id", "language", "student_answer", "human_twist_correct", "human_misconception_id",
]
LANGUAGES = ("en", "bn", "banglish")
TRUE_WORDS = {"true", "yes", "1"}
FALSE_WORDS = {"false", "no", "0"}
DEFAULT_CSV = ROOT / "eval" / "labeled_answers.csv"
DEFAULT_OUT = ROOT / "eval" / "results.md"


@dataclass
class LabeledRow:
    line: int
    source: str
    question_id: str
    language: str
    answer: str
    human_correct: bool
    human_misconception: str


@dataclass
class Outcome:
    row: LabeledRow
    model_correct: bool | None = None
    model_misconception: str | None = None
    error: str | None = None


# ---------------------------------------------------------------- helpers
def parse_bool(value: str) -> bool | None:
    """'true'/'yes'/'1' -> True, 'false'/'no'/'0' -> False, anything else -> None."""
    word = (value or "").strip().lower()
    if word in TRUE_WORDS:
        return True
    if word in FALSE_WORDS:
        return False
    return None


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """95% Wilson score interval for a proportion. None when n == 0."""
    if n == 0:
        return None
    p = successes / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return max(0.0, centre - half), min(1.0, centre + half)


def percent(successes: int, n: int) -> str:
    """'75.0% (3/4, 95% CI 30.1%-95.4%)' or 'n/a (no rows)'."""
    if n == 0:
        return "n/a (no rows)"
    low, high = wilson_interval(successes, n)  # type: ignore[misc]
    return f"{100 * successes / n:.1f}% ({successes}/{n}, 95% CI {100 * low:.1f}%-{100 * high:.1f}%)"


def cell(text: str, limit: int = 140) -> str:
    """Make text safe for a Markdown table cell."""
    flat = " ".join(str(text).split()).replace("|", "\\|")
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


# ---------------------------------------------------------------- reading
def load_rows(
    csv_path: Path, content: ContentStore, include_examples: bool
) -> tuple[list[LabeledRow], list[tuple[int, str]], dict[str, int]]:
    """Read and validate the CSV.

    Returns (valid_rows, problems, counts). `problems` is a list of
    (line number, reason) for rows that were skipped as invalid.
    Raises ValueError when the file or its header is unusable.
    """
    try:
        handle = csv_path.open(newline="", encoding="utf-8-sig")
    except OSError as exc:
        raise ValueError(f"Cannot read {csv_path}: {exc.strerror}.") from exc

    rows: list[LabeledRow] = []
    problems: list[tuple[int, str]] = []
    counts = {"read": 0, "excluded_examples": 0}

    with handle:
        reader = csv.DictReader(handle)
        missing = [name for name in REQUIRED_COLUMNS if name not in (reader.fieldnames or [])]
        if missing:
            raise ValueError("The CSV is missing required column(s): " + ", ".join(missing))

        for line, record in enumerate(reader, start=2):
            counts["read"] += 1
            source = (record.get("source") or "").strip()
            if not source:
                problems.append((line, "empty 'source'"))
                continue
            if source.lower() == "example" and not include_examples:
                counts["excluded_examples"] += 1
                continue

            question_id = (record.get("question_id") or "").strip()
            question = content.questions.get(question_id)
            if question is None or question["type"] != "twist":
                problems.append((line, f"question_id {question_id!r} is not a known twist question"))
                continue

            language = (record.get("language") or "").strip().lower()
            if language not in LANGUAGES:
                problems.append((line, f"language {language!r} must be one of en, bn, banglish"))
                continue

            try:
                answer = clean_answer(record.get("student_answer"))
            except ValueError as exc:
                problems.append((line, f"student_answer: {exc}"))
                continue

            human_correct = parse_bool(record.get("human_twist_correct") or "")
            if human_correct is None:
                problems.append((line, "human_twist_correct must be true/false"))
                continue

            label = (record.get("human_misconception_id") or "").strip()
            allowed = {m["id"] for m in content.misconceptions_for_question(question)}
            if human_correct and label != "none":
                problems.append((line, "human_misconception_id must be 'none' when the twist is correct"))
                continue
            if not human_correct and label not in allowed | {"other"}:
                problems.append((line, f"human_misconception_id {label!r} must be one of {sorted(allowed)} or 'other'"))
                continue

            rows.append(LabeledRow(line, source, question_id, language, answer, human_correct, label))
    return rows, problems, counts


# --------------------------------------------------------------- running
def run_evaluation(
    rows: list[LabeledRow],
    content: ContentStore,
    delay: float = 0.0,
    diagnose: Callable[..., object] = diagnosis.diagnose_answers,
    budget: LiveBudget | None = None,
) -> tuple[list[Outcome], str | None]:
    """Judge every row with the app's own diagnosis function.

    Returns (outcomes, aborted_reason). Evaluation stops early when live AI is not
    configured, or when `budget` (the --max-calls cap) is used up, because every
    remaining row would fail the same way.
    """
    outcomes: list[Outcome] = []
    for index, row in enumerate(rows):
        outcome = Outcome(row)
        try:
            twist = content.questions[row.question_id]
            result = diagnose(
                content,
                concept_id=twist["concept_id"],
                twist_question_id=row.question_id,
                twist_answer=row.answer,
                language=row.language,
                recall_answer=None,   # the CSV holds twist answers only
                budget=budget,
            )
            outcome.model_correct = result.twist_correct
            outcome.model_misconception = result.misconception_id
        except LiveAIUnavailable as exc:
            outcome.error = exc.reason
            outcomes.append(outcome)
            if exc.reason in ("not_configured", "limit_reached"):
                return outcomes, exc.reason
        except ContentLookupError as exc:
            outcome.error = f"content: {exc}"
            outcomes.append(outcome)
        else:
            outcomes.append(outcome)
        if delay and index < len(rows) - 1:
            time.sleep(delay)
    return outcomes, None


# --------------------------------------------------------------- metrics
def compute_metrics(outcomes: list[Outcome]) -> dict:
    """Accuracy of twist_correct, confusion matrix and misconception agreement."""
    judged = [o for o in outcomes if o.error is None]
    matrix = Counter((o.row.human_correct, o.model_correct) for o in judged)
    agree_twist = sum(1 for o in judged if o.row.human_correct == o.model_correct)

    # Misconception agreement: only rows a human marked as NOT correct. The model must
    # name the same misconception id (a model answer of 'none' counts as disagreement).
    incorrect_rows = [o for o in judged if not o.row.human_correct]
    agree_misconception = sum(1 for o in incorrect_rows if o.model_misconception == o.row.human_misconception)

    by_language: dict[str, tuple[int, int]] = {}
    for language in LANGUAGES:
        subset = [o for o in judged if o.row.language == language]
        by_language[language] = (sum(1 for o in subset if o.row.human_correct == o.model_correct), len(subset))

    return {
        "judged": len(judged),
        "errors": len(outcomes) - len(judged),
        "agree_twist": agree_twist,
        "matrix": matrix,
        "misconception_n": len(incorrect_rows),
        "agree_misconception": agree_misconception,
        "by_language": by_language,
        "disagreements": [
            o for o in judged
            if o.row.human_correct != o.model_correct
            or (not o.row.human_correct and o.model_misconception != o.row.human_misconception)
        ],
    }


def label(value: bool | None) -> str:
    return "correct" if value else "not correct"


# ---------------------------------------------------------------- report
def render_report(
    *, csv_path: Path, include_examples: bool, counts: dict[str, int], problems: list[tuple[int, str]],
    outcomes: list[Outcome], aborted: str | None, metrics: dict | None,
) -> str:
    lines: list[str] = ["# Bujhi evaluation results", ""]
    lines += [
        f"- Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"- Model setting: `{config.get_gemini_model() or 'not set'}`",
        f"- Input file: `{csv_path.name}`",
        f"- Rows read: {counts['read']}; excluded example rows: {counts['excluded_examples']}; "
        f"skipped as invalid: {len(problems)}; rows sent to the model: {len(outcomes)}",
        "",
    ]

    if include_examples:
        lines += [
            "> **WARNING: this report includes ILLUSTRATIVE EXAMPLE rows** (`source=example`). Those rows and their "
            "labels were written by the project author to show how the tool works. They are not real students and not "
            "real human evaluation. **Do not quote any number below as the performance of Bujhi.**",
            "",
        ]

    if aborted == "not_configured":
        lines += ["> **Evaluation stopped:** live AI is not configured. Set `GEMINI_API_KEY` and `GEMINI_MODEL` in `.env`.", ""]
    if aborted == "limit_reached":
        lines += ["> **Evaluation stopped early:** the `--max-calls` cap on live Gemini calls was reached. "
                  "Rows after that point were not evaluated. Raise the cap with `--max-calls N` if you really want more calls.", ""]

    if problems:
        lines += ["## Skipped rows (invalid)", "", "| CSV line | Reason |", "|---|---|"]
        lines += [f"| {line} | {cell(reason)} |" for line, reason in problems]
        lines.append("")

    if not metrics or metrics["judged"] == 0:
        lines += ["## Results", ""]
        if not outcomes and not include_examples and counts["excluded_examples"] and not problems:
            lines += [
                "**No real labelled rows were found, so no accuracy figures are reported.** "
                "The only rows in the file are illustrative examples (excluded). "
                "Add real, human-labelled rows with a `source` other than `example`, or run with `--include-examples` "
                "to see how the report looks.",
            ]
        elif not outcomes:
            lines += ["**No rows were evaluated, so no accuracy figures are reported.**"]
        else:
            lines += ["**No row produced a usable model result, so no accuracy figures are reported.**"]
        errors = Counter(o.error for o in outcomes if o.error)
        if errors:
            lines += ["", "Errors: " + ", ".join(f"{reason} x{count}" for reason, count in errors.items())]
        lines += [""]
    else:
        matrix = metrics["matrix"]
        lines += [
            "## Results", "",
            f"- Rows judged by the model: **{metrics['judged']}** (API/model errors: {metrics['errors']})",
            f"- Accuracy of `twist_correct` (model vs human): **{percent(metrics['agree_twist'], metrics['judged'])}**",
            f"- Misconception agreement (rows the human marked not correct; exact id match): "
            f"**{percent(metrics['agree_misconception'], metrics['misconception_n'])}**",
            "", "### Confusion matrix for `twist_correct`", "",
            "| Human label \\ Model says | correct | not correct |", "|---|---|---|",
            f"| correct | {matrix[(True, True)]} | {matrix[(True, False)]} |",
            f"| not correct | {matrix[(False, True)]} | {matrix[(False, False)]} |",
            "", "### Accuracy by answer language", "", "| Language | Accuracy |", "|---|---|",
        ]
        lines += [f"| {lang} | {percent(k, n)} |" for lang, (k, n) in metrics["by_language"].items()]
        lines += ["", "### Disagreements", ""]
        if metrics["disagreements"]:
            lines += ["| CSV line | Question | Language | Human | Model | Student answer |", "|---|---|---|---|---|---|"]
            for o in metrics["disagreements"]:
                human = f"{label(o.row.human_correct)} / {o.row.human_misconception}"
                model = f"{label(o.model_correct)} / {o.model_misconception}"
                lines.append(f"| {o.row.line} | {o.row.question_id} | {o.row.language} | {human} | {model} | {cell(o.row.answer)} |")
        else:
            lines += ["None in this run."]
        lines.append("")

        errored = [o for o in outcomes if o.error]
        if errored:
            lines += ["### Rows with API/model errors (not scored)", ""]
            lines += [f"- CSV line {o.row.line} ({o.row.question_id}): {o.error}" for o in errored]
            lines.append("")

    lines += [
        "## Method and limitations", "",
        "- Each row is judged by the same function the app uses (`diagnose_answers`), twist answer only; the recall answer is not part of this evaluation.",
        "- `twist_correct` accuracy is the share of rows where the model and the human label agree. Intervals are 95% Wilson score intervals; with few rows they are very wide.",
        "- Misconception agreement is computed only for rows the human marked not correct and requires the exact same misconception id (`other` must also match).",
        "- Results can change between runs, models and prompt versions. Run the script again after any change.",
        "- One human label per row, no inter-rater agreement, no calibration for question difficulty. Small, non-random samples do not show how Bujhi performs on other students, questions or languages.",
        "- Bangla and Banglish answers are judged by a general-purpose language model; spelling variation in Banglish is a known risk.",
        "- This report may contain student answers. Do not publish it unless the students (and, if needed, their guardians) agreed.",
        "",
    ]
    return "\n".join(lines)


# ------------------------------------------------------------------ main
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate Bujhi's diagnosis against human labels.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV, help="labelled answers (default: eval/labeled_answers.csv)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="report to write (default: eval/results.md)")
    parser.add_argument("--include-examples", action="store_true", help="also evaluate illustrative rows with source=example")
    parser.add_argument("--delay", type=float, default=0.0, help="seconds to wait between API calls")
    parser.add_argument("--max-calls", type=int, default=None,
                        help="most live Gemini calls to make (default: LIVE_QUESTION_LIMIT, normally 30)")
    args = parser.parse_args(argv)

    try:
        content = load_content()
        rows, problems, counts = load_rows(args.csv, content, args.include_examples)
    except (ContentError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    outcomes: list[Outcome] = []
    aborted: str | None = None
    if rows:
        max_calls = config.get_live_question_limit() if args.max_calls is None else max(0, args.max_calls)
        print(f"Evaluating {len(rows)} row(s) with the live model (at most {max_calls} live call(s))...")
        outcomes, aborted = run_evaluation(rows, content, delay=args.delay, budget=LiveBudget(max_calls))
    else:
        print("No rows to evaluate (no API calls made).")

    metrics = compute_metrics(outcomes) if outcomes else None
    report = render_report(
        csv_path=args.csv, include_examples=args.include_examples, counts=counts, problems=problems,
        outcomes=outcomes, aborted=aborted, metrics=metrics,
    )
    args.out.write_text(report, encoding="utf-8")
    print(f"Report written to {args.out}")

    if aborted == "not_configured":
        print("Live AI is not configured: set GEMINI_API_KEY and GEMINI_MODEL in .env.", file=sys.stderr)
        return 3
    if aborted == "limit_reached":
        print("Stopped early: the --max-calls cap was reached.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())