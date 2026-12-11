import pytest
"""Unit tests for the core academic logic (no database or internet needed).

Run from the backend folder:  pytest -q
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("AI_MODE", "mock")

from app.services import attainment_service as att  # noqa: E402
from app.services import gemini_service as ai  # noqa: E402
from app.services import similarity_service as sim  # noqa: E402
from app.services import validation_service as val  # noqa: E402

TEMPLATE = {
    "total_marks": 25,
    "sections": [
        {"name": "PART A", "type": "mcq", "count": 5, "attempt": 5, "marks": 1},
        {"name": "PART B", "type": "short", "count": 5, "attempt": 5, "marks": 2},
        {"name": "PART C", "type": "long", "count": 2, "attempt": 1, "marks": 10},
    ],
    "rules": {"required_units": [1, 2, 3, 4, 5], "difficulty_mix": {"Easy": 40, "Medium": 40, "Hard": 20}},
}


def make_items(**overrides):
    items = []
    qid = 0
    for sec in TEMPLATE["sections"]:
        for i in range(sec["count"]):
            qid += 1
            items.append({"question_id": qid, "section": sec["name"], "marks": sec["marks"], "type": sec["type"],
                          "unit_no": (qid % 5) + 1, "difficulty": ["Easy", "Medium", "Hard"][qid % 3],
                          "bloom_level": "Understand", "co_code": f"CO{(qid % 5) + 1}", "has_answer_key": True,
                          "answer_key_approved": True, "status": "approved"})
    for it in items:
        it.update(overrides)
    return items


def status_of(result, key):
    return next(c["status"] for c in result["checks"] if c["key"] == key)


# ------------------------------------------------------------------ validation (M5)
def test_valid_paper_passes():
    r = val.validate_paper(TEMPLATE, make_items(), [1, 2, 3, 4, 5], ["CO1", "CO2", "CO3", "CO4", "CO5"],
                           tolerance=40)
    assert r["passed"], r["checks"]
    assert r["computed_total"] == 25


def test_choice_section_counts_only_attempted_marks():
    assert val.section_totals(TEMPLATE["sections"]) == 25


def test_missing_question_fails_count_and_total():
    items = make_items()[:-3]  # remove last 3 questions
    r = val.validate_paper(TEMPLATE, items, [1, 2, 3, 4, 5], [])
    assert status_of(r, "section_counts") == "fail"
    assert not r["passed"]


def test_wrong_marks_fail():
    items = make_items()
    items[0]["marks"] = 2
    r = val.validate_paper(TEMPLATE, items, [1, 2, 3, 4, 5], [])
    assert status_of(r, "marks_per_question") == "fail"


def test_missing_unit_and_co():
    items = make_items(unit_no=1, co_code="CO1")
    r = val.validate_paper(TEMPLATE, items, [1, 2, 3, 4, 5], ["CO1", "CO2"])
    assert status_of(r, "unit_coverage") == "fail"
    assert status_of(r, "co_coverage") == "warn"


def test_missing_answer_key_and_draft_questions():
    items = make_items()
    items[0]["has_answer_key"] = False
    items[1]["status"] = "draft"
    r = val.validate_paper(TEMPLATE, items, [1, 2, 3, 4, 5], [])
    assert status_of(r, "answer_keys") == "fail"
    assert status_of(r, "questions_reviewed") == "warn"


def test_duplicates_fail():
    r = val.validate_paper(TEMPLATE, make_items(), [1, 2, 3, 4, 5], [],
                           similar_pairs=[{"a": 1, "b": 2, "score": 0.95, "level": "duplicate"}])
    assert status_of(r, "duplicates") == "fail"


def test_difficulty_mix_warns_when_far_off():
    r = val.validate_paper(TEMPLATE, make_items(difficulty="Hard"), [1, 2, 3, 4, 5], [], tolerance=10)
    assert status_of(r, "difficulty_mix") == "warn"


# ------------------------------------------------------------------ attainment (M12)
QUESTIONS = [{"question_id": 1, "co_code": "CO1", "max_marks": 10},
             {"question_id": 2, "co_code": "CO1", "max_marks": 10},
             {"question_id": 3, "co_code": "CO2", "max_marks": 5}]


def test_level_bands():
    bands = [70, 60, 50]
    assert att.level_for(75, bands) == 3
    assert att.level_for(65, bands) == 2
    assert att.level_for(55, bands) == 1
    assert att.level_for(10, bands) == 0


def test_co_attainment_counts_students_reaching_target():
    scores = {
        "s1": {1: 9, 2: 8, 3: 5},   # CO1 85% attained, CO2 100%
        "s2": {1: 5, 2: 5, 3: 1},   # CO1 50% not attained, CO2 20%
        "s3": {1: 7, 2: 6, 3: 4},   # CO1 65% attained, CO2 80%
        "s4": {1: 2},               # CO1 20%, CO2 not attempted
    }
    rows = {r["co_code"]: r for r in att.co_attainment(QUESTIONS, scores, 60, [70, 60, 50])}
    assert rows["CO1"]["students_attempted"] == 4
    assert rows["CO1"]["students_attained"] == 2
    assert rows["CO1"]["attainment_percent"] == 50.0
    assert rows["CO1"]["level"] == 1
    assert rows["CO2"]["students_attempted"] == 3      # s4 did not attempt CO2
    assert rows["CO2"]["attainment_percent"] == 66.7
    assert rows["CO2"]["level"] == 2


def test_unassessed_co_is_reported():
    rows = att.co_attainment(QUESTIONS, {"s1": {1: 10}}, 60, [70, 60, 50], ["CO1", "CO2", "CO3"])
    co3 = next(r for r in rows if r["co_code"] == "CO3")
    assert not co3["assessed"] and co3["level"] == 0


def test_po_attainment_weighted_average():
    co_rows = [{"co_code": "CO1", "level": 3, "assessed": True}, {"co_code": "CO2", "level": 1, "assessed": True}]
    matrix = [{"co_code": "CO1", "po_code": "PO1", "strength": 3},
              {"co_code": "CO2", "po_code": "PO1", "strength": 1},
              {"co_code": "CO2", "po_code": "PO2", "strength": 2}]
    rows = {r["po_code"]: r for r in att.po_attainment(co_rows, matrix, ["PO1", "PO2", "PO3"])}
    assert rows["PO1"]["attainment"] == 2.5          # (3*3 + 1*1) / (3+1)
    assert rows["PO2"]["attainment"] == 1.0
    assert rows["PO3"]["attainment"] is None


def test_paper_copo_mapping_weights():
    items = [{"question_no": 1, "section": "A", "co_code": "CO1", "marks": 5, "text": ""},
             {"question_no": 2, "section": "A", "co_code": "CO2", "marks": 15, "text": ""}]
    matrix = [{"co_code": "CO1", "po_code": "PO1", "strength": 3}]
    r = att.paper_copo_mapping(items, ["CO1", "CO2", "CO3"], matrix, ["PO1", "PO2"])
    weights = {x["co_code"]: x["weight_percent"] for x in r["co_rows"]}
    assert weights == {"CO1": 25.0, "CO2": 75.0, "CO3": 0.0}
    assert r["po_rows"][0]["covered"] and not r["po_rows"][1]["covered"]


def test_performance_flags_weak_students_and_topics():
    students = [{"id": 1, "name": "A", "register_no": "1"}, {"id": 2, "name": "B", "register_no": "2"}]
    qs = [{"question_id": 1, "co_code": "CO1", "unit_no": 1, "topic": "Lists", "max_marks": 10},
          {"question_id": 2, "co_code": "CO2", "unit_no": 2, "topic": "Loops", "max_marks": 10}]
    scores = {1: {1: 9, 2: 8}, 2: {1: 2, 2: 3}}
    r = att.performance(students, qs, scores, weak_threshold=50, support_threshold=40)
    assert r["class_average"] == 55.0
    assert [s["id"] for s in r["needs_support"]] == [2]
    assert r["students"][0]["rank"] == 1 and r["students"][0]["id"] == 1


# ------------------------------------------------------------------ similarity (M16)
def test_normalise_and_exact_duplicate():
    assert sim.normalise_text("  Define   CLASS and object? ") == "define class and object"


def test_local_embedding_similarity_ranks_reworded_question_higher():
    base = "Explain the different types of inheritance in Python with programs"
    reworded = "Describe various types of inheritance supported in Python with example programs"
    unrelated = "Write a program to copy the contents of one file to another"
    vb, vr, vu = (ai.local_embedding(sim.normalise_text(t)) for t in (base, reworded, unrelated))
    assert sim.cosine(vb, vr) > sim.cosine(vb, vu)


def test_compare_flags_levels():
    cands = [{"id": 1, "text": "Define class and object.", "vector": [1.0, 0.0]},
             {"id": 2, "text": "Something else", "vector": [0.85, 0.53]},
             {"id": 3, "text": "Far away", "vector": [0.0, 1.0]}]
    out = sim.compare("define class and object", [1.0, 0.0], cands, 0.9, 0.8)
    levels = {m["id"]: m["level"] for m in out}
    assert levels[1] == "duplicate" and levels[2] == "similar" and 3 not in levels


# ------------------------------------------------------------------ AI helpers (offline mode)
def test_answer_key_points_rebalanced_to_marks():
    out = ai.AnswerKeyOut(model_answer="x", marking_points=[ai.MarkingPoint(point="a", marks=3),
                                                            ai.MarkingPoint(point="b", marks=3)])
    fixed = ai.rebalance_points(out, 5)
    assert sum(p.marks for p in fixed.marking_points) == 5


def test_evaluation_is_clamped_to_max():
    out = ai.evaluate_answer(question="q", model_answer="m",
                             marking_points=[{"point": "definition of class", "marks": 1},
                                             {"point": "definition of object", "marks": 1}],
                             student_answer="A class is a blueprint and an object is an instance of a class. " * 5,
                             max_marks=2)
    assert 0 <= out.total <= 2
    assert all(p.awarded <= p.max for p in out.points)


def test_blank_answer_gets_zero():
    out = ai.evaluate_answer(question="q", model_answer="m", marking_points=[{"point": "x", "marks": 2}],
                             student_answer="   ", max_marks=2)
    assert out.total == 0


def test_rule_based_bloom_classification():
    assert ai.classify_question("Define tuple.", 2).bloom_level == "Remember"
    assert ai.classify_question("Compare list and tuple.", 5).bloom_level == "Analyze"
    assert ai.classify_question("Write a Python program to reverse a string.", 10).bloom_level == "Apply"


def test_mock_search_parser():
    f = ai._mock_parse("show hard long questions from unit 3 on dictionaries CO3", [{"code": "PYP-301",
                                                                                      "name": "Python Programming"}])
    assert f.unit_no == 3 and f.co_code == "CO3" and f.difficulty == "Hard" and f.question_type == "long"
    assert "dictionaries" in (f.keyword or "")


def test_mock_generation_respects_count_and_type():
    qs = ai._mock_generate([{"unit_no": 1, "title": "Intro", "topics": ["Variables", "Operators"]}],
                           [{"co_code": "CO1", "description": "d"}], "mcq", 1, 3, {"Easy": 2, "Hard": 1})
    assert len(qs) == 3 and all(q.type == "mcq" and len(q.options) == 4 for q in qs)


# ---------------------------------------------------------------- student AI practice paper
def test_practice_patterns_add_up():
    pytest.importorskip("sqlalchemy")
    from app.services.practice_service import PATTERNS, sections_for
    for total in PATTERNS:
        secs = sections_for(total, "exam")
        assert sum(s["count"] * s["marks"] for s in secs) == total
    assert sections_for(20, "mcq_only") == [{"name": "A", "type": "mcq", "marks": 1, "count": 20}]


def test_local_practice_eval_is_bounded():
    from app.services.gemini_service import local_practice_eval
    pts = [{"point": "Definition of list", "marks": 1}, {"point": "Example of list", "marks": 1}]
    good = local_practice_eval("A list is an ordered mutable collection. Example: a=[1,2]", "A list is an ordered "
                               "mutable collection of items. Example [1, 2, 3]", pts, 2)
    blank = local_practice_eval("", "anything", pts, 2)
    assert 0 < good["awarded"] <= 2
    assert blank["awarded"] == 0
