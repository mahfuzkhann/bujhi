"""Analyse the paper classmate pilot.

Usage (from the project root):
    python pilot/analysis.py path/to/marks.csv

Expected CSV (one row per student, marks are 1 = judged correct, 0 = not correct,
empty = not answered / not marked). Any number of recall_* and twist_* columns is fine:

    student_id,recall_1,recall_2,recall_3,twist_1,twist_2,twist_3
    S01,1,1,0,0,1,0
    S02,1,1,1,1,0,0

recall_N and twist_N with the same N are a pair about the same concept.

Prints: recall %, twist %, and the Memorization Gap (recall % minus twist %, in
percentage points). Invalid cells are ignored and counted. No data is invented.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path


def read_marks(path: Path) -> tuple[dict[str, list[int]], dict[str, int], int]:
    """Return ({column: [0/1 marks]}, {"invalid": n, "blank": n}, student_rows)."""
    try:
        handle = path.open(newline="", encoding="utf-8-sig")
    except OSError as exc:
        raise ValueError(f"Cannot read {path}: {exc.strerror}.") from exc

    with handle:
        reader = csv.DictReader(handle)
        columns = [c.strip() for c in (reader.fieldnames or []) if c and c.strip()]
        recall_cols = [c for c in columns if c.lower().startswith("recall")]
        twist_cols = [c for c in columns if c.lower().startswith("twist")]
        if not recall_cols or not twist_cols:
            raise ValueError("The CSV needs at least one 'recall_...' column and one 'twist_...' column.")

        marks: dict[str, list[int]] = {c: [] for c in recall_cols + twist_cols}
        skipped = {"invalid": 0, "blank": 0}
        students = 0
        for record in reader:
            students += 1
            for column in marks:
                raw = (record.get(column) or "").strip()
                if raw == "":
                    skipped["blank"] += 1
                elif raw in ("0", "1"):
                    marks[column].append(int(raw))
                else:
                    skipped["invalid"] += 1
    return marks, skipped, students


def pct(values: list[int]) -> float | None:
    return 100 * sum(values) / len(values) if values else None


def fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1f}%"


def summarize(marks: dict[str, list[int]]) -> dict:
    recall_values = [v for c, vs in marks.items() if c.lower().startswith("recall") for v in vs]
    twist_values = [v for c, vs in marks.items() if c.lower().startswith("twist") for v in vs]
    recall_pct, twist_pct = pct(recall_values), pct(twist_values)
    gap = None if recall_pct is None or twist_pct is None else recall_pct - twist_pct
    return {
        "recall_n": len(recall_values), "twist_n": len(twist_values),
        "recall_pct": recall_pct, "twist_pct": twist_pct, "gap": gap,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compute recall %, twist % and the Memorization Gap from pilot marks.")
    parser.add_argument("csv_path", type=Path, help="CSV of marks (see the docstring for the format)")
    args = parser.parse_args(argv)

    try:
        marks, skipped, students = read_marks(args.csv_path)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    summary = summarize(marks)
    print(f"Students (rows): {students}")
    print(f"Recall marks used: {summary['recall_n']}  ->  Recall correct: {fmt(summary['recall_pct'])}")
    print(f"Twist marks used:  {summary['twist_n']}  ->  Twist correct:  {fmt(summary['twist_pct'])}")
    if summary["gap"] is None:
        print("Memorization Gap: n/a (needs at least one valid recall mark and one valid twist mark)")
    else:
        print(f"Memorization Gap (recall % minus twist %): {summary['gap']:+.1f} percentage points")
    print(f"Ignored cells: {skipped['blank']} blank, {skipped['invalid']} invalid (only 0 and 1 are accepted)")

    pairs = sorted(
        {c.split("_", 1)[1] for c in marks if c.lower().startswith("recall") and "_" in c}
        & {c.split("_", 1)[1] for c in marks if c.lower().startswith("twist") and "_" in c}
    )
    if pairs:
        print("\nPer concept pair:")
        for key in pairs:
            recall_col = next(c for c in marks if c.lower().startswith("recall") and c.split("_", 1)[-1] == key)
            twist_col = next(c for c in marks if c.lower().startswith("twist") and c.split("_", 1)[-1] == key)
            print(f"  pair {key}: recall {fmt(pct(marks[recall_col]))} (n={len(marks[recall_col])}), "
                  f"twist {fmt(pct(marks[twist_col]))} (n={len(marks[twist_col])})")

    print("\nA small classroom pilot is a rough indicator only. It is not a validated measurement.")
    return 0


if __name__ == "__main__":
    sys.exit(main())