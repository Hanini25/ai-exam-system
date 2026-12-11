"""Module 12 (CO-PO attainment), Module 6 (paper CO-PO mapping) and Module 14 (performance analytics).

All functions are pure (plain Python data in, plain data out) so they can be unit tested
and explained easily in the project report.

CO attainment method (configurable in Settings):
  1. For each CO, a student's CO score % = marks scored / max marks of the questions
     mapped to that CO that the student attempted.
  2. A student "attains" the CO when the CO score % >= target (default 60%).
  3. CO attainment % = students attaining / students attempted x 100.
  4. Attainment level: >= band1 -> 3, >= band2 -> 2, >= band3 -> 1, else 0 (default 70/60/50).
PO attainment:
  PO = sum(CO level x CO-PO strength) / sum(CO-PO strength), over COs mapped to the PO.
"""
from __future__ import annotations

from collections import defaultdict


def level_for(percent: float, bands: list[float]) -> int:
    b3, b2, b1 = bands
    if percent >= b3:
        return 3
    if percent >= b2:
        return 2
    if percent >= b1:
        return 1
    return 0


def co_attainment(questions: list[dict], scores: dict, target_percent: float,
                  bands: list[float], co_codes: list[str] | None = None) -> list[dict]:
    """
    questions: [{"question_id", "co_code", "max_marks"}]
    scores:    {student_id: {question_id: marks_scored}}  (only attempted, verified answers)
    """
    q_by_id = {q["question_id"]: q for q in questions}
    codes = co_codes or sorted({q["co_code"] for q in questions if q.get("co_code")})
    rows = []
    for co in codes:
        attempted = attained = 0
        pct_sum = 0.0
        max_marks_total = sum(q["max_marks"] for q in questions if q.get("co_code") == co)
        for sid, answers in scores.items():
            got = mx = 0.0
            for qid, marks in answers.items():
                q = q_by_id.get(qid)
                if q and q.get("co_code") == co:
                    got += float(marks)
                    mx += float(q["max_marks"])
            if mx <= 0:
                continue
            attempted += 1
            pct = got * 100 / mx
            pct_sum += pct
            if pct >= target_percent:
                attained += 1
        percent = round(attained * 100 / attempted, 1) if attempted else 0.0
        rows.append({
            "co_code": co,
            "max_marks": max_marks_total,
            "students_attempted": attempted,
            "students_attained": attained,
            "attainment_percent": percent,
            "average_score_percent": round(pct_sum / attempted, 1) if attempted else 0.0,
            "level": level_for(percent, bands) if attempted else 0,
            "assessed": attempted > 0,
        })
    return rows


def po_attainment(co_rows: list[dict], matrix: list[dict], po_codes: list[str]) -> list[dict]:
    """matrix: [{"co_code", "po_code", "strength"}]"""
    co_level = {r["co_code"]: r["level"] for r in co_rows if r.get("assessed")}
    rows = []
    for po in po_codes:
        num = den = 0.0
        contributing = []
        for m in matrix:
            if m["po_code"] == po and m["co_code"] in co_level and m["strength"]:
                num += co_level[m["co_code"]] * m["strength"]
                den += m["strength"]
                contributing.append(m["co_code"])
        rows.append({"po_code": po, "attainment": round(num / den, 2) if den else None,
                     "contributing_cos": sorted(set(contributing))})
    return rows


