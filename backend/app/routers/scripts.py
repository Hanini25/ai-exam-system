"""Handwritten answer-sheet checking (innovation feature).

Faculty photograph a student's written answer booklet; the AI reads the handwriting, writes out each
answer and suggests marks against the approved answer key. Faculty can correct the reading, change any
mark and must confirm the script. Every step is audit-logged.
"""
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from ..odm import Session

from ..auth.deps import STAFF, ensure_subject_access, require_role
from ..config import settings
from ..database import get_db
from ..models import QuestionPaper, ScriptCheck, Subject, User
from ..services import script_service as svc
from ..services.audit import log_action
from ..utils.queries import department_subject_ids
from ..utils.time import iso, utcnow

router = APIRouter(prefix="/api/scripts", tags=["Handwritten answer-sheet checking"])
staff = require_role(*STAFF)
MAX_PAGES = 10


def _paper(db: Session, paper_id: int, user: User) -> QuestionPaper:
    p = db.get(QuestionPaper, paper_id)
    if not p:
        raise HTTPException(404, "Paper not found")
    ensure_subject_access(user, p.subject)
    if p.status != "approved":
        raise HTTPException(409, "Only approved papers (with answer keys) can be used for checking")
    return p


def _script(db: Session, sid: int, user: User) -> ScriptCheck:
    s = db.get(ScriptCheck, sid)
    if not s:
        raise HTTPException(404, "Answer sheet not found")
    ensure_subject_access(user, s.paper.subject)
    return s


def _summary(s: ScriptCheck) -> dict:
    return {"id": s.id, "paper_id": s.paper_id, "register_no": s.register_no, "student_name": s.student_name,
            "pages": len(s.images or []), "status": s.status, "ai_total": s.ai_total, "final_total": s.final_total,
            "total_marks": s.paper.template.total_marks, "legibility": s.legibility,
            "created_at": iso(s.created_at), "verified_at": iso(s.verified_at),
            "verified_by": s.checker.name if s.checker else None}


def _detail(s: ScriptCheck) -> dict:
    qs = svc.paper_questions(s.paper)
    d = _summary(s)
    d.update(paper={"id": s.paper.id, "label": f"{s.paper.exam_name} · Set {s.paper.set_label}",
                    "subject": f"{s.paper.subject.code} – {s.paper.subject.name}"},
             notes=s.notes, questions=qs, answers=s.answers or {})
    return d


@router.get("/papers")
def papers_for_checking(db: Session = Depends(get_db), user: User = Depends(staff)):
    q = db.query(QuestionPaper).filter(QuestionPaper.status == "approved")
    if user.role != "admin" and user.department_id:
        q = q.filter(QuestionPaper.subject_id.in_(department_subject_ids(db, user.department_id)))
    out = []
    for p in q.order_by(QuestionPaper.approved_at.desc()):
        qs = svc.paper_questions(p)
        out.append({"id": p.id, "label": f"{p.exam_name} · Set {p.set_label}",
                    "subject": f"{p.subject.code} – {p.subject.name}", "total_marks": p.template.total_marks,
                    "questions": len(qs), "missing_keys": sum(1 for x in qs if not x["has_key"]),
                    "checked": db.query(ScriptCheck).filter(ScriptCheck.paper_id == p.id).count()})
    return out


