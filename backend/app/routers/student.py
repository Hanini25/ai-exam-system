"""Module 13 (student side): taking timed online tests, practice mode and own results."""
import random
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from ..odm import IntegrityError
from ..odm import Session

from ..auth.deps import require_role
from ..database import get_db
from ..models import PracticePaper, Question, StudentAnswer, Subject, Test, TestAttempt, User
from ..schemas.requests import AnswersIn, PracticeCheckIn, PracticeStartIn
from ..services import practice_service, test_service
from ..services.audit import log_action
from ..utils.queries import department_subject_ids, unreleased_question_ids
from ..utils.time import iso, utcnow

router = APIRouter(prefix="/api/student", tags=["Student portal"])
student = require_role("student")


def _visible_tests(db: Session, user: User):
    q = db.query(Test).filter(Test.published.is_(True))
    if user.department_id:
        q = q.filter(Test.subject_id.in_(department_subject_ids(db, user.department_id)))
    return q


def _award_badges(db: Session, user: User) -> list[str]:
    """New badges earned by this action (shown as a celebration in the app)."""
    try:
        from ..services import badge_service
        return badge_service.progress(db, user)["new_badges"]
    except Exception:  # noqa: BLE001  (badges must never break a submission)
        return []


@router.get("/tests")
def my_tests(db: Session = Depends(get_db), user: User = Depends(student)):
    out = []
    for t in _visible_tests(db, user).order_by(Test.start_time.desc()).all():
        a = db.query(TestAttempt).filter(TestAttempt.test_id == t.id, TestAttempt.student_id == user.id).first()
        if a:
            test_service.finalise_if_expired(db, a)
        out.append({"id": t.id, "title": t.title, "subject": f"{t.subject.code} - {t.subject.name}",
                    "start_time": iso(t.start_time), "end_time": iso(t.end_time),
                    "duration_minutes": t.duration_minutes, "is_practice": t.is_practice,
                    "question_count": len(test_service.test_question_ids(t)),
                    "state": test_service.window_state(t),
                    "attempt_status": a.status if a else None,
                    "submitted": bool(a and a.submitted_at),
                    "results_released": t.results_released})
    db.commit()
    return out


def _question_payload(attempt: TestAttempt, q: Question, randomise: bool) -> dict:
    d = {"question_id": q.id, "text": q.text, "type": q.type, "marks": q.marks}
    if q.type == "mcq" and q.options:
        order = test_service.option_order_for(attempt, q, randomise)
        d["options"] = [{"index": i, "text": q.options[i]} for i in order]  # original index kept
    return d


def _attempt_payload(db: Session, a: TestAttempt) -> dict:
    qs = {q.id: q for q in db.query(Question).filter(Question.id.in_(a.question_order or [0]))}
    saved = {x.question_id: x for x in a.answers}
    secs = test_service.section_info(a.test)
    questions = []
    for qid in a.question_order or []:
        if qid in qs:
            p = _question_payload(a, qs[qid], a.test.randomise)
            s = saved.get(qid)
            p["answer_text"] = s.answer_text if s else None
            p["selected_option"] = s.selected_option if s else None
            if qid in secs:
                p.update(secs[qid])
            questions.append(p)
    return {"attempt_id": a.id, "test_id": a.test_id, "title": a.test.title, "is_practice": a.test.is_practice,
            "deadline": iso(a.deadline), "server_time": iso(utcnow()), "submitted": a.submitted_at is not None,
            "max_marks": test_service.max_marks(a.test), "questions": questions}


@router.post("/tests/{test_id}/start")
def start_test(test_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(student)):
    t = _visible_tests(db, user).filter(Test.id == test_id).first()
    if not t:
        raise HTTPException(404, "Test not found")
    a = db.query(TestAttempt).filter(TestAttempt.test_id == t.id, TestAttempt.student_id == user.id).first()
    if a:
        if test_service.finalise_if_expired(db, a):
            db.commit()
        if a.submitted_at:
            raise HTTPException(409, "You have already submitted this test")
        payload = _attempt_payload(db, a)
        db.commit()
        return payload
    state = test_service.window_state(t)
    if state != "open":
        raise HTTPException(409, "This test has not started yet" if state == "upcoming" else "This test is closed")
    order, opts = test_service.make_order(t)
    if not order:
        raise HTTPException(409, "This test has no questions")
    now = utcnow()
    a = TestAttempt(test_id=t.id, student_id=user.id, started_at=now, deadline=test_service.compute_deadline(t, now),
                    question_order=order, option_orders=opts, status="in_progress")
    db.add(a)
    try:
        db.flush()
    except IntegrityError:  # double click: attempt created by another request
        db.rollback()
        return start_test(test_id, request, db, user)
    payload = _attempt_payload(db, a)
    db.commit()
    log_action(db, user.id, "start_test", "test", t.id, None, request)
    return payload


