"""content.json is the single source of truth: validate it and the rules built on it."""
import copy
import json

import pytest

from app import config
from app.content import ContentError, ContentLookupError, load_content, validate_content
from app.demo import load_demo_library


@pytest.fixture
def raw():
    return json.loads(config.CONTENT_PATH.read_text(encoding="utf-8"))


def errors_for(data) -> list[str]:
    return validate_content(data).errors


# ------------------------------------------------------ the real file
def test_real_content_is_valid(raw):
    report = validate_content(raw)
    assert report.errors == []


def test_supplied_data_is_preserved(content):
    assert len(content.concepts) == 8 and {f"C{i}" for i in range(1, 9)} == set(content.concepts)
    assert {f"M{i}" for i in range(1, 8)} <= set(content.misconceptions)
    t5a = content.questions["T5a"]
    assert t5a["targets"] == ["M2", "M6"]                                     # kept exactly as supplied
    assert t5a["reference_reasoning"].startswith("About 28%.")
    assert content.concepts["C5"]["requires"] == ["C3", "C4"]
    assert content.questions["R2"]["text_en"] == "Define independent events."


def test_known_inconsistency_is_reported_as_a_warning_not_an_error(content):
    joined = " ".join(content.warnings)
    assert "T5a" in joined and "M6" in joined and "C4" in joined


def test_every_concept_has_a_recall_and_at_least_two_twists(content):
    for concept_id in content.concepts:
        assert len(content.questions_for(concept_id, "recall")) >= 1, concept_id
        assert len(content.questions_for(concept_id, "twist")) >= 2, concept_id


def test_every_item_has_english_and_bangla_text_and_is_unreviewed(content):
    for question in content.questions.values():
        assert question["text_en"].strip() and question["text_bn"].strip() and question["bn_reviewed"] is False
    for item in list(content.concepts.values()) + list(content.misconceptions.values()):
        assert item["name"].strip() and item["name_bn"].strip() and item["bn_reviewed"] is False


def test_c5_diagnosis_can_never_return_a_c4_misconception(content):
    for question_id in ("T5a", "T5b"):
        offered = [m["id"] for m in content.misconceptions_for_question(content.questions[question_id])]
        assert offered == ["M2"] and "M6" not in offered


def test_misconceptions_offered_always_belong_to_the_questions_own_concept(content):
    for question in content.questions.values():
        if question["type"] == "twist":
            for misconception in content.misconceptions_for_question(question):
                assert misconception["concept_id"] == question["concept_id"], question["id"]


def test_question_without_valid_targets_gets_all_misconceptions_of_its_concept(content):
    question = {"concept_id": "C2", "targets": ["M6"]}   # M6 belongs to C4
    assert [m["id"] for m in content.misconceptions_for_question(question)] == ["M1", "M7"]


def test_the_public_payload_never_contains_answers(content):
    text = json.dumps(content.public_payload(), ensure_ascii=False)
    assert "reference_reasoning" not in text and "About 28%" not in text and "targets" not in text


def test_retest_is_always_a_different_twist_of_the_same_concept(content):
    for concept_id in content.concepts:
        for twist in content.questions_for(concept_id, "twist"):
            retest = content.pick_retest_question(concept_id, twist["id"], None, [])
            assert retest and retest != twist["id"] and content.questions[retest]["concept_id"] == concept_id


def test_retest_prefers_the_diagnosed_misconception_and_skips_seen_questions(content):
    assert content.pick_retest_question("C2", "T2a", "M7", []) == "T2c"
    assert content.pick_retest_question("C2", "T2a", None, ["T2b"]) == "T2c"
    assert content.pick_retest_question("C1", "T1a", None, ["T1b"]) is None


def test_lookup_errors_for_mismatched_ids(content):
    with pytest.raises(ContentLookupError):
        content.get_pair("C5", "R2", "T5a")      # recall question from another concept
    with pytest.raises(ContentLookupError):
        content.get_pair("C5", "R5", "T2a")      # twist question from another concept
    with pytest.raises(ContentLookupError):
        content.get_twist("C5", "R5")            # a recall question is not a twist
    with pytest.raises(ContentLookupError):
        content.get_twist("C99", "T5a")


# ------------------------------------------- the demo numbers are correct
def test_t5a_numbers_are_internally_consistent(content):
    # 1000 essays, 2% AI-written = 20; 95% of those flagged = 19; 5% of 980 human = 49 flagged.
    flagged_ai, flagged_human = round(1000 * 0.02 * 0.95), round(1000 * 0.98 * 0.05)
    assert (flagged_ai, flagged_human) == (19, 49)
    assert round(flagged_ai / (flagged_ai + flagged_human), 2) == 0.28            # not 19 / 1000
    assert "19 / (19 + 49)" in content.questions["T5a"]["reference_reasoning"]