@router.get("")
def list_scripts(paper_id: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    p = db.get(QuestionPaper, paper_id)
    if not p:
        raise HTTPException(404, "Paper not found")
    ensure_subject_access(user, p.subject)
    rows = db.query(ScriptCheck).filter(ScriptCheck.paper_id == paper_id).order_by(ScriptCheck.created_at.desc())
    return [_summary(s) for s in rows]


@router.post("", status_code=201)
async def upload_script(request: Request, paper_id: int = Form(...), register_no: str = Form(""),
                        student_name: str = Form(""), files: list[UploadFile] = File(...),
                        db: Session = Depends(get_db), user: User = Depends(staff)):
    p = _paper(db, paper_id, user)
    if not files:
        raise HTTPException(422, "Add at least one photo of the answer sheet")
    if len(files) > MAX_PAGES:
        raise HTTPException(422, f"Up to {MAX_PAGES} pages per answer sheet")
    raw = []
    for f in files:
        data = await f.read()
        if len(data) > settings.MAX_UPLOAD_MB * 1024 * 1024 * 2:
            raise HTTPException(413, f"{f.filename} is too large")
        raw.append((f.filename or "page.jpg", data))
    try:
        names = svc.save_images(db, raw)
    except Exception:
        raise HTTPException(422, "Could not open the photo. Please upload JPG or PNG images.")
    reg = register_no.strip() or None
    student = db.query(User).filter(User.register_no == reg, User.role == "student").first() if reg else None
    s = ScriptCheck(paper_id=p.id, student_id=student.id if student else None, register_no=reg,
                    student_name=(student_name.strip() or (student.name if student else None)) or None,
                    images=names, created_by=user.id)
    db.add(s)
    db.flush()
    svc.run_ai(db, s, svc.paper_questions(p))
    db.commit()
    log_action(db, user.id, "script_ai_check", "script", s.id,
               {"paper": p.id, "pages": len(names), "status": s.status, "ai_total": s.ai_total}, request)
    return _detail(s)


@router.get("/{sid}")
def get_script(sid: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    return _detail(_script(db, sid, user))


@router.get("/{sid}/images/{idx}")
def script_image(sid: int, idx: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    s = _script(db, sid, user)
    if not 0 <= idx < len(s.images or []):
        raise HTTPException(404, "Page not found")
    try:
        return Response(svc.image_bytes(db, s.images[idx]), media_type="image/jpeg")
    except FileNotFoundError:
        raise HTTPException(404, "Photo not found")


class AnswerEdit(BaseModel):
    transcript: Optional[str] = None
    final_marks: Optional[float] = None
    remark: Optional[str] = None


class ScriptEdit(BaseModel):
    answers: dict[str, AnswerEdit] = {}
    register_no: Optional[str] = None
    student_name: Optional[str] = None


@router.put("/{sid}")
def edit_script(sid: int, data: ScriptEdit, request: Request, db: Session = Depends(get_db),
                user: User = Depends(staff)):
    s = _script(db, sid, user)
    qs = {str(q["no"]): q for q in svc.paper_questions(s.paper)}
    answers = dict(s.answers or {})
    for no, e in data.answers.items():
        if no not in qs:
            continue
        a = dict(answers.get(no) or {})
        if e.transcript is not None:
            a["transcript"] = e.transcript
        if e.final_marks is not None:
            if e.final_marks < 0 or e.final_marks > qs[no]["marks"]:
                raise HTTPException(422, f"Q{no}: marks must be between 0 and {qs[no]['marks']}")
            a["final_marks"] = round(e.final_marks * 2) / 2
        if e.remark is not None:
            a["remark"] = e.remark
        answers[no] = a
    s.answers = answers
    if data.register_no is not None:
        s.register_no = data.register_no.strip() or None
        st = db.query(User).filter(User.register_no == s.register_no, User.role == "student").first() \
            if s.register_no else None
        s.student_id = st.id if st else None
    if data.student_name is not None:
        s.student_name = data.student_name.strip() or None
    s.final_total = svc.totals(list(qs.values()), answers, "final_marks")
    if s.status == "verified":  # any change after confirmation needs a new confirmation
        s.status = "ai_checked"
    db.commit()
    return _detail(s)


class RecheckIn(BaseModel):
    nos: Optional[list[int]] = None


@router.post("/{sid}/recheck")
def recheck(sid: int, data: RecheckIn, request: Request, db: Session = Depends(get_db),
            user: User = Depends(staff)):
    """Mark again from the (corrected or typed) text, e.g. after fixing a word the AI misread."""
    s = _script(db, sid, user)
    mode = svc.recheck_text(s, svc.paper_questions(s.paper), data.nos)
    db.commit()
    log_action(db, user.id, "script_recheck", "script", s.id, {"mode": mode}, request)
    out = _detail(s)
    out["mode"] = mode
    return out


@router.post("/{sid}/read-again")
def read_again(sid: int, request: Request, db: Session = Depends(get_db), user: User = Depends(staff)):
    """Ask the AI to read the photos again (e.g. it was busy the first time)."""
    s = _script(db, sid, user)
    svc.run_ai(db, s, svc.paper_questions(s.paper))
    db.commit()
    log_action(db, user.id, "script_ai_check", "script", s.id, {"status": s.status}, request)
    return _detail(s)


@router.post("/{sid}/verify")
def verify(sid: int, request: Request, db: Session = Depends(get_db), user: User = Depends(staff)):
    s = _script(db, sid, user)
    if s.status == "needs_typing":
        raise HTTPException(409, "Type or read the answers first")
    s.status, s.verified_by, s.verified_at = "verified", user.id, utcnow()
    db.commit()
    log_action(db, user.id, "script_verified", "script", s.id,
               {"ai_total": s.ai_total, "final_total": s.final_total}, request)
    return _detail(s)


@router.delete("/{sid}")
def delete_script(sid: int, request: Request, db: Session = Depends(get_db), user: User = Depends(staff)):
    s = _script(db, sid, user)
    from ..services import blobstore
    for n in s.images or []:
        blobstore.delete(db, svc.SCRIPT_DIR / n)
    db.delete(s)
    db.commit()
    log_action(db, user.id, "script_deleted", "script", sid, None, request)
    return {"deleted": True}