def _own_attempt(db: Session, attempt_id: int, user: User) -> TestAttempt:
    a = db.get(TestAttempt, attempt_id)
    if not a or a.student_id != user.id:
        raise HTTPException(404, "Attempt not found")
    return a


def _save(db: Session, a: TestAttempt, data: AnswersIn) -> int:
    allowed = set(a.question_order or [])
    existing = {x.question_id: x for x in a.answers}
    saved = 0
    for item in data.answers:
        if item.question_id not in allowed:
            continue
        ans = existing.get(item.question_id)
        if ans is None:
            ans = StudentAnswer(attempt_id=a.id, question_id=item.question_id)
            db.add(ans)
            a.answers.append(ans)
            existing[item.question_id] = ans
        ans.answer_text = item.answer_text
        ans.selected_option = item.selected_option
        saved += 1
    return saved


@router.put("/attempts/{attempt_id}/answers")
def autosave(attempt_id: int, data: AnswersIn, db: Session = Depends(get_db), user: User = Depends(student)):
    a = _own_attempt(db, attempt_id, user)
    if a.submitted_at:
        raise HTTPException(409, "Test already submitted")
    if test_service.finalise_if_expired(db, a):
        db.commit()
        raise HTTPException(409, "Time is over. Your test was submitted automatically.")
    n = _save(db, a, data)
    db.commit()
    return {"saved": n, "server_time": iso(utcnow()), "deadline": iso(a.deadline)}


@router.post("/attempts/{attempt_id}/submit")
def submit(attempt_id: int, data: AnswersIn, request: Request, db: Session = Depends(get_db),
           user: User = Depends(student)):
    a = _own_attempt(db, attempt_id, user)
    if a.submitted_at:
        raise HTTPException(409, "Test already submitted")
    expired = test_service.finalise_if_expired(db, a)
    if not expired:
        _save(db, a, data)
        db.flush()
        test_service.finalise(db, a, auto=False)
    db.commit()
    log_action(db, user.id, "submit_test", "attempt", a.id, {"auto": a.auto_submitted}, request)
    out = {"status": a.status, "auto_submitted": a.auto_submitted}
    if a.test.is_practice:
        out["result"] = my_result(a.id, db, user)
    out["new_badges"] = _award_badges(db, user)
    return out


@router.get("/attempts/{attempt_id}/result")
def my_result(attempt_id: int, db: Session = Depends(get_db), user: User = Depends(student)):
    a = _own_attempt(db, attempt_id, user)
    if not a.submitted_at:
        raise HTTPException(409, "Submit the test first")
    released = a.test.results_released or a.test.is_practice
    rows = []
    order = {qid: i for i, qid in enumerate(a.question_order or [])}
    for ans in sorted(a.answers, key=lambda x: order.get(x.question_id, 999)):
        q = ans.question
        row = {"question": q.text, "type": q.type, "marks": q.marks, "answer_text": ans.answer_text,
               "options": q.options, "selected_option": ans.selected_option,
               "final_marks": ans.final_marks if released else None,
               "status": "evaluated" if ans.final_marks is not None else "pending"}
        if released and q.type == "mcq":
            row["correct_option"] = q.correct_option
        if released and ans.ai_justification and ans.final_marks is not None:
            row["feedback"] = ans.ai_justification.get("feedback")
        if released and ans.faculty_remark:
            row["remark"] = ans.faculty_remark
        rows.append(row)
    return {"title": a.test.title, "status": a.status, "released": released,
            "total_marks": a.total_marks if released and a.status == "evaluated" else None,
            "max_marks": test_service.max_marks(a.test), "answers": rows,
            "auto_submitted": a.auto_submitted, "submitted_at": iso(a.submitted_at)}


@router.get("/results")
def my_results(db: Session = Depends(get_db), user: User = Depends(student)):
    rows = db.query(TestAttempt).filter(TestAttempt.student_id == user.id,
                                        TestAttempt.submitted_at.isnot(None)).all()
    return [{"attempt_id": a.id, "test_id": a.test_id, "title": a.test.title, "subject": a.test.subject.code,
             "is_practice": a.test.is_practice, "status": a.status, "submitted_at": iso(a.submitted_at),
             "released": a.test.results_released or a.test.is_practice,
             "total_marks": a.total_marks if (a.test.results_released or a.test.is_practice)
             and a.status == "evaluated" else None,
             "max_marks": test_service.max_marks(a.test)} for a in rows]


# ---------------------------------------------------------------- self practice (instant feedback)
@router.get("/subjects")
def my_subjects(db: Session = Depends(get_db), user: User = Depends(student)):
    q = db.query(Subject)
    if user.department_id:
        q = q.filter(Subject.department_id == user.department_id)
    return [{"id": s.id, "code": s.code, "name": s.name, "semester": s.semester.name if s.semester else None,
             "units": [{"id": u.id, "unit_no": u.unit_no, "title": u.title} for u in s.units]} for s in q]