def test_t5b_numbers_are_internally_consistent(content):
    sick_flagged, healthy_flagged = round(1000 * 0.01 * 0.90), round(1000 * 0.99 * 0.10)
    assert (sick_flagged, healthy_flagged) == (9, 99)
    assert sick_flagged / (sick_flagged + healthy_flagged) == pytest.approx(1 / 12)


def test_demo_cache_is_consistent_with_content(content):
    library = load_demo_library(content)
    assert library.available
    ids = {s.id for s in library.samples}
    assert {"c5_memorizing", "c5_understood", "c5_retest_understood", "c2_gamblers_fallacy"} <= ids
    for sample in library.samples:
        assert sample.twist_question_id != sample.retest_question_id
    memorizing = next(s for s in library.samples if s.id == "c5_memorizing")
    assert memorizing.twist_question_id == "T5a" and memorizing.model_output.misconception_id == "M2"
    assert any(s.twist_question_id == "T2a" for s in library.samples)             # the required T2a demo


def test_demo_verdicts_come_from_code(content):
    by_id = {s.id: s.result for s in load_demo_library(content).to_response(content).samples}
    assert by_id["c5_memorizing"].verdict == "memorized_maybe"
    assert by_id["c5_memorizing"].confidence_sentence == "The student was 5/5 confident, but the twist answer shows a gap."
    assert by_id["c5_understood"].verdict == "understood"
    assert by_id["c5_understood"].confidence_sentence == "The student understood it, but doubted themselves."


# --------------------------------------------- validation catches mistakes
def mutated(raw, change):
    data = copy.deepcopy(raw)
    change(data)
    return errors_for(data)


def test_duplicate_ids_are_rejected(raw):
    errors = mutated(raw, lambda d: d["questions"][0].update(id="C1"))
    assert any("Duplicate id 'C1'" in e for e in errors)


def test_reserved_ids_are_rejected(raw):
    assert any("reserved" in e for e in mutated(raw, lambda d: d["misconceptions"][0].update(id="none")))


def test_unknown_concept_reference_is_rejected(raw):
    assert any("not a known concept id" in e for e in mutated(raw, lambda d: d["questions"][0].update(concept_id="C99")))
    assert any("not a known concept id" in e for e in mutated(raw, lambda d: d["misconceptions"][0].update(concept_id="C99")))


def test_unknown_prerequisite_is_rejected(raw):
    assert any("prerequisite" in e for e in mutated(raw, lambda d: d["concepts"][1].update(requires=["C99"])))


def test_prerequisite_cycle_is_rejected(raw):
    assert any("cycle" in e.lower() for e in mutated(raw, lambda d: d["concepts"][0].update(requires=["C5"])))


def test_invalid_question_type_is_rejected(raw):
    assert any("'type'" in e for e in mutated(raw, lambda d: d["questions"][0].update(type="quiz")))


def test_unknown_target_is_rejected(raw):
    errors = mutated(raw, lambda d: next(q for q in d["questions"] if q["id"] == "T2a").update(targets=["M99"]))
    assert any("unknown misconception" in e for e in errors)


def test_twist_without_targets_field_is_rejected(raw):
    def change(d):
        del next(q for q in d["questions"] if q["id"] == "T2a")["targets"]
    assert any("targets" in e for e in mutated(raw, change))


@pytest.mark.parametrize("field", ["text_bn", "text_en", "reference_reasoning"])
def test_missing_required_question_fields_are_rejected(raw, field):
    assert any(field in e for e in mutated(raw, lambda d: d["questions"][0].update({field: ""})))


@pytest.mark.parametrize("where, field", [("concepts", "name_bn"), ("misconceptions", "name_bn"), ("misconceptions", "name")])
def test_missing_bangla_or_name_fields_are_rejected(raw, where, field):
    assert any(field in e for e in mutated(raw, lambda d: d[where][0].pop(field)))


def test_bn_reviewed_flag_is_required(raw):
    assert any("bn_reviewed" in e for e in mutated(raw, lambda d: d["questions"][0].pop("bn_reviewed")))


def test_each_concept_needs_a_recall_and_two_twists(raw):
    def change(d):
        d["questions"] = [q for q in d["questions"] if q["id"] != "T1b"]
    assert any("C1" in e and "twist" in e for e in mutated(raw, change))
    def change_recall(d):
        d["questions"] = [q for q in d["questions"] if q["id"] != "R1"]
    assert any("C1" in e and "recall" in e for e in mutated(raw, change_recall))


def test_top_level_must_be_an_object():
    assert errors_for([]) and errors_for(None)


def test_load_content_reports_bad_json_clearly(tmp_path):
    bad = tmp_path / "content.json"
    bad.write_text("{ not json", encoding="utf-8")
    with pytest.raises(ContentError, match="not valid JSON"):
        load_content(bad)
    with pytest.raises(ContentError, match="Cannot read"):
        load_content(tmp_path / "missing.json")