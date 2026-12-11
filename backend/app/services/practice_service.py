"""Student self-practice: an AI-made practice paper for any subject and any total marks.

* One AI call builds the whole paper with model answers; one AI call marks it.
* If the AI is busy / out of free quota, the paper is built from approved question-bank questions
  (never from unreleased exam papers) and marked with a quick offline check, so practice always works.
"""
from __future__ import annotations

import random

from sqlalchemy.orm import Session

from ..models import PaperQuestion, PracticePaper, Question, QuestionPaper, Subject
from ..utils.time import iso
from . import gemini_service as ai

# total marks -> sections (type, marks each, count). Follows the usual diploma pattern.
PATTERNS: dict[int, list[tuple[str, int, int]]] = {
    10: [("mcq", 1, 4), ("short", 2, 3)],
    20: [("mcq", 1, 5), ("short", 2, 5), ("long", 5, 1)],
    25: [("mcq", 1, 5), ("short", 2, 5), ("long", 5, 2)],
    50: [("mcq", 1, 10), ("short", 2, 5), ("long", 10, 3)],
    75: [("mcq", 1, 10), ("short", 3, 5), ("long", 10, 5)],
    100: [("mcq", 1, 10), ("short", 3, 10), ("long", 15, 4)],
}
MCQ_ONLY = "mcq_only"


def sections_for(total: int, style: str) -> list[dict]:
    if style == MCQ_ONLY:
        return [{"name": "A", "type": "mcq", "marks": 1, "count": max(5, min(total, 30))}]
    pattern = PATTERNS.get(total) or PATTERNS[min(PATTERNS, key=lambda k: abs(k - total))]
    return [{"name": "ABCD"[i], "type": t, "marks": m, "count": c} for i, (t, m, c) in enumerate(pattern)]


def _unit_plan(unit_nos: list[int], n: int) -> list[int]:
    plan = [unit_nos[i % len(unit_nos)] for i in range(n)]
    random.shuffle(plan)
    return plan


def _protected_ids(db: Session) -> set[int]:
    return {qid for (qid,) in db.query(PaperQuestion.question_id)
            .join(QuestionPaper, QuestionPaper.id == PaperQuestion.paper_id)
            .filter(QuestionPaper.released.is_(False))}


def _from_bank(db: Session, subject: Subject, unit_nos: list[int], sections: list[dict],
               difficulty: str) -> list[dict]:
    protected = _protected_ids(db)
    pool = [q for q in db.query(Question).filter(Question.subject_id == subject.id, Question.status == "approved")
            if q.id not in protected and (not q.unit or q.unit.unit_no in unit_nos)]
    random.shuffle(pool)
    if difficulty in ("Easy", "Medium", "Hard"):
        pool.sort(key=lambda q: q.difficulty != difficulty)
    used, out, no = set(), [], 0
    for sec in sections:
        want = "short" if sec["type"] == "fill" else sec["type"]
        cands = [q for q in pool if q.id not in used and (q.type == want or (want == "short" and q.type == "fill"))]
        for q in cands[:sec["count"]]:
            used.add(q.id)
            no += 1
            key = q.answer_key
            pts = (key.marking_points if key and key.marking_points else
                   [{"point": "Correct and complete answer", "marks": sec["marks"]}])
            scale = sec["marks"] / max(0.5, sum(float(p["marks"]) for p in pts))
            out.append({"no": no, "section": sec["name"], "type": q.type, "marks": sec["marks"],
                        "unit_no": q.unit.unit_no if q.unit else None, "topic": None, "text": q.text,
                        "options": q.options, "correct_option": q.correct_option, "hint": "",
                        "model_answer": key.model_answer if key else "",
                        "marking_points": [{"point": p["point"], "marks": round(float(p["marks"]) * scale * 2) / 2}
                                           for p in pts]})
    return out