def paper_copo_mapping(items: list[dict], co_codes: list[str], matrix: list[dict],
                       po_codes: list[str]) -> dict:
    """Module 6 for one paper. items: [{"question_no", "section", "co_code", "marks", "text"}]"""
    total = sum(i["marks"] for i in items) or 1
    co_rows = []
    for co in co_codes:
        qs = [i for i in items if i.get("co_code") == co]
        marks = sum(i["marks"] for i in qs)
        co_rows.append({"co_code": co, "questions": [f"{i['section']} Q{i['question_no']}" for i in qs],
                        "marks": marks, "weight_percent": round(marks * 100 / total, 1)})
    co_weight = {r["co_code"]: r["weight_percent"] for r in co_rows}
    po_rows = []
    for po in po_codes:
        linked = [m for m in matrix if m["po_code"] == po and m["strength"]]
        covered = [m for m in linked if co_weight.get(m["co_code"], 0) > 0]
        weighted = sum(co_weight[m["co_code"]] * m["strength"] for m in covered)
        po_rows.append({"po_code": po, "linked_cos": [m["co_code"] for m in linked],
                        "covered_cos": [m["co_code"] for m in covered],
                        "coverage_score": round(weighted / 3, 1),  # % of marks, weighted by strength/3
                        "covered": bool(covered)})
    return {"co_rows": co_rows, "po_rows": po_rows, "total_marks": total}


def performance(students: list[dict], questions: list[dict], scores: dict, weak_threshold: float,
                support_threshold: float) -> dict:
    """Module 14.
    students:  [{"id", "name", "register_no"}]
    questions: [{"question_id", "co_code", "unit_no", "topic", "max_marks"}]
    scores:    {student_id: {question_id: marks}}
    """
    q_by_id = {q["question_id"]: q for q in questions}
    student_rows = []
    unit_acc: dict = defaultdict(lambda: [0.0, 0.0])
    co_acc: dict = defaultdict(lambda: [0.0, 0.0])
    topic_acc: dict = defaultdict(lambda: [0.0, 0.0])

    for s in students:
        answers = scores.get(s["id"], {})
        got = mx = 0.0
        per_unit: dict = defaultdict(lambda: [0.0, 0.0])
        per_co: dict = defaultdict(lambda: [0.0, 0.0])
        for qid, marks in answers.items():
            q = q_by_id.get(qid)
            if not q:
                continue
            got += marks
            mx += q["max_marks"]
            for key, acc, local in ((q.get("unit_no"), unit_acc, per_unit), (q.get("co_code"), co_acc, per_co)):
                if key is not None:
                    acc[key][0] += marks
                    acc[key][1] += q["max_marks"]
                    local[key][0] += marks
                    local[key][1] += q["max_marks"]
            if q.get("topic"):
                topic_acc[(q.get("unit_no"), q["topic"])][0] += marks
                topic_acc[(q.get("unit_no"), q["topic"])][1] += q["max_marks"]
        if mx == 0:
            continue
        pct = round(got * 100 / mx, 1)
        student_rows.append({
            **s, "scored": got, "max": mx, "percent": pct,
            "unit_percent": {str(k): round(v[0] * 100 / v[1], 1) for k, v in per_unit.items() if v[1]},
            "co_percent": {k: round(v[0] * 100 / v[1], 1) for k, v in per_co.items() if v[1]},
            "needs_support": pct < support_threshold,
        })

    pcts = [r["percent"] for r in student_rows]
    student_rows.sort(key=lambda r: r["percent"], reverse=True)
    for rank, r in enumerate(student_rows, 1):
        r["rank"] = rank
    topics = [{"unit_no": u, "topic": t, "average_percent": round(v[0] * 100 / v[1], 1)}
              for (u, t), v in topic_acc.items() if v[1]]
    topics.sort(key=lambda r: r["average_percent"])
    return {
        "students": student_rows,
        "class_average": round(sum(pcts) / len(pcts), 1) if pcts else 0.0,
        "highest": max(pcts) if pcts else 0.0,
        "lowest": min(pcts) if pcts else 0.0,
        "unit_wise": [{"unit_no": k, "average_percent": round(v[0] * 100 / v[1], 1)}
                      for k, v in sorted(unit_acc.items()) if v[1]],
        "co_wise": [{"co_code": k, "average_percent": round(v[0] * 100 / v[1], 1)}
                    for k, v in sorted(co_acc.items()) if v[1]],
        "topics": topics,
        "weak_topics": [t for t in topics if t["average_percent"] < weak_threshold],
        "needs_support": [r for r in student_rows if r["needs_support"]],
    }
