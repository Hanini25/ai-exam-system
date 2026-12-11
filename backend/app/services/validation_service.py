"""Module 5: Question Paper Validation and Quality Audit.

Pure rule-based checks (no AI). Each check returns status ok / warn / fail with a reason.
A paper can be submitted for review only when there is no 'fail', unless the faculty
member records a written override justification (which is logged).
"""
from __future__ import annotations

from collections import Counter, defaultdict

OK, WARN, FAIL = "ok", "warn", "fail"


def _check(key: str, label: str, status: str, detail: str) -> dict:
    return {"key": key, "label": label, "status": status, "detail": detail}


def _mix_percent(items: list[dict], field: str) -> dict[str, float]:
    total = sum(i["marks"] for i in items) or 1
    acc: dict[str, float] = defaultdict(float)
    for i in items:
        acc[i.get(field) or "Unknown"] += i["marks"]
    return {k: round(v * 100 / total, 1) for k, v in acc.items()}


def _mix_check(key: str, label: str, items: list[dict], field: str, target: dict, tol: float) -> dict:
    if not target:
        return _check(key, label, OK, "No target mix defined in the blueprint.")
    actual = _mix_percent(items, field)
    off = []
    for level, want in target.items():
        if not want and not actual.get(level):
            continue
        got = actual.get(level, 0.0)
        if abs(got - float(want)) > tol:
            off.append(f"{level}: {got:.0f}% (target {float(want):.0f}%)")
    actual_txt = ", ".join(f"{k} {v:.0f}%" for k, v in sorted(actual.items()))
    if not off:
        return _check(key, label, OK, f"Within ±{tol:.0f}% of target. Actual: {actual_txt}")
    return _check(key, label, WARN, "Outside tolerance: " + "; ".join(off))


def section_totals(sections: list[dict]) -> int:
    return sum(int(s.get("attempt") or s["count"]) * int(s["marks"]) for s in sections)


