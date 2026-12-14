"""Module 10 (dashboards), Module 12 (CO-PO attainment) and Module 14 (student performance analytics)."""
import re
from collections import Counter
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from ..odm import Session

from ..auth.deps import ensure_subject_access, get_current_user, require_role
from ..database import get_db
from ..models import (AuditLog, CoPoMatrix, ExportedFile, ProgrammeOutcome, Question, QuestionPaper, Subject,
                      Test, TestAttempt, User)
from ..services import attainment_service, export_service, settings_service, test_service
from ..services.audit import log_action
from ..utils.time import iso, utcnow

router = APIRouter(prefix="/api", tags=["Analytics & dashboards"])
staff = require_role("admin", "faculty", "reviewer")


# ---------------------------------------------------------------- data collection
def _collect(db: Session, user: User, test_id: int | None, subject_id: int | None):
    """Return (subject, tests, questions, scores, students, pending_count)."""
    if test_id:
        t = db.get(Test, test_id)
        if not t:
            raise HTTPException(404, "Test not found")
        tests = [t]
        subject = t.subject
    elif subject_id:
        subject = db.get(Subject, subject_id)
        tests = db.query(Test).filter(Test.subject_id == subject_id, Test.is_practice.is_(False)).all()
    else:
        raise HTTPException(422, "Give test_id or subject_id")
    ensure_subject_access(user, subject)
    for t in tests:
        test_service.sweep_expired(db, t.id)

    questions: dict[str, dict] = {}
    scores: dict[int, dict[str, float]] = {}
    students: dict[int, dict] = {}
    pending = 0
    for t in tests:
        for qid in test_service.test_question_ids(t):
            q = db.get(Question, qid)
            if q:
                questions[f"{t.id}:{q.id}"] = {
                    "question_id": f"{t.id}:{q.id}", "co_code": q.co.co_code if q.co else None,
                    "unit_no": q.unit.unit_no if q.unit else None, "topic": q.topic.title if q.topic else None,
                    "max_marks": q.marks}
        for a in db.query(TestAttempt).filter(TestAttempt.test_id == t.id, TestAttempt.submitted_at.isnot(None)):
            students[a.student_id] = {"id": a.student_id, "name": a.student.name,
                                      "register_no": a.student.register_no}
            for ans in a.answers:
                if ans.final_marks is None:
                    pending += 1
                    continue  # only faculty-verified (or auto-graded) marks are used
                scores.setdefault(a.student_id, {})[f"{t.id}:{ans.question_id}"] = ans.final_marks
    return subject, tests, list(questions.values()), scores, list(students.values()), pending


def _matrix(db: Session, subject: Subject):
    co_ids = {c.id: c.co_code for c in subject.course_outcomes}
    po_rows = db.query(ProgrammeOutcome).filter(ProgrammeOutcome.programme_id == subject.programme_id).all()
    po_ids = {p.id: p.po_code for p in po_rows}
    pos = sorted(po_ids.values(), key=lambda c: (c.startswith("PSO"), int(re.sub(r"\D", "", c) or 0)))
    matrix = [{"co_code": co_ids[m.co_id], "po_code": po_ids[m.po_id], "strength": m.strength}
              for m in db.query(CoPoMatrix).filter(CoPoMatrix.co_id.in_(list(co_ids) or [0])) if m.po_id in po_ids]
    return matrix, pos


# ---------------------------------------------------------------- M12 attainment
@router.get("/analytics/attainment")
def attainment(test_id: int | None = None, subject_id: int | None = None, db: Session = Depends(get_db),
               user: User = Depends(staff)):
    subject, tests, questions, scores, _, pending = _collect(db, user, test_id, subject_id)
    target = settings_service.get_float(db, "co_target_percent")
    bands = settings_service.level_bands(db)
    co_codes = [c.co_code for c in subject.course_outcomes]
    co_rows = attainment_service.co_attainment(questions, scores, target, bands, co_codes)
    matrix, pos = _matrix(db, subject)
    po_rows = attainment_service.po_attainment(co_rows, matrix, pos)
    return {"subject": {"id": subject.id, "code": subject.code, "name": subject.name},
            "tests": [{"id": t.id, "title": t.title} for t in tests], "students": len(scores),
            "pending_answers": pending, "target_percent": target, "bands": bands,
            "co_rows": co_rows, "po_rows": po_rows, "matrix": matrix,
            "co_descriptions": {c.co_code: c.description for c in subject.course_outcomes}}


