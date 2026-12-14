"""New feature: semester exam timetable (clash-free) + hall seating plans, PDF export, and
"my exams & my seat" for students."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..auth.deps import STAFF, get_current_user, require_role
from ..database import get_db
from ..models import ExamTimetable, Semester, Subject, User
from ..odm import Session
from ..services import export_service, settings_service
from ..services import timetable_service as tts
from ..services.audit import log_action
from ..services.notify import notify, staff_ids
from ..utils.time import iso

router = APIRouter(prefix="/api", tags=["Exam timetable & seating"])
planners = require_role("admin", "reviewer")
staff = require_role(*STAFF)


class HallIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    rows: int = Field(ge=1, le=30)
    cols: int = Field(ge=1, le=20)


class GenerateTTIn(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    exam_name: str = Field(default="End Semester Examination", max_length=160)
    department_id: int | None = None
    semester_ids: list[int] = Field(min_length=1)
    start_date: date
    end_date: date | None = None
    sessions: list[str] = ["FN"]
    gap_days: int = Field(default=0, ge=0, le=5)
    holidays: list[str] = []
    skip_sundays: bool = True
    halls: list[HallIn] = Field(default_factory=lambda: [HallIn(name="Hall 1", rows=6, cols=5)])


class EditTTIn(BaseModel):
    title: str | None = None
    slots: list[dict] | None = None
    halls: list[HallIn] | None = None


def _students(db: Session, department_id: int | None, semester_id: int | None) -> list[dict]:
    q = db.query(User).filter(User.role == "student", User.is_active.is_(True))
    if department_id:
        q = q.filter(User.department_id == department_id)
    rows = q.order_by(User.register_no).all()
    picked = [u for u in rows if u.semester_id == semester_id]
    if not picked and not any(u.semester_id for u in rows):
        picked = rows  # students have no semester set yet: everyone of the department writes
    return [{"id": u.id, "name": u.name, "register_no": u.register_no or f"ID{u.id}"} for u in picked]


def _seating(db: Session, tt: ExamTimetable) -> tuple[dict, list[str]]:
    sessions: dict[str, list[dict]] = {}
    for s in tt.slots:
        sessions.setdefault(f"{s['date']}|{s['session']}", []).append(s)
    seating, warnings = {}, []
    for key in sorted(sessions, key=tts.session_order):
        groups = [{"subject_code": s["subject_code"], "semester": s["semester"],
                   "students": _students(db, tt.department_id, s.get("semester_id"))} for s in sessions[key]]
        plans, warn = tts.seat_session(groups, tt.halls)
        seating[key] = {"plans": plans, "candidates": sum(len(g["students"]) for g in groups),
                        "papers": [g["subject_code"] for g in groups]}
        warnings += [f"{key.replace('|', ' ')}: {w}" for w in warn]
    return seating, warnings


def tt_dict(tt: ExamTimetable, full: bool = True) -> dict:
    d = {"id": tt.id, "title": tt.title, "exam_name": tt.exam_name, "department_id": tt.department_id,
         "start_date": tt.start_date, "status": tt.status, "created_at": iso(tt.created_at),
         "exam_count": len(tt.slots or []),
         "first_date": min((s["date"] for s in tt.slots or []), default=None),
         "last_date": max((s["date"] for s in tt.slots or []), default=None)}
    if full:
        d.update(slots=tt.slots, halls=tt.halls, seating=tt.seating, problems=tts.check_clashes(tt.slots or []))
    return d


def _get(db: Session, tid: int, user: User) -> ExamTimetable:
    tt = db.get(ExamTimetable, tid)
    if not tt or (user.role != "admin" and user.department_id and tt.department_id
                  and tt.department_id != user.department_id):
        raise HTTPException(404, "Timetable not found")
    return tt


@router.get("/timetables")
def list_timetables(db: Session = Depends(get_db), user: User = Depends(staff)):
    q = db.query(ExamTimetable)
    if user.role != "admin" and user.department_id:
        q = q.filter(ExamTimetable.department_id == user.department_id)
    return [tt_dict(t, full=False) for t in q.order_by(ExamTimetable.created_at.desc())]


@router.post("/timetables/generate", status_code=201)
def generate(data: GenerateTTIn, request: Request, db: Session = Depends(get_db), user: User = Depends(planners)):
    dept = data.department_id or user.department_id
    if data.end_date and data.end_date < data.start_date:
        raise HTTPException(422, "The end date is before the start date")
    sems = {s.id: s for s in db.query(Semester).filter(Semester.id.in_(data.semester_ids))}
    by_sem: dict[int, list[dict]] = {}
    for sid in data.semester_ids:
        sem = sems.get(sid)
        if not sem:
            continue
        q = db.query(Subject).filter(Subject.semester_id == sid)
        if dept:
            q = q.filter(Subject.department_id == dept)
        by_sem[sem.number] = [{"subject_id": s.id, "subject_code": s.code, "subject_name": s.name,
                               "semester_id": sid, "semester_name": sem.name} for s in q.order_by(Subject.code)]
    if not any(by_sem.values()):
        raise HTTPException(422, "No subjects found for the chosen semester(s).")
    slots, warnings = tts.build_slots(by_sem, data.start_date, data.end_date, data.sessions, data.gap_days,
                                      data.holidays, data.skip_sundays)
    tt = ExamTimetable(title=data.title, exam_name=data.exam_name, department_id=dept,
                       start_date=data.start_date.isoformat(), slots=slots,
                       halls=[h.model_dump() for h in data.halls], created_by=user.id)
    tt.seating, seat_warn = _seating(db, tt)
    db.add(tt)
    db.commit()
    log_action(db, user.id, "generate_timetable", "timetable", tt.id, {"exams": len(slots)}, request)
    out = tt_dict(tt)
    out["warnings"] = warnings + seat_warn
    return out


@router.get("/timetables/{tid}")
def get_timetable(tid: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    return tt_dict(_get(db, tid, user))


@router.put("/timetables/{tid}")
def edit_timetable(tid: int, data: EditTTIn, db: Session = Depends(get_db), user: User = Depends(planners)):
    tt = _get(db, tid, user)
    if data.title:
        tt.title = data.title
    if data.halls is not None:
        tt.halls = [h.model_dump() for h in data.halls]
    if data.slots is not None:
        clean = []
        for s in data.slots:
            sess = s.get("session") if s.get("session") in tts.SESSIONS else "FN"
            try:
                date.fromisoformat(str(s.get("date")))
            except ValueError:
                raise HTTPException(422, f"Invalid date for {s.get('subject_code')}")
            st, en = tts.SESSIONS[sess]
            clean.append({**s, "session": sess, "start": s.get("start") or st, "end": s.get("end") or en})
        tt.slots = sorted(clean, key=lambda s: (s["date"], s["session"], s["semester"]))
    tt.seating, warnings = _seating(db, tt)
    db.commit()
    out = tt_dict(tt)
    out["warnings"] = warnings
    return out


@router.post("/timetables/{tid}/publish")
def publish(tid: int, request: Request, db: Session = Depends(get_db), user: User = Depends(planners)):
    tt = _get(db, tid, user)
    if problems := tts.check_clashes(tt.slots or []):
        raise HTTPException(422, "Fix the clashes first: " + "; ".join(problems))
    tt.status = "draft" if tt.status == "published" else "published"
    if tt.status == "published":
        students = db.query(User).filter(User.role == "student", User.is_active.is_(True),
                                         *( [User.department_id == tt.department_id] if tt.department_id else [])).ids()
        notify(db, students, "timetable", f"Exam timetable: {tt.title}",
               f"{len(tt.slots)} exams from {tt_dict(tt, False)['first_date']}. See your seat number.", "/my/exams")
        notify(db, staff_ids(db, ("faculty", "reviewer"), tt.department_id), "timetable",
               f"Exam timetable published: {tt.title}", "Invigilation halls and seating are ready.",
               "/timetable", exclude=user.id)
    db.commit()
    log_action(db, user.id, "publish_timetable" if tt.status == "published" else "unpublish_timetable",
               "timetable", tt.id, None, request)
    return tt_dict(tt)


@router.delete("/timetables/{tid}")
def delete_timetable(tid: int, db: Session = Depends(get_db), user: User = Depends(planners)):
    db.delete(_get(db, tid, user))
    db.commit()
    return {"ok": True}


def _pdf(db: Session, tt: ExamTimetable, only_timetable: bool = False) -> bytes:
    college = settings_service.get_all(db)
    from reportlab.lib.units import cm
    tables = [{"heading": "Examination timetable",
               "columns": ["Date", "Session", "Semester", "Subject code", "Subject"],
               "col_widths": [2.9 * cm, 2.6 * cm, 2.4 * cm, 2.6 * cm, 6.5 * cm],
               "rows": [[date.fromisoformat(s["date"]).strftime("%d-%m-%Y %a"),
                         f"{s['session']} {s['start']}-{s['end']}",
                         (s.get("semester_name") or str(s["semester"])).replace("Semester ", "Sem "),
                         s["subject_code"], s["subject_name"]] for s in tt.slots]}]
    if not only_timetable:
        for key, sess in sorted((tt.seating or {}).items(), key=lambda kv: tts.session_order(kv[0])):
            for plan in sess["plans"]:
                if not plan["filled"]:
                    continue
                cols = [chr(65 + c) for c in range(plan["cols"])]
                rows = [[r + 1] + [(f"{x['register_no']} ({x['subject_code']})" if x else "-") for x in row]
                        for r, row in enumerate(plan["seats"])]
                tables.append({"heading": f"Seating - {key.replace('|', ' ')} - {plan['hall']} "
                                          f"({plan['filled']} candidates)", "columns": ["Row"] + cols, "rows": rows})
    return export_service.build_report_pdf(tt.title, [tt.exam_name or ""], tables, college,
                                           notes=["Students must be seated 15 minutes before the session starts."])


@router.get("/timetables/{tid}/pdf")
def timetable_pdf(tid: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    return Response(_pdf(db, _get(db, tid, user)), media_type="application/pdf")


# ---------------------------------------------------------------- student view
@router.get("/student/exams")
def my_exams(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Published timetables of my department with MY exams and MY seat in each session."""
    q = db.query(ExamTimetable).filter(ExamTimetable.status == "published")
    if user.department_id:
        q = q.filter(ExamTimetable.department_id.in_([user.department_id, None]))
    out = []
    for tt in q.order_by(ExamTimetable.created_at.desc()).limit(5):
        exams = []
        for s in tt.slots:
            if user.semester_id and s.get("semester_id") and s["semester_id"] != user.semester_id:
                continue
            seat = None
            for plan in (tt.seating or {}).get(f"{s['date']}|{s['session']}", {}).get("plans", []):
                for row in plan["seats"]:
                    for x in row:
                        if x and x.get("student_id") == user.id and x["subject_code"] == s["subject_code"]:
                            seat = {"hall": plan["hall"], "seat": x["seat"]}
            if seat or user.role != "student":
                exams.append({**s, "seat": seat})
        out.append({"id": tt.id, "title": tt.title, "exam_name": tt.exam_name, "exams": exams})
    return out
