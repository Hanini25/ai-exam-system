"""Shared logic for online tests: deadlines, auto-submit and auto-grading."""
from __future__ import annotations

import random
from datetime import timedelta

from sqlalchemy.orm import Session

from ..models import Question, StudentAnswer, Test, TestAttempt
from ..utils.time import utcnow

GRACE_SECONDS = 30  # network delay allowance for the final autosave


def test_question_ids(test: Test) -> list[int]:
    if test.paper_id and test.paper:
        return [it.question_id for it in test.paper.items]
    return list(test.question_ids or [])


def window_state(test: Test) -> str:
    now = utcnow()
    if test.is_practice:
        return "open"
    if test.start_time and now < test.start_time:
        return "upcoming"
    if test.end_time and now > test.end_time:
        return "closed"
    return "open"


def compute_deadline(test: Test, started_at) -> object:
    deadline = started_at + timedelta(minutes=test.duration_minutes)
    if test.end_time and not test.is_practice:
        deadline = min(deadline, test.end_time)
    return deadline


def make_order(test: Test) -> tuple[list[int], dict]:
    ids = test_question_ids(test)
    option_orders: dict[str, list[int]] = {}
    if test.randomise:
        ids = ids[:]
        random.shuffle(ids)
    return ids, option_orders


def option_order_for(attempt: TestAttempt, q: Question, randomise: bool) -> list[int]:
    """Stable shuffled option order per student/question (stored in the attempt)."""
    orders = dict(attempt.option_orders or {})
    key = str(q.id)
    if key not in orders:
        idx = list(range(len(q.options or [])))
        if randomise:
            random.shuffle(idx)
        orders[key] = idx
        attempt.option_orders = orders
    return orders[key]


def auto_grade(db: Session, attempt: TestAttempt) -> None:
    """Grade objective questions immediately (MCQ exact option; fill-in exact text match)."""
    for ans in attempt.answers:
        q = ans.question
        if q.type == "mcq":
            ans.final_marks = float(q.marks) if (ans.selected_option is not None
                                                 and ans.selected_option == q.correct_option) else 0.0
            ans.verified_at = utcnow()
        elif q.type == "fill" and q.answer_key and ans.answer_text:
            expected = q.answer_key.model_answer.strip().lower().rstrip(".")
            given = ans.answer_text.strip().lower().rstrip(".")
            if given == expected:
                ans.final_marks = float(q.marks)
                ans.verified_at = utcnow()
    update_status(attempt)


def choice_map(test: Test) -> dict[int, tuple[str, int]]:
    """For tests built from a paper: question_id -> (section, attempt) for 'answer any N' sections."""
    if not test.paper_id or not test.paper:
        return {}
    out = {}
    for sec in test.paper.template.sections:
        attempt = int(sec.get("attempt") or sec["count"])
        if attempt < int(sec["count"]):
            for it in test.paper.items:
                if it.section == sec["name"]:
                    out[it.question_id] = (sec["name"], attempt)
    return out


def max_marks(test: Test) -> float:
    """Maximum marks of a test. For a paper with 'answer any N' sections, only N questions count."""
    if test.paper_id and test.paper:
        total = 0.0
        for sec in test.paper.template.sections:
            marks = [it.marks for it in test.paper.items if it.section == sec["name"]]
            n = int(sec.get("attempt") or sec["count"])
            total += sum(sorted(marks, reverse=True)[:n])
        return total
    from ..models import Question as Q
    from sqlalchemy.orm import object_session
    db = object_session(test)
    ids = list(test.question_ids or [])
    return float(sum(q.marks for q in db.query(Q).filter(Q.id.in_(ids or [0])))) if db else 0.0


def section_info(test: Test) -> dict[int, dict]:
    """question_id -> {"section", "instruction"} so students see 'Answer any ONE question' etc."""
    if not test.paper_id or not test.paper:
        return {}
    secs = {s["name"]: s for s in test.paper.template.sections}
    out = {}
    for it in test.paper.items:
        s = secs.get(it.section) or {}
        out[it.question_id] = {"section": it.section, "instruction": s.get("instruction") or "",
                               "attempt": int(s.get("attempt") or s.get("count") or 0),
                               "count": int(s.get("count") or 0)}
    return out


def compute_total(attempt: TestAttempt) -> float:
    """Sum of final marks; in 'answer any N' sections only the best N answers count."""
    choices = choice_map(attempt.test)
    total = 0.0
    by_section: dict[str, list[float]] = {}
    for a in attempt.answers:
        if a.question_id in choices:
            by_section.setdefault(choices[a.question_id][0], []).append(a.final_marks or 0)
        else:
            total += a.final_marks or 0
    limits = {sec: n for sec, n in choices.values()}
    for sec, marks in by_section.items():
        total += sum(sorted(marks, reverse=True)[:limits[sec]])
    return total


def update_status(attempt: TestAttempt) -> None:
    if attempt.submitted_at is None:
        return
    qids = attempt.question_order or []
    answers = {a.question_id: a for a in attempt.answers}
    pending = [qid for qid in qids if qid in answers and answers[qid].final_marks is None
               and (answers[qid].answer_text or answers[qid].selected_option is not None)]
    attempt.total_marks = compute_total(attempt)
    attempt.status = "submitted" if pending else "evaluated"


def ensure_blank_answers(db: Session, attempt: TestAttempt) -> None:
    """Unanswered compulsory questions are recorded with 0 marks so analytics count them.
    Unanswered questions in 'answer any N' sections are simply not attempted (no record)."""
    have = {a.question_id for a in attempt.answers
            if (a.answer_text and a.answer_text.strip()) or a.selected_option is not None}
    choices = choice_map(attempt.test)
    # drop empty autosaved rows so they are treated like unanswered questions
    for a in list(attempt.answers):
        if a.question_id not in have:
            attempt.answers.remove(a)
    for qid in attempt.question_order or []:
        if qid not in have and qid not in choices:
            ans = StudentAnswer(attempt_id=attempt.id, question_id=qid, final_marks=0.0, verified_at=utcnow(),
                                faculty_remark="Not answered")
            db.add(ans)
            attempt.answers.append(ans)


def finalise(db: Session, attempt: TestAttempt, auto: bool) -> None:
    if attempt.submitted_at is not None:
        return
    attempt.submitted_at = min(utcnow(), attempt.deadline) if (auto and attempt.deadline) else utcnow()
    attempt.auto_submitted = auto
    db.flush()
    ensure_blank_answers(db, attempt)
    db.flush()
    auto_grade(db, attempt)


def finalise_if_expired(db: Session, attempt: TestAttempt) -> bool:
    """Server-side enforcement of the time limit (not only the browser timer)."""
    if attempt.submitted_at is None and attempt.deadline and \
            utcnow() > attempt.deadline + timedelta(seconds=GRACE_SECONDS):
        finalise(db, attempt, auto=True)
        return True
    return False


def sweep_expired(db: Session, test_id: int | None = None) -> int:
    q = db.query(TestAttempt).filter(TestAttempt.submitted_at.is_(None))
    if test_id:
        q = q.filter(TestAttempt.test_id == test_id)
    n = sum(1 for a in q.all() if finalise_if_expired(db, a))
    if n:
        db.commit()
    return n
