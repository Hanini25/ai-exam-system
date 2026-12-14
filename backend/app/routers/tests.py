"""Module 13 (online tests - faculty side) and Module 11 (AI-assisted answer evaluation with
faculty verification). AI marks are suggestions only; only faculty confirmation sets final marks."""
from fastapi import APIRouter, Depends, HTTPException, Request
from ..odm import Session

from ..auth.deps import ensure_subject_access, require_role
from ..database import get_db
from ..models import Question, QuestionPaper, StudentAnswer, Subject, Test, TestAttempt, User
from ..schemas.requests import TestIn, TestUpdate, VerifyMarksIn
from ..services import gemini_service as ai
from ..services import test_service
from ..services.audit import log_action
from ..utils.queries import department_subject_ids
from ..utils.time import iso, to_naive_utc, utcnow

router = APIRouter(prefix="/api/tests", tags=["Online tests & evaluation"])
faculty = require_role("admin", "faculty")
staff = require_role("admin", "faculty", "reviewer")


def test_dict(db: Session, t: Test) -> dict:
    attempts = db.query(TestAttempt).filter(TestAttempt.test_id == t.id).all()
    qids = test_service.test_question_ids(t)
    max_marks = test_service.max_marks(t)
    return {"id": t.id, "title": t.title, "subject_id": t.subject_id, "subject_code": t.subject.code,
            "subject_name": t.subject.name, "paper_id": t.paper_id,
            "paper_label": f"{t.paper.exam_name} - Set {t.paper.set_label}" if t.paper else None,
            "question_count": len(qids), "max_marks": max_marks, "start_time": iso(t.start_time),
            "end_time": iso(t.end_time), "duration_minutes": t.duration_minutes, "is_practice": t.is_practice,
            "randomise": t.randomise, "published": t.published, "results_released": t.results_released,
            "state": test_service.window_state(t), "attempts": len(attempts),
            "submitted": sum(1 for a in attempts if a.submitted_at),
            "pending_evaluation": sum(1 for a in attempts if a.status == "submitted"),
            "created_at": iso(t.created_at)}


def _test(db: Session, test_id: int, user: User) -> Test:
    t = db.get(Test, test_id)
    if not t:
        raise HTTPException(404, "Test not found")
    ensure_subject_access(user, t.subject)
    return t


@router.get("")
def list_tests(subject_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(staff)):
    test_service.sweep_expired(db)
    q = db.query(Test)
    if user.role != "admin" and user.department_id:
        q = q.filter(Test.subject_id.in_(department_subject_ids(db, user.department_id)))
    if subject_id:
        q = q.filter(Test.subject_id == subject_id)
    return [test_dict(db, t) for t in q.order_by(Test.created_at.desc())]


@router.post("", status_code=201)
def create_test(data: TestIn, request: Request, db: Session = Depends(get_db), user: User = Depends(faculty)):
    ensure_subject_access(user, db.get(Subject, data.subject_id))
    if data.paper_id:
        p = db.get(QuestionPaper, data.paper_id)
        if not p or p.subject_id != data.subject_id or p.status != "approved":
            raise HTTPException(422, "Choose an approved question paper of this subject")
        qids = None
    else:
        if not data.question_ids:
            raise HTTPException(422, "Choose an approved paper or at least one question")
        qs = db.query(Question).filter(Question.id.in_(data.question_ids)).all()
        if len(qs) != len(set(data.question_ids)) or any(q.subject_id != data.subject_id or q.status != "approved"
                                                         for q in qs):
            raise HTTPException(422, "All questions must be approved questions of this subject")
        qids = list(dict.fromkeys(data.question_ids))
    start, end = to_naive_utc(data.start_time), to_naive_utc(data.end_time)
    if not data.is_practice:
        if not start or not end:
            raise HTTPException(422, "Scheduled tests need a start and end time")
        if end <= start:
            raise HTTPException(422, "End time must be after start time")
    t = Test(title=data.title, subject_id=data.subject_id, paper_id=data.paper_id, question_ids=qids,
             start_time=start, end_time=end, duration_minutes=data.duration_minutes, is_practice=data.is_practice,
             randomise=data.randomise, published=data.published, created_by=user.id,
             results_released=data.is_practice)
    db.add(t)
    db.commit()
    if t.published:
        from ..services.notify import notify, students_of_subject
        when = f" on {t.start_time:%d %b %Y, %H:%M} UTC" if t.start_time else ""
        notify(db, students_of_subject(db, t.subject), "test", f"New test: {t.title}",
               f"{t.subject.code} - {t.subject.name}{when}. Duration {t.duration_minutes} min.", "/my/tests")
        db.commit()
    log_action(db, user.id, "create_test", "test", t.id, {"title": t.title}, request)
    return test_dict(db, t)