def validate_paper(template: dict, items: list[dict], subject_units: list[int], subject_cos: list[str],
                   similar_pairs: list[dict] | None = None, repeats: list[dict] | None = None,
                   tolerance: float = 10.0) -> dict:
    """
    template: {"total_marks": int, "sections": [...], "rules": {...}}
    items:    [{"question_id", "section", "marks", "unit_no", "difficulty", "bloom_level",
                "co_code", "has_answer_key", "answer_key_approved", "status", "type"}]
    similar_pairs: [{"a", "b", "score", "level"}]  (pairs inside this paper)
    repeats:       [{"question_id", "papers": [...]}] (questions used in recent approved papers)
    """
    checks: list[dict] = []
    sections = template.get("sections") or []
    rules = template.get("rules") or {}
    by_section: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        by_section[it["section"]].append(it)

    # 1. Question count per section
    problems = []
    for s in sections:
        got = len(by_section.get(s["name"], []))
        if got != int(s["count"]):
            problems.append(f"{s['name']}: {got} of {s['count']} questions")
    extra = set(by_section) - {s["name"] for s in sections}
    if extra:
        problems.append("Unknown section(s): " + ", ".join(sorted(extra)))
    checks.append(_check("section_counts", "Question count per section",
                         FAIL if problems else OK,
                         "; ".join(problems) if problems else "Every section has the required number of questions."))

    # 2. Marks per question
    problems = []
    for s in sections:
        wrong = [it for it in by_section.get(s["name"], []) if int(it["marks"]) != int(s["marks"])]
        if wrong:
            problems.append(f"{s['name']}: {len(wrong)} question(s) not {s['marks']} marks")
    checks.append(_check("marks_per_question", "Marks per question", FAIL if problems else OK,
                         "; ".join(problems) if problems else "All questions carry the marks set in the blueprint."))

    # 3. Question type per section
    problems = []
    for s in sections:
        if s.get("type"):
            wrong = [it for it in by_section.get(s["name"], []) if it.get("type") != s["type"]]
            if wrong:
                problems.append(f"{s['name']}: {len(wrong)} question(s) are not '{s['type']}'")
    checks.append(_check("question_types", "Question type per section", WARN if problems else OK,
                         "; ".join(problems) if problems else "Question types match the blueprint."))

    # 4. Total marks
    attempt_total = 0
    for s in sections:
        sec_items = by_section.get(s["name"], [])
        attempt = int(s.get("attempt") or s["count"])
        marks_sorted = sorted((int(i["marks"]) for i in sec_items), reverse=True)
        attempt_total += sum(marks_sorted[:attempt])
    expected = int(template.get("total_marks") or 0)
    checks.append(_check("total_marks", "Total marks", OK if attempt_total == expected else FAIL,
                         f"Paper totals {attempt_total} marks (blueprint: {expected})."))

    # 5. Unit coverage
    required = rules.get("required_units") or subject_units
    covered = {it.get("unit_no") for it in items if it.get("unit_no")}
    missing = [u for u in required if u not in covered]
    unit_counts = Counter(it.get("unit_no") for it in items if it.get("unit_no"))
    dist = ", ".join(f"U{u}: {n}" for u, n in sorted(unit_counts.items()))
    checks.append(_check("unit_coverage", "Syllabus (unit) coverage", FAIL if missing else OK,
                         (f"Missing unit(s): {', '.join(map(str, missing))}. " if missing else
                          "All required units are covered. ") + (f"Distribution: {dist}" if dist else "")))

    # 6. Difficulty mix / 7. Bloom's mix
    checks.append(_mix_check("difficulty_mix", "Difficulty level mix (by marks)", items, "difficulty",
                             rules.get("difficulty_mix") or {}, tolerance))
    checks.append(_mix_check("bloom_mix", "Bloom's taxonomy mix (by marks)", items, "bloom_level",
                             rules.get("bloom_mix") or {}, tolerance))

    # 8. Every question mapped to a CO
    unmapped = [it for it in items if not it.get("co_code")]
    checks.append(_check("co_mapped", "Every question mapped to a CO", FAIL if unmapped else OK,
                         f"{len(unmapped)} question(s) have no CO." if unmapped else "All questions are mapped."))

    # 9. CO coverage
    covered_cos = {it.get("co_code") for it in items if it.get("co_code")}
    missing_cos = [c for c in subject_cos if c not in covered_cos]
    status = OK if not missing_cos else (FAIL if rules.get("require_all_cos") else WARN)
    checks.append(_check("co_coverage", "Course Outcome coverage", status,
                         f"Not assessed: {', '.join(missing_cos)}" if missing_cos else "All COs are assessed."))

    # 10. Answer keys
    no_key = [it for it in items if not it.get("has_answer_key")]
    draft_key = [it for it in items if it.get("has_answer_key") and not it.get("answer_key_approved")]
    if no_key:
        checks.append(_check("answer_keys", "Answer key for every question", FAIL,
                             f"{len(no_key)} question(s) have no answer key."))
    elif draft_key:
        checks.append(_check("answer_keys", "Answer key for every question", WARN,
                             f"{len(draft_key)} answer key(s) are still drafts (not approved by faculty)."))
    else:
        checks.append(_check("answer_keys", "Answer key for every question", OK, "All answer keys approved."))

    # 11. Faculty-reviewed questions
    drafts = [it for it in items if it.get("status") != "approved"]
    checks.append(_check("questions_reviewed", "Questions reviewed by faculty", WARN if drafts else OK,
                         f"{len(drafts)} question(s) are still drafts (e.g. new AI questions). Review and approve them."
                         if drafts else "All questions are faculty-approved."))

    # 12. Duplicates / near-duplicates inside the paper
    similar_pairs = similar_pairs or []
    dups = [p for p in similar_pairs if p["level"] == "duplicate"]
    sims = [p for p in similar_pairs if p["level"] == "similar"]
    if dups:
        checks.append(_check("duplicates", "Duplicate / reworded questions", FAIL,
                             f"{len(dups)} duplicate pair(s) found, e.g. Q#{dups[0]['a']} and Q#{dups[0]['b']} "
                             f"(similarity {dups[0]['score']})."))
    elif sims:
        checks.append(_check("duplicates", "Duplicate / reworded questions", WARN,
                             f"{len(sims)} similar pair(s) found, e.g. Q#{sims[0]['a']} and Q#{sims[0]['b']} "
                             f"(similarity {sims[0]['score']})."))
    else:
        checks.append(_check("duplicates", "Duplicate / reworded questions", OK, "No duplicates found."))

    # 13. Repeated from recent papers
    repeats = repeats or []
    checks.append(_check("repeats", "Repeated from recent papers", WARN if repeats else OK,
                         f"{len(repeats)} question(s) appeared in recent approved papers." if repeats
                         else "No questions repeated from recent papers."))

    summary = Counter(c["status"] for c in checks)
    return {"checks": checks, "passed": summary.get(FAIL, 0) == 0,
            "summary": {"ok": summary.get(OK, 0), "warn": summary.get(WARN, 0), "fail": summary.get(FAIL, 0)},
            "computed_total": attempt_total}