@router.post("/analytics/attainment/export")
def attainment_pdf(request: Request, test_id: int | None = None, subject_id: int | None = None,
                   db: Session = Depends(get_db), user: User = Depends(staff)):
    data = attainment(test_id, subject_id, db, user)
    s = data["subject"]
    scope = ", ".join(t["title"] for t in data["tests"]) or "-"
    b3, b2, b1 = data["bands"]
    content = export_service.build_report_pdf(
        "CO-PO Attainment Report",
        [f"{s['code']} - {s['name']}", f"Assessment(s): {scope}", f"Students evaluated: {data['students']}"],
        [{"heading": "Course Outcome attainment", "columns": ["CO", "Description", "Attempted", "Attained",
                                                             "Attainment %", "Avg score %", "Level"],
          "rows": [[r["co_code"], data["co_descriptions"].get(r["co_code"], "")[:80], r["students_attempted"],
                    r["students_attained"], r["attainment_percent"], r["average_score_percent"],
                    r["level"] if r["assessed"] else "Not assessed"] for r in data["co_rows"]]},
         {"heading": "Programme Outcome attainment", "columns": ["PO", "Attainment (0-3)", "Contributing COs"],
          "rows": [[r["po_code"], r["attainment"] if r["attainment"] is not None else "-",
                    ", ".join(r["contributing_cos"]) or "-"] for r in data["po_rows"]]}],
        settings_service.get_all(db),
        chart_png=export_service.bar_chart_png([r["co_code"] for r in data["co_rows"]],
                                               [r["attainment_percent"] for r in data["co_rows"]],
                                               "CO attainment (% of students reaching target)", "% students",
                                               threshold=b2),
        notes=[f"Method: a student attains a CO when scoring at least {data['target_percent']:g}% of the marks "
               f"mapped to that CO. Level 3: >= {b3:g}% of students, Level 2: >= {b2:g}%, Level 1: >= {b1:g}%.",
               "PO attainment = sum(CO level x CO-PO strength) / sum(CO-PO strength).",
               f"Only faculty-verified marks are included. Answers pending verification: {data['pending_answers']}."])
    from ..config import settings
    name = f"Attainment_{s['code']}_{utcnow():%Y%m%d%H%M%S}.pdf"
    path = settings.EXPORT_DIR / name
    from ..services import blobstore
    blobstore.save(db, path, content)
    f = ExportedFile(paper_id=None, kind="attainment", fmt="pdf", file_name=name, file_path=str(path),
                     created_by=user.id)
    db.add(f)
    db.commit()
    log_action(db, user.id, "export", "document", f.id, {"kind": "attainment"}, request)
    return {"document_id": f.id, "file_name": name}


# ---------------------------------------------------------------- M14 performance
@router.get("/analytics/performance")
def performance(test_id: int | None = None, subject_id: int | None = None, db: Session = Depends(get_db),
                user: User = Depends(staff)):
    subject, tests, questions, scores, students, pending = _collect(db, user, test_id, subject_id)
    result = attainment_service.performance(
        students, questions, scores, settings_service.get_float(db, "weak_topic_threshold"),
        settings_service.get_float(db, "support_threshold"))
    result.update({"subject": {"id": subject.id, "code": subject.code, "name": subject.name},
                   "tests": [{"id": t.id, "title": t.title} for t in tests], "pending_answers": pending,
                   "weak_threshold": settings_service.get_float(db, "weak_topic_threshold"),
                   "support_threshold": settings_service.get_float(db, "support_threshold")})
    return result


@router.get("/analytics/my-performance")
def my_performance(db: Session = Depends(get_db), user: User = Depends(require_role("student"))):
    """A student sees only their own data (results released by faculty)."""
    released = db.query(Test).filter(Test.results_released.is_(True)).ids()
    attempts = (db.query(TestAttempt)
                .filter(TestAttempt.student_id == user.id, TestAttempt.submitted_at.isnot(None),
                        TestAttempt.test_id.in_(released)).all())
    questions, scores = [], {user.id: {}}
    for a in attempts:
        for ans in a.answers:
            if ans.final_marks is None:
                continue
            q = ans.question
            key = f"{a.test_id}:{q.id}"
            questions.append({"question_id": key, "co_code": q.co.co_code if q.co else None,
                              "unit_no": q.unit.unit_no if q.unit else None,
                              "topic": q.topic.title if q.topic else None, "max_marks": q.marks})
            scores[user.id][key] = ans.final_marks
    res = attainment_service.performance([{"id": user.id, "name": user.name, "register_no": user.register_no}],
                                         questions, scores, settings_service.get_float(db, "weak_topic_threshold"),
                                         101)
    me = res["students"][0] if res["students"] else None
    return {"overall_percent": me["percent"] if me else None, "unit_wise": res["unit_wise"],
            "co_wise": res["co_wise"], "weak_topics": res["weak_topics"][:10],
            "target_percent": settings_service.get_float(db, "co_target_percent"),
            "tests": [{"title": a.test.title, "total": a.total_marks,
                       "max": sum(x.question.marks for x in a.answers), "status": a.status} for a in attempts]}