def build(db: Session, student_id: int, subject: Subject, total_marks: int, unit_nos: list[int] | None,
          difficulty: str, style: str) -> PracticePaper:
    units = [u for u in subject.units if not unit_nos or u.unit_no in unit_nos] or list(subject.units)
    unit_nos = [u.unit_no for u in units]
    sections = sections_for(total_marks, style)
    n = sum(s["count"] for s in sections)
    questions, source, note = [], "AI", None
    try:
        got = ai.generate_practice_paper(
            subject_code=subject.code, subject_name=subject.name,
            units=[{"unit_no": u.unit_no, "title": u.title, "topics": [t.title for t in u.topics]} for u in units],
            total_marks=sum(s["count"] * s["marks"] for s in sections),
            difficulty=difficulty if difficulty in ("Easy", "Medium", "Hard") else "Mixed (easy, medium and hard)",
            sections=sections, unit_plan=_unit_plan(unit_nos, n))
        questions = _normalise(got, sections, unit_nos)
    except ai.AIServiceError as exc:
        note = str(exc)
    if len(questions) < max(1, n // 2):  # AI busy or returned too little -> question bank
        bank = _from_bank(db, subject, unit_nos, sections, difficulty)
        if bank:
            questions, source = bank, "Question bank"
    if not questions and style != MCQ_ONLY:  # no AI and no bank questions -> topic-based paper from the syllabus
        questions, source = _from_syllabus(units, sections, difficulty), "Syllabus (offline)"
    if not questions:
        raise ai.AIServiceError(note or "Could not prepare a practice paper right now. Please try again.")
    total = sum(q["marks"] for q in questions)
    p = PracticePaper(student_id=student_id, subject_id=subject.id, total_marks=total,
                      difficulty=difficulty or "Mixed", unit_nos=unit_nos, source=source, questions=questions,
                      time_minutes=max(10, round(total * 1.5 / 5) * 5))
    db.add(p)
    db.commit()
    return p


_OFFLINE = {
    1: ["Define {t}.", "What is meant by {t}?", "State the use of {t}."],
    2: ["Define {t} and give one example.", "List any two features of {t}.", "What is the purpose of {t}?"],
    3: ["Explain {t} briefly with an example.", "Write short notes on {t}.", "List and explain any three points about {t}."],
    5: ["Explain {t} with a suitable example.", "Describe {t} with a neat diagram or example.",
        "Discuss the working and uses of {t}."],
}


def _from_syllabus(units, sections: list[dict], difficulty: str) -> list[dict]:
    """Offline fallback: exam-style questions on real syllabus topics (no AI needed)."""
    pool = [(u.unit_no, t.title) for u in units for t in u.topics] or [(u.unit_no, u.title) for u in units]
    random.shuffle(pool)
    out, no, i = [], 0, 0
    for sec in sections:
        for _ in range(sec["count"]):
            unit_no, topic = pool[i % len(pool)]
            i += 1
            no += 1
            m = sec["marks"]
            tmpl = random.choice(_OFFLINE[1 if m <= 1 else 2 if m <= 2 else 3 if m <= 4 else 5])
            pts = ([("Correct definition / meaning", m)] if m <= 1 else
                   [("Correct definition / meaning", m / 2), ("Example or feature", m / 2)] if m <= 3 else
                   [("Definition / introduction", m * 0.2), ("Explanation of the main points", m * 0.4),
                    ("Example, diagram or program", m * 0.3), ("Uses / conclusion", m * 0.1)])
            mp = ai.rebalance_points(ai.AnswerKeyOut(model_answer="", marking_points=[
                ai.MarkingPoint(point=f"{a} – {topic}", marks=b) for a, b in pts]), m)
            out.append({"no": no, "section": sec["name"], "type": "short" if sec["type"] == "mcq" else sec["type"],
                        "marks": m, "unit_no": unit_no, "topic": topic, "text": tmpl.format(t=topic),
                        "options": None, "correct_option": None,
                        "hint": f"Unit {unit_no} – revise the topic “{topic}”.",
                        "model_answer": f"Refer to Unit {unit_no}: {topic}. A full answer covers: "
                                        + "; ".join(x.point.split(' – ')[0].lower() for x in mp.marking_points) + ".",
                        "marking_points": [x.model_dump() for x in mp.marking_points]})
    return out


def _normalise(got: list, sections: list[dict], unit_nos: list[int]) -> list[dict]:
    """Keep the AI output inside the requested pattern: right count, type and marks per section."""
    by_type: dict[str, list] = {}
    for q in got:
        by_type.setdefault(q.type if q.type in ("mcq", "short", "long", "fill") else "short", []).append(q)
    out, no, seen = [], 0, set()
    for sec in sections:
        cands = by_type.get(sec["type"], []) + (by_type.get("fill", []) if sec["type"] == "short" else [])
        taken = 0
        for q in cands:
            key = q.text.strip().lower()[:80]
            if taken >= sec["count"] or key in seen or not q.text.strip():
                continue
            if sec["type"] == "mcq" and (not q.options or len(q.options) < 2 or q.correct_option is None
                                         or not 0 <= q.correct_option < len(q.options)):
                continue
            seen.add(key)
            no += 1
            taken += 1
            key_ = ai.rebalance_points(ai.AnswerKeyOut(model_answer=q.model_answer or "",
                                                       marking_points=q.marking_points or []), sec["marks"])
            out.append({"no": no, "section": sec["name"], "type": sec["type"], "marks": sec["marks"],
                        "unit_no": q.unit_no if q.unit_no in unit_nos else None, "topic": q.topic,
                        "text": q.text.strip(), "options": q.options if sec["type"] == "mcq" else None,
                        "correct_option": q.correct_option if sec["type"] == "mcq" else None,
                        "hint": q.hint or "", "model_answer": key_.model_answer,
                        "marking_points": [p.model_dump() for p in key_.marking_points]})
    return out


def public_view(p: PracticePaper) -> dict:
    """What the student sees. Answers / marking schemes are hidden until the paper is submitted."""
    done = p.status == "submitted"
    qs = []
    for q in p.questions:
        d = {k: q.get(k) for k in ("no", "section", "type", "marks", "unit_no", "topic", "text", "hint",
                                   "attempt_limit")}
        if q.get("options"):
            d["options"] = q["options"]
        if done:
            d["model_answer"] = q.get("model_answer")
            d["marking_points"] = q.get("marking_points")
            d["correct_option"] = q.get("correct_option")
            d["result"] = (p.results or {}).get(str(q["no"]))
            d["answer"] = (p.answers or {}).get(str(q["no"]))
        qs.append(d)
    return {"id": p.id, "subject": {"id": p.subject_id, "code": p.subject.code, "name": p.subject.name},
            "total_marks": p.total_marks, "difficulty": p.difficulty, "unit_nos": p.unit_nos, "source": p.source,
            "status": p.status, "score": p.score, "time_minutes": p.time_minutes,
            "created_at": iso(p.created_at), "submitted_at": iso(p.submitted_at),
            "sections": _section_summary(p.questions), "questions": qs,
            "saved_answers": (p.answers or {}) if not done else None}


def _section_summary(questions: list[dict]) -> list[dict]:
    out: dict[str, dict] = {}
    for q in questions:
        s = out.setdefault(q["section"], {"name": q["section"], "type": q["type"], "marks": q["marks"], "count": 0})
        s["count"] += 1
    return list(out.values())


def evaluate(db: Session, p: PracticePaper, answers: dict[str, dict]) -> PracticePaper:
    from ..utils.time import utcnow
    results: dict[str, dict] = {}
    pending = []
    for q in p.questions:
        a = answers.get(str(q["no"])) or {}
        if q["type"] == "mcq":
            sel = a.get("selected_option")
            ok = sel is not None and sel == q.get("correct_option")
            results[str(q["no"])] = {"awarded": float(q["marks"]) if ok else 0.0, "correct": ok,
                                     "feedback": "Correct!" if ok else ("Not answered." if sel is None
                                                                        else "Not correct – see the right option.")}
        else:
            text = (a.get("answer_text") or "").strip()
            if not text:
                results[str(q["no"])] = {"awarded": 0.0, "feedback": "No answer written.", "points": [
                    {"point": m["point"], "awarded": 0, "max": m["marks"]} for m in q["marking_points"]]}
            else:
                pending.append({"no": q["no"], "text": q["text"], "marks": q["marks"],
                                "model_answer": q.get("model_answer") or "", "marking_points": q["marking_points"],
                                "answer": text})
    if pending:
        ai_res = {}
        try:
            subject_name = p.subject.name
            for i in range(0, len(pending), 8):
                ai_res.update(ai.evaluate_practice_batch(subject_name, pending[i:i + 8]))
        except ai.AIServiceError:
            pass
        for it in pending:
            r = ai_res.get(it["no"])
            if r:
                awarded = min(float(it["marks"]), max(0.0, round(r.awarded * 2) / 2))
                results[str(it["no"])] = {"awarded": awarded, "feedback": r.feedback,
                                          "points": [x.model_dump() for x in r.points]}
            else:
                results[str(it["no"])] = ai.local_practice_eval(it["answer"], it["model_answer"],
                                                                it["marking_points"], it["marks"])
    p.answers = answers
    p.results = results
    # 'answer any N' parts (previous papers): only the best N answers of that part count
    score, parts = 0.0, {}
    for q in p.questions:
        r = results.get(str(q["no"])) or {}
        if q.get("attempt_limit"):
            parts.setdefault(q["section"], (q["attempt_limit"], []))[1].append(r.get("awarded", 0))
        else:
            score += r.get("awarded", 0)
    for limit, marks in parts.values():
        score += sum(sorted(marks, reverse=True)[:limit])
    p.score = min(score, float(p.total_marks))
    p.status = "submitted"
    p.submitted_at = utcnow()
    db.commit()
    return p


def topic_feedback(p: PracticePaper) -> list[dict]:
    """Per-unit score so the student knows which unit to revise."""
    per: dict = {}
    for q in p.questions:
        r = (p.results or {}).get(str(q["no"])) or {}
        u = q.get("unit_no") or 0
        d = per.setdefault(u, {"unit_no": u, "got": 0.0, "max": 0})
        d["got"] += r.get("awarded", 0)
        d["max"] += q["marks"]
    return sorted(per.values(), key=lambda d: d["unit_no"])