@router.post("/practice")
def practice(data: PracticeStartIn, db: Session = Depends(get_db), user: User = Depends(student)):
    """Random approved MCQs for self-practice. Only questions that are NOT in any unreleased
    paper/test are used, so practice never leaks upcoming exam questions."""
    from ..models import PaperQuestion, QuestionPaper
    subject = db.get(Subject, data.subject_id)
    if not subject or (user.department_id and subject.department_id != user.department_id):
        raise HTTPException(404, "Subject not found")
    protected = unreleased_question_ids(db)
    q = db.query(Question).filter(Question.subject_id == data.subject_id, Question.status == "approved",
                                  Question.type == "mcq")
    if data.unit_id:
        q = q.filter(Question.unit_id == data.unit_id)
    if data.difficulty:
        q = q.filter(Question.difficulty == data.difficulty)
    pool = [x for x in q.all() if x.id not in protected]
    random.shuffle(pool)
    return [{"question_id": x.id, "text": x.text, "marks": x.marks, "difficulty": x.difficulty,
             "unit_no": x.unit.unit_no if x.unit else None,
             "options": [{"index": i, "text": o} for i, o in enumerate(x.options or [])]}
            for x in pool[:data.count]]


@router.post("/practice/check")
def practice_check(data: PracticeCheckIn, db: Session = Depends(get_db), user: User = Depends(student)):
    from ..models import PaperQuestion, QuestionPaper
    q = db.get(Question, data.question_id)
    if not q or q.type != "mcq" or q.status != "approved":
        raise HTTPException(404, "Question not found")
    in_unreleased = q.id in unreleased_question_ids(db)
    if in_unreleased:
        raise HTTPException(404, "Question not found")
    return {"correct": data.selected_option == q.correct_option, "correct_option": q.correct_option,
            "explanation": q.answer_key.model_answer if q.answer_key else None}


# ---------------------------------------------------------------- AI practice paper (any subject, any marks)
class AIPracticeIn(BaseModel):
    subject_id: int
    total_marks: int = Field(default=25, ge=5, le=100)
    unit_nos: Optional[list[int]] = None
    difficulty: Optional[str] = None          # Easy / Medium / Hard / None = mixed
    style: str = "exam"                       # exam (MCQ + short + long) or mcq_only


class AIPracticeAnswers(BaseModel):
    answers: dict[str, dict] = {}


def _own_practice(db: Session, pid: int, user: User) -> PracticePaper:
    p = db.get(PracticePaper, pid)
    if not p or p.student_id != user.id:
        raise HTTPException(404, "Practice paper not found")
    return p


@router.post("/ai-practice", status_code=201)
def ai_practice_create(data: AIPracticeIn, request: Request, db: Session = Depends(get_db),
                       user: User = Depends(student)):
    subject = db.get(Subject, data.subject_id)
    if not subject or (user.department_id and subject.department_id != user.department_id):
        raise HTTPException(404, "Subject not found")
    if not subject.units:
        raise HTTPException(422, "This subject has no syllabus units yet. Ask your faculty to add them.")
    p = practice_service.build(db, user.id, subject, data.total_marks, data.unit_nos, data.difficulty or "Mixed",
                               data.style)
    log_action(db, user.id, "ai_practice_create", "practice", p.id,
               {"subject": subject.code, "marks": p.total_marks, "source": p.source}, request)
    return practice_service.public_view(p)


@router.get("/ai-practice")
def ai_practice_list(db: Session = Depends(get_db), user: User = Depends(student)):
    rows = (db.query(PracticePaper).filter(PracticePaper.student_id == user.id)
            .order_by(PracticePaper.created_at.desc()).limit(50).all())
    return [{"id": p.id, "subject": f"{p.subject.code} - {p.subject.name}", "total_marks": p.total_marks,
             "difficulty": p.difficulty, "status": p.status, "score": p.score, "source": p.source,
             "created_at": iso(p.created_at), "submitted_at": iso(p.submitted_at)} for p in rows]


@router.get("/ai-practice/{pid}")
def ai_practice_get(pid: int, db: Session = Depends(get_db), user: User = Depends(student)):
    p = _own_practice(db, pid, user)
    out = practice_service.public_view(p)
    if p.status == "submitted":
        out["by_unit"] = practice_service.topic_feedback(p)
    return out


@router.put("/ai-practice/{pid}/answers")
def ai_practice_save(pid: int, data: AIPracticeAnswers, db: Session = Depends(get_db),
                     user: User = Depends(student)):
    p = _own_practice(db, pid, user)
    if p.status == "submitted":
        raise HTTPException(409, "Already submitted")
    p.answers = data.answers
    db.commit()
    return {"saved": True}