# ---------------------------------------------------------------- M10 dashboards
@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    test_service.sweep_expired(db)
    subj_q = db.query(Subject)
    if user.role != "admin" and user.department_id:
        subj_q = subj_q.filter(Subject.department_id == user.department_id)
    subject_ids = [s.id for s in subj_q] or [0]

    def paper_status_counts(only_mine=False):
        q = db.query(QuestionPaper).filter(QuestionPaper.subject_id.in_(subject_ids))
        if only_mine:
            q = q.filter(QuestionPaper.created_by == user.id)
        counts = q.count_by("status")
        return [{"status": s, "count": counts.get(s, 0)} for s in ("draft", "under_review", "approved", "rejected")]

    def grouped(col):
        return [{"label": k or "Unknown", "count": v} for k, v in
                db.query(Question).filter(Question.subject_id.in_(subject_ids)).count_by(col.name).items()]

    if user.role == "student":
        tests = []
        for t in db.query(Test).filter(Test.subject_id.in_(subject_ids), Test.published.is_(True)).all():
            state = test_service.window_state(t)
            a = db.query(TestAttempt).filter(TestAttempt.test_id == t.id, TestAttempt.student_id == user.id).first()
            if state in ("open", "upcoming") and not (a and a.submitted_at):
                tests.append({"id": t.id, "title": t.title, "state": state, "start_time": iso(t.start_time),
                              "is_practice": t.is_practice})
        done = db.query(TestAttempt).filter(TestAttempt.student_id == user.id,
                                            TestAttempt.submitted_at.isnot(None)).count()
        return {"role": "student", "upcoming_tests": tests[:10], "completed_tests": done,
                "performance": my_performance(db, user)}

    data = {"role": user.role, "papers_by_status": paper_status_counts(),
            "question_bank": {"total": db.query(Question).filter(Question.subject_id.in_(subject_ids)).count(),
                              "by_difficulty": grouped(Question.difficulty), "by_bloom": grouped(Question.bloom_level),
                              "by_type": grouped(Question.type), "by_source": grouped(Question.source),
                              "drafts": db.query(Question).filter(Question.subject_id.in_(subject_ids),
                                                                  Question.status == "draft").count()}}
    from ..models import Unit
    codes = {s.id: s.code for s in subj_q}
    pipeline = [{"$match": {"subject_id": {"$in": subject_ids}}},
                {"$group": {"_id": {"s": "$subject_id", "u": "$unit_id"}, "n": {"$sum": 1}}},
                {"$sort": {"_id.s": 1, "_id.u": 1}}]
    unit_counts = [(codes.get(r["_id"]["s"], "?"), r["_id"].get("u"), r["n"])
                   for r in Question.collection().aggregate(pipeline)]
    units = {u.id: u.unit_no for u in db.query(Unit).filter(Unit.subject_id.in_(subject_ids))}
    data["question_bank"]["by_unit"] = [{"label": f"{code} U{units.get(uid, '?')}", "count": n}
                                        for code, uid, n in unit_counts]
    pending_reviews = (db.query(QuestionPaper).filter(QuestionPaper.subject_id.in_(subject_ids),
                                                      QuestionPaper.status == "under_review")
                       .order_by(QuestionPaper.created_at).all())
    data["pending_reviews"] = [{"id": p.id, "exam_name": p.exam_name, "set_label": p.set_label,
                                "subject_code": p.subject.code, "created_by": p.creator.name if p.creator else None,
                                "created_at": iso(p.created_at)} for p in pending_reviews[:10]]
    subject_tests = db.query(Test).filter(Test.subject_id.in_(subject_ids)).ids()
    pending_eval = db.query(TestAttempt).filter(TestAttempt.test_id.in_(subject_tests),
                                                TestAttempt.status == "submitted").count()
    data["pending_evaluations"] = pending_eval
    data["upcoming_tests"] = [{"id": t.id, "title": t.title, "start_time": iso(t.start_time)}
                              for t in db.query(Test).filter(Test.subject_id.in_(subject_ids),
                                                             Test.start_time > utcnow())
                              .order_by(Test.start_time).limit(5)]
    # syllabus coverage across approved papers: units used at least once
    covered, total_units = set(), 0
    for s in subj_q:
        total_units += len(s.units)
    from ..models import PaperQuestion
    approved_ids = db.query(QuestionPaper).filter(QuestionPaper.status == "approved",
                                                  QuestionPaper.subject_id.in_(subject_ids)).ids()
    used_qids = db.query(PaperQuestion).filter(PaperQuestion.paper_id.in_(approved_ids)).distinct("question_id")
    for uid in db.query(Question).filter(Question.id.in_(used_qids)).distinct("unit_id"):
        if uid:
            covered.add(uid)
    data["syllabus_coverage"] = {"covered_units": len(covered), "total_units": total_units}

    if user.role == "faculty":
        data["my_papers_by_status"] = paper_status_counts(only_mine=True)
    if user.role == "admin":
        data["users_by_role"] = [{"label": r, "count": n} for r, n in
                                 sorted(db.query(User).count_by("role").items(), key=lambda x: str(x[0]))]
        data["subjects"] = len(subject_ids)
        since = utcnow() - timedelta(days=13)
        per_day = Counter(a.timestamp.date().isoformat() for a in
                          db.query(AuditLog).filter(AuditLog.timestamp >= since).all())
        data["activity"] = [{"date": (since + timedelta(days=i)).date().isoformat(),
                             "count": per_day.get((since + timedelta(days=i)).date().isoformat(), 0)}
                            for i in range(14)]
        data["recent_activity"] = [{"user": a.user.name if a.user else "-", "action": a.action,
                                    "entity": a.entity, "timestamp": iso(a.timestamp)}
                                   for a in db.query(AuditLog).order_by(AuditLog.id.desc()).limit(8)]
    return data