@router.put("/{test_id}")
def update_test(test_id: int, data: TestUpdate, db: Session = Depends(get_db), user: User = Depends(faculty)):
    t = _test(db, test_id, user)
    changes = data.model_dump(exclude_unset=True)
    for k in ("start_time", "end_time"):
        if k in changes:
            changes[k] = to_naive_utc(changes[k])
    newly_released = changes.get("results_released") is True and not t.results_released
    for k, v in changes.items():
        setattr(t, k, v)
    if newly_released:
        from ..services.notify import notify
        takers = [a.student_id for a in db.query(TestAttempt).filter(TestAttempt.test_id == t.id)]
        notify(db, takers, "results", f"Results released: {t.title}",
               "Your marks and feedback are ready.", "/my/results")
    db.commit()
    return test_dict(db, t)


@router.delete("/{test_id}")
def delete_test(test_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(faculty)):
    t = _test(db, test_id, user)
    if db.query(TestAttempt).filter(TestAttempt.test_id == t.id).count():
        raise HTTPException(409, "Students have already attempted this test. Unpublish it instead.")
    db.delete(t)
    db.commit()
    log_action(db, user.id, "delete_test", "test", test_id, None, request)
    return {"ok": True}


# ---------------------------------------------------------------- evaluation (M11)
@router.get("/{test_id}/attempts")
def list_attempts(test_id: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    t = _test(db, test_id, user)
    test_service.sweep_expired(db, t.id)
    rows = db.query(TestAttempt).filter(TestAttempt.test_id == t.id).all()
    out = []
    for a in rows:
        pending = sum(1 for x in a.answers if x.final_marks is None)
        out.append({"id": a.id, "student": a.student.name, "register_no": a.student.register_no,
                    "status": a.status, "started_at": iso(a.started_at), "submitted_at": iso(a.submitted_at),
                    "auto_submitted": a.auto_submitted, "total_marks": a.total_marks, "pending": pending,
                    "ai_suggested": sum(1 for x in a.answers if x.ai_suggested_marks is not None)})
    out.sort(key=lambda r: r["register_no"] or "")
    return {"test": test_dict(db, t), "attempts": out}


def _attempt(db: Session, attempt_id: int, user: User) -> TestAttempt:
    a = db.get(TestAttempt, attempt_id)
    if not a:
        raise HTTPException(404, "Attempt not found")
    ensure_subject_access(user, a.test.subject)
    return a


def answer_dict(ans: StudentAnswer) -> dict:
    q = ans.question
    key = q.answer_key
    return {"id": ans.id, "question_id": q.id, "question": q.text, "type": q.type, "marks": q.marks,
            "options": q.options, "correct_option": q.correct_option, "selected_option": ans.selected_option,
            "answer_text": ans.answer_text, "co_code": q.co.co_code if q.co else None,
            "model_answer": key.model_answer if key else None,
            "marking_points": key.marking_points if key else None,
            "ai_suggested_marks": ans.ai_suggested_marks, "ai_justification": ans.ai_justification,
            "final_marks": ans.final_marks, "verified": ans.final_marks is not None,
            "verified_at": iso(ans.verified_at), "faculty_remark": ans.faculty_remark}


@router.get("/attempts/{attempt_id}")
def get_attempt(attempt_id: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    a = _attempt(db, attempt_id, user)
    order = {qid: i for i, qid in enumerate(a.question_order or [])}
    answers = sorted(a.answers, key=lambda x: order.get(x.question_id, 999))
    return {"id": a.id, "student": a.student.name, "register_no": a.student.register_no, "status": a.status,
            "test_title": a.test.title, "test_id": a.test_id, "submitted_at": iso(a.submitted_at),
            "auto_submitted": a.auto_submitted, "total_marks": a.total_marks,
            "answers": [answer_dict(x) for x in answers]}


def _ai_suggest(db: Session, ans: StudentAnswer) -> None:
    q = ans.question
    if q.type == "mcq":
        return
    if not q.answer_key:
        raise HTTPException(422, f"Question #{q.id} has no answer key. Create one before AI evaluation.")
    out = ai.evaluate_answer(question=q.text, model_answer=q.answer_key.model_answer,
                             marking_points=q.answer_key.marking_points, student_answer=ans.answer_text or "",
                             max_marks=q.marks)
    ans.ai_suggested_marks = out.total
    ans.ai_justification = out.model_dump()


@router.post("/answers/{answer_id}/ai-suggest")
def ai_suggest(answer_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(faculty)):
    ans = db.get(StudentAnswer, answer_id)
    if not ans:
        raise HTTPException(404, "Answer not found")
    a = _attempt(db, ans.attempt_id, user)
    if a.submitted_at is None:
        raise HTTPException(409, "The student has not submitted yet")
    _ai_suggest(db, ans)
    db.commit()
    log_action(db, user.id, "ai_evaluate", "answer", ans.id, {"suggested": ans.ai_suggested_marks}, request)
    return answer_dict(ans)


@router.post("/attempts/{attempt_id}/ai-suggest-all")
def ai_suggest_all(attempt_id: int, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(faculty)):
    a = _attempt(db, attempt_id, user)
    if a.submitted_at is None:
        raise HTTPException(409, "The student has not submitted yet")
    done, errors = 0, []
    for ans in a.answers:
        if ans.question.type in ("mcq",) or ans.final_marks is not None or ans.ai_suggested_marks is not None:
            continue
        try:
            _ai_suggest(db, ans)
            done += 1
        except HTTPException as exc:
            errors.append(exc.detail)
        except ai.AIServiceError as exc:  # AI busy: keep what is done, faculty can mark the rest by hand
            errors.append(str(exc))
            break
    db.commit()
    log_action(db, user.id, "ai_evaluate_attempt", "attempt", a.id, {"count": done}, request)
    result = get_attempt(attempt_id, db, user)
    result["ai_done"], result["errors"] = done, errors
    return result


@router.put("/answers/{answer_id}")
def verify_marks(answer_id: int, data: VerifyMarksIn, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(faculty)):
    ans = db.get(StudentAnswer, answer_id)
    if not ans:
        raise HTTPException(404, "Answer not found")
    a = _attempt(db, ans.attempt_id, user)
    if a.submitted_at is None:
        raise HTTPException(409, "The student has not submitted yet")
    if data.final_marks > ans.question.marks:
        raise HTTPException(422, f"Marks cannot exceed {ans.question.marks}")
    ans.final_marks = round(data.final_marks * 2) / 2
    ans.faculty_remark = data.faculty_remark
    ans.verified_by, ans.verified_at = user.id, utcnow()
    test_service.update_status(a)
    db.commit()
    log_action(db, user.id, "verify_marks", "answer", ans.id,
               {"final": ans.final_marks, "ai": ans.ai_suggested_marks}, request)
    return {"answer": answer_dict(ans), "attempt_status": a.status, "total_marks": a.total_marks}


@router.post("/attempts/{attempt_id}/accept-ai")
def accept_all_ai(attempt_id: int, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(faculty)):
    """Faculty explicitly confirms all AI suggestions of one script (still a faculty decision, logged)."""
    a = _attempt(db, attempt_id, user)
    n = 0
    for ans in a.answers:
        if ans.final_marks is None and ans.ai_suggested_marks is not None:
            ans.final_marks = ans.ai_suggested_marks
            ans.verified_by, ans.verified_at = user.id, utcnow()
            ans.faculty_remark = "AI suggestion accepted by faculty"
            n += 1
    test_service.update_status(a)
    db.commit()
    log_action(db, user.id, "accept_ai_marks", "attempt", a.id, {"count": n}, request)
    return get_attempt(attempt_id, db, user)