@router.post("/ai-practice/{pid}/submit")
def ai_practice_submit(pid: int, data: AIPracticeAnswers, request: Request, db: Session = Depends(get_db),
                       user: User = Depends(student)):
    p = _own_practice(db, pid, user)
    if p.status == "submitted":
        raise HTTPException(409, "Already submitted")
    practice_service.evaluate(db, p, data.answers)
    log_action(db, user.id, "ai_practice_submit", "practice", p.id, {"score": p.score}, request)
    out = practice_service.public_view(p)
    out["by_unit"] = practice_service.topic_feedback(p)
    out["new_badges"] = _award_badges(db, user)
    return out


@router.delete("/ai-practice/{pid}")
def ai_practice_delete(pid: int, db: Session = Depends(get_db), user: User = Depends(student)):
    p = _own_practice(db, pid, user)
    db.delete(p)
    db.commit()
    return {"deleted": True}


# ---------------------------------------------------------------- released (published) question papers
def _released_papers(db: Session, user: User):
    from ..models import QuestionPaper
    q = db.query(QuestionPaper).filter(QuestionPaper.released.is_(True), QuestionPaper.status == "approved")
    if user.department_id:
        q = q.filter(QuestionPaper.subject_id.in_(department_subject_ids(db, user.department_id)))
    return q


@router.get("/papers")
def released_papers(db: Session = Depends(get_db), user: User = Depends(student)):
    from ..models import QuestionPaper
    rows = _released_papers(db, user).order_by(QuestionPaper.approved_at.desc()).all()
    return [{"id": p.id, "exam_name": p.exam_name, "set_label": p.set_label, "exam_date": p.exam_date,
             "subject": {"id": p.subject_id, "code": p.subject.code, "name": p.subject.name,
                         "semester": p.subject.semester.name if p.subject.semester else None},
             "total_marks": p.template.total_marks, "questions": len(p.items),
             "approved_at": iso(p.approved_at)} for p in rows]


@router.get("/papers/{paper_id}/pdf")
def released_paper_pdf(paper_id: int, db: Session = Depends(get_db), user: User = Depends(student)):
    from fastapi.responses import Response

    from ..models import QuestionPaper
    from ..services import export_service, paper_service
    p = _released_papers(db, user).filter(QuestionPaper.id == paper_id).first()
    if not p:
        raise HTTPException(404, "Paper not found")
    pdf = export_service.build_paper_pdf(paper_service.export_data(db, p))
    name = f"{p.subject.code}_{p.exam_name}_Set{p.set_label}.pdf".replace(" ", "_")
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}"'})


@router.post("/papers/{paper_id}/practice", status_code=201)
def practice_released_paper(paper_id: int, request: Request, db: Session = Depends(get_db),
                            user: User = Depends(student)):
    """Write a released paper as practice: answers are marked by AI and model answers are shown after submit."""
    from ..models import QuestionPaper
    p = _released_papers(db, user).filter(QuestionPaper.id == paper_id).first()
    if not p:
        raise HTTPException(404, "Paper not found")
    names = {s["name"]: "ABCDEFGH"[i] for i, s in enumerate(p.template.sections)}
    limits = {s["name"]: int(s.get("attempt") or s["count"]) for s in p.template.sections
              if int(s.get("attempt") or s["count"]) < int(s["count"])}
    questions = []
    for it in p.items:
        q, key = it.question, it.question.answer_key
        if key:
            pts = key.marking_points or [{"point": "Correct and complete answer", "marks": it.marks}]
            model = key.model_answer
        elif q.type == "mcq" and q.options and q.correct_option is not None:
            pts, model = [{"point": "Correct option", "marks": it.marks}], q.options[q.correct_option]
        else:
            pts, model = [{"point": "Correct and complete answer", "marks": it.marks}], ""
        questions.append({"no": it.question_no, "section": names.get(it.section, "A"), "type": q.type,
                          "marks": it.marks, "unit_no": q.unit.unit_no if q.unit else None, "topic": None,
                          "text": q.text, "options": q.options if q.type == "mcq" else None,
                          "correct_option": q.correct_option if q.type == "mcq" else None, "hint": "",
                          "model_answer": model, "marking_points": pts,
                          "attempt_limit": limits.get(it.section)})
    pp = PracticePaper(student_id=user.id, subject_id=p.subject_id, total_marks=p.template.total_marks,
                       difficulty="Exam", unit_nos=sorted({x["unit_no"] for x in questions if x["unit_no"]}),
                       source="Previous paper", questions=questions,
                       time_minutes=p.template.duration_minutes or 90)
    db.add(pp)
    db.commit()
    log_action(db, user.id, "practice_previous_paper", "paper", p.id, None, request)
    return practice_service.public_view(pp)
