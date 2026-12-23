"""The evaluation script and the pilot analysis (no API calls, no network)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load_script(relative: str):
    spec = importlib.util.spec_from_file_location(Path(relative).stem, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module          # dataclasses needs the module to be registered
    spec.loader.exec_module(module)
    return module


run_eval = load_script("eval/run_eval.py")
analysis = load_script("pilot/analysis.py")

HEADER = "source,question_id,language,student_answer,human_twist_correct,human_misconception_id\n"


def write_csv(path, *rows):
    path.write_text(HEADER + "\n".join(rows) + "\n", encoding="utf-8")
    return path


# ------------------------------------------------------------ eval: helpers
def test_parse_bool():
    assert [run_eval.parse_bool(v) for v in ("TRUE", "yes", "1", " false ", "No", "0")] == [True, True, True, False, False, False]
    assert run_eval.parse_bool("maybe") is None and run_eval.parse_bool("") is None


def test_wilson_interval():
    assert run_eval.wilson_interval(0, 0) is None
    low, high = run_eval.wilson_interval(8, 10)
    assert low == pytest.approx(0.490, abs=0.01) and high == pytest.approx(0.943, abs=0.01)
    assert run_eval.wilson_interval(10, 10)[1] == 1.0
    assert run_eval.percent(0, 0) == "n/a (no rows)"


# ------------------------------------------------------- eval: CSV reading
def test_shipped_csv_has_ten_clearly_labelled_example_rows(content):
    csv_path = ROOT / "eval" / "labeled_answers.csv"
    rows, problems, counts = run_eval.load_rows(csv_path, content, include_examples=True)
    assert counts["read"] == 10 and len(rows) == 10 and problems == []
    assert {r.source for r in rows} == {"example"}
    assert {"banglish", "bn", "en"} <= {r.language for r in rows}
    assert sum(r.language == "banglish" for r in rows) >= 2


def test_examples_are_excluded_by_default(content):
    rows, problems, counts = run_eval.load_rows(ROOT / "eval" / "labeled_answers.csv", content, include_examples=False)
    assert rows == [] and counts["excluded_examples"] == 10


def test_real_rows_are_kept_and_invalid_rows_are_reported(content, tmp_path):
    path = write_csv(
        tmp_path / "labels.csv",
        'pilot,T2a,en,"1/2, coins have no memory",true,none',
        'pilot,T2a,en,"tails is due",false,M1',
        'pilot,T99,en,"unknown question",true,none',
        'pilot,R2,en,"a recall question, not a twist",true,none',
        "pilot,T2a,fr,bonjour,true,none",
        "pilot,T2a,en,,true,none",
        "pilot,T2a,en,answer,maybe,none",
        "pilot,T2a,en,answer,true,M1",
        "pilot,T2a,en,answer,false,M6",
        "pilot,T2a,en,answer,false,",
        ",T2a,en,answer,true,none",
    )
    rows, problems, counts = run_eval.load_rows(path, content, include_examples=False)
    assert [r.line for r in rows] == [2, 3] and counts["read"] == 11 and len(problems) == 9
    reasons = " ".join(reason for _, reason in problems)
    assert "not a known twist question" in reasons and "must be one of en, bn, banglish" in reasons
    assert "must be 'none'" in reasons and "M6" in reasons


def test_missing_columns_or_file_raise(content, tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("source,question_id\nreal,T2a\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing required column"):
        run_eval.load_rows(bad, content, False)
    with pytest.raises(ValueError, match="Cannot read"):
        run_eval.load_rows(tmp_path / "nope.csv", content, False)


# ----------------------------------------------- eval: metrics and report
class FakeResult:
    def __init__(self, twist_correct, misconception_id):
        self.twist_correct, self.misconception_id = twist_correct, misconception_id


def test_metrics_confusion_matrix_and_disagreements(content, tmp_path):
    path = write_csv(
        tmp_path / "labels.csv",
        'real,T2a,en,"answer one",true,none',
        'real,T2a,en,"answer two",false,M1',
        'real,T2a,banglish,"answer three",false,M1',
        'real,T2a,en,"answer four",true,none',
    )
    rows, _, _ = run_eval.load_rows(path, content, False)
    scripted = {"answer one": FakeResult(True, "none"), "answer two": FakeResult(False, "M1"),
                "answer three": FakeResult(False, "other"), "answer four": FakeResult(False, "M1")}

    def fake_diagnose(_content, **kwargs):
        return scripted[kwargs["twist_answer"]]

    outcomes, aborted = run_eval.run_evaluation(rows, content, diagnose=fake_diagnose)
    metrics = run_eval.compute_metrics(outcomes)
    assert aborted is None and metrics["judged"] == 4
    assert metrics["agree_twist"] == 3                                   # rows 1, 2, 3 agree on correctness
    assert metrics["matrix"][(True, True)] == 1 and metrics["matrix"][(True, False)] == 1
    assert metrics["matrix"][(False, False)] == 2 and metrics["matrix"][(False, True)] == 0
    assert metrics["misconception_n"] == 2 and metrics["agree_misconception"] == 1   # row 3 said 'other'
    assert len(metrics["disagreements"]) == 2

    report = run_eval.render_report(
        csv_path=path, include_examples=False, counts={"read": 4, "excluded_examples": 0}, problems=[],
        outcomes=outcomes, aborted=None, metrics=metrics)
    assert "75.0% (3/4" in report and "Confusion matrix" in report and "Disagreements" in report
    assert "WARNING" not in report


def test_report_with_no_real_rows_reports_no_numbers(content):
    report = run_eval.render_report(
        csv_path=Path("labeled_answers.csv"), include_examples=False, counts={"read": 10, "excluded_examples": 10},
        problems=[], outcomes=[], aborted=None, metrics=None)
    assert "No real labelled rows were found" in report and "%" not in report.split("## Results")[1].split("## Method")[0]


def test_report_warns_when_examples_are_included(content):
    report = run_eval.render_report(
        csv_path=Path("x.csv"), include_examples=True, counts={"read": 1, "excluded_examples": 0}, problems=[],
        outcomes=[], aborted=None, metrics=None)
    assert "ILLUSTRATIVE EXAMPLE rows" in report and "Do not quote" in report


def test_evaluation_stops_when_live_ai_is_not_configured(content, tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    path = write_csv(tmp_path / "labels.csv", 'real,T2a,en,"a",true,none', 'real,T2a,en,"b",true,none')
    rows, _, _ = run_eval.load_rows(path, content, False)
    outcomes, aborted = run_eval.run_evaluation(rows, content)
    assert aborted == "not_configured" and len(outcomes) == 1 and outcomes[0].error == "not_configured"


def test_main_makes_no_api_call_when_there_is_nothing_to_evaluate(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GEMINI_API_KEY")                                   # would fail if the API were needed
    out = tmp_path / "results.md"
    code = run_eval.main(["--csv", str(ROOT / "eval" / "labeled_answers.csv"), "--out", str(out)])
    assert code == 0 and "No real labelled rows were found" in out.read_text(encoding="utf-8")


def test_main_returns_an_error_code_for_a_bad_csv(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("nonsense\n", encoding="utf-8")
    assert run_eval.main(["--csv", str(bad), "--out", str(tmp_path / "r.md")]) == 2


# ------------------------------------------------------- pilot analysis
def test_pilot_analysis_computes_recall_twist_and_gap(tmp_path, capsys):
    marks = tmp_path / "marks.csv"
    marks.write_text(
        "student_id,recall_1,recall_2,recall_3,twist_1,twist_2,twist_3\n"
        "S01,1,1,0,0,1,0\n"
        "S02,1,1,1,1,0,0\n"
        "S03,1,,1,0,x,0\n", encoding="utf-8")
    assert analysis.main([str(marks)]) == 0
    printed = capsys.readouterr().out
    assert "Recall correct: 87.5%" in printed        # 7 of 8 valid recall marks
    assert "Twist correct:  25.0%" in printed        # 2 of 8 valid twist marks
    assert "+62.5 percentage points" in printed
    assert "1 blank, 1 invalid" in printed and "pair 1:" in printed


def test_pilot_analysis_handles_missing_empty_or_bad_files(tmp_path, capsys):
    assert analysis.main([str(tmp_path / "nope.csv")]) == 2
    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    assert analysis.main([str(empty)]) == 2
    header_only = tmp_path / "header.csv"
    header_only.write_text("student_id,recall_1,twist_1\n", encoding="utf-8")
    assert analysis.main([str(header_only)]) == 0
    assert "n/a" in capsys.readouterr().out
    wrong = tmp_path / "wrong.csv"
    wrong.write_text("name,score\nA,1\n", encoding="utf-8")
    assert analysis.main([str(wrong)]) == 2


# --------------------------------------------------- eval: --max-calls cap
def test_evaluation_stops_when_the_call_cap_is_reached(content, tmp_path, install_fake):
    from app.usage_limit import LiveBudget
    from tests.conftest import diag_json

    fake = install_fake(diag_json(twist_correct=True, misconception_id="none", evidence=""))
    path = write_csv(
        tmp_path / "labels.csv",
        'real,T2a,en,"answer one",true,none', 'real,T2a,en,"answer two",true,none', 'real,T2a,en,"answer three",true,none')
    rows, _, _ = run_eval.load_rows(path, content, False)
    outcomes, aborted = run_eval.run_evaluation(rows, content, budget=LiveBudget(2))
    assert aborted == "limit_reached" and fake.calls == 2
    assert [o.error for o in outcomes] == [None, None, "limit_reached"]


def test_main_respects_max_calls_and_says_so_in_the_report(tmp_path, install_fake, monkeypatch):
    from tests.conftest import diag_json

    fake = install_fake(diag_json(twist_correct=True, misconception_id="none", evidence=""))
    path = write_csv(tmp_path / "labels.csv", *[f'real,T2a,en,"distinct answer {i}",true,none' for i in range(4)])
    out = tmp_path / "results.md"
    assert run_eval.main(["--csv", str(path), "--out", str(out), "--max-calls", "3"]) == 0
    assert fake.calls == 3
    assert "stopped early" in out.read_text(encoding="utf-8")


def test_default_call_cap_follows_the_live_question_limit(tmp_path, install_fake, monkeypatch):
    from tests.conftest import diag_json

    monkeypatch.setenv("LIVE_QUESTION_LIMIT", "1")
    fake = install_fake(diag_json(twist_correct=True, misconception_id="none", evidence=""))
    path = write_csv(tmp_path / "labels.csv", 'real,T2a,en,"a1",true,none', 'real,T2a,en,"a2",true,none')
    run_eval.main(["--csv", str(path), "--out", str(tmp_path / "r.md")])
    assert fake.calls == 1