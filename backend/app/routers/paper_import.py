"""New feature: import a PREVIOUS-YEAR question paper (PDF / DOCX / TXT / photos).

AI splits it into questions and tags unit, CO, Bloom level, difficulty and marks; every question is
checked against the bank for duplicates. Faculty review the list and add the chosen ones to the
question bank as DRAFTS (AI only suggests).
"""
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel

from ..auth.deps import ensure_subject_access, require_role
from ..config import settings
from ..database import get_db
from ..models import PaperImport, Question, Subject, User
from ..odm import Session
from ..services import blobstore, similarity_service
from ..services import gemini_service as ai
from ..services.audit import log_action
from ..utils.time import iso
from .syllabus import extract_text

router = APIRouter(prefix="/api/imports", tags=["Previous paper import"])
editors = require_role("admin", "faculty")
IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".webp", ".heic")


def _context(subject: Subject) -> tuple[list[dict], list[dict]]:
    units = [{"unit_no": u.unit_no, "title": u.title, "topics": [t.title for t in u.topics]} for u in subject.units]
    cos = [{"co_code": c.co_code, "description": c.description} for c in subject.course_outcomes]
    return units, cos


def _flag_duplicates(db: Session, subject_id: int, questions: list[dict]) -> None:
    """Adds `matches` (similar bank questions) to every extracted question."""
    bank = db.query(Question).filter(Question.subject_id == subject_id).all()
    if not bank or not questions:
        return
    similarity_service.ensure_embeddings(db, bank)
    model, vectors = ai.embed_texts([similarity_service.normalise_text(q["text"]) or q["text"] for q in questions])
    if model != (bank[0].embedding or {}).get("m"):  # different model: compare with offline vectors
        model = ai.LOCAL_EMBED_MODEL
        vectors = [ai.local_embedding(similarity_service.normalise_text(q["text"]) or q["text"]) for q in questions]
        cands = [{"id": b.id, "text": b.text, "status": b.status,
                  "vector": ai.local_embedding(similarity_service.normalise_text(b.text) or b.text)} for b in bank]
    else:
        cands = [{"id": b.id, "text": b.text, "status": b.status, "vector": b.embedding["v"]}
                 for b in bank if b.embedding and b.embedding.get("m") == model]
    dup, sim = similarity_service.thresholds(db)
    for q, v in zip(questions, vectors):
        q["matches"] = similarity_service.compare(q["text"], v, cands, dup, sim, 3)


def import_dict(p: PaperImport, full: bool = True) -> dict:
    d = {"id": p.id, "subject_id": p.subject_id, "subject": f"{p.subject.code} - {p.subject.name}" if p.subject else None,
         "title": p.title, "original_name": p.original_name, "status": p.status, "saved_count": p.saved_count,
         "question_count": len(p.questions or []), "created_at": iso(p.created_at),
         "duplicates": sum(1 for q in p.questions or [] if any(m.get("level") == "duplicate"
                                                              for m in q.get("matches", [])))}
    if full:
        d["questions"] = p.questions
        d["text_preview"] = (p.extracted_text or "")[:3000]
    return d


@router.get("")
def list_imports(subject_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(editors)):
    q = db.query(PaperImport)
    if subject_id:
        ensure_subject_access(user, db.get(Subject, subject_id))
        q = q.filter(PaperImport.subject_id == subject_id)
    elif user.role != "admin" and user.department_id:
        q = q.filter(PaperImport.subject_id.in_(
            db.query(Subject).filter(Subject.department_id == user.department_id).ids()))
    return [import_dict(p, full=False) for p in q.order_by(PaperImport.created_at.desc()).limit(100)]


@router.post("", status_code=201)
async def upload_paper(request: Request, subject_id: int = Form(...), title: str = Form(""),
                       text: str = Form(""), files: list[UploadFile] = File(default=[]),
                       db: Session = Depends(get_db), user: User = Depends(editors)):
    subject = ensure_subject_access(user, db.get(Subject, subject_id))
    if not subject.units:
        raise HTTPException(422, "Add the syllabus units of this subject first (needed to tag the questions).")
    images, texts, names = [], [], []
    for f in files:
        content = await f.read()
        if len(content) > settings.MAX_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(413, f"{f.filename} is larger than {settings.MAX_UPLOAD_MB} MB")
        name = f.filename or "paper"
        names.append(name)
        if Path(name).suffix.lower() in IMAGE_TYPES:
            images.append(content)
        else:
            texts.append(extract_text(name, content))
        stored = settings.UPLOAD_DIR / f"oldpaper_{subject_id}_{uuid.uuid4().hex}{Path(name).suffix}"
        blobstore.save(db, stored, content)
    full_text = "\n".join([text.strip(), *texts]).strip()
    if not full_text and not images:
        raise HTTPException(422, "Upload a PDF, DOCX, TXT or photos of the paper, or paste its text.")
    if texts and not "".join(texts).strip() and not images:
        raise HTTPException(422, "No text could be read from this file (it may be a scanned image). "
                                 "Upload photos of the pages instead.")
    units, cos = _context(subject)
    questions, method = ai.extract_paper_questions(subject_name=subject.name, units=units, cos=cos,
                                                   text=full_text, images=images or None)
    if not questions:
        raise HTTPException(422, "No questions were found. Check that the file is a question paper.")
    _flag_duplicates(db, subject_id, questions)
    for i, q in enumerate(questions):
        q["no"] = i + 1
        q["selected"] = not any(m.get("level") == "duplicate" for m in q.get("matches", []))
    p = PaperImport(subject_id=subject_id, title=(title or (names[0] if names else "Pasted paper"))[:160],
                    original_name=", ".join(names)[:255] or None, extracted_text=full_text[:50000],
                    questions=questions, status="extracted", created_by=user.id)
    db.add(p)
    db.commit()
    log_action(db, user.id, "import_old_paper", "import", p.id, {"questions": len(questions), "method": method},
               request)
    out = import_dict(p)
    out["method"] = method
    return out


@router.get("/{iid}")
def get_import(iid: int, db: Session = Depends(get_db), user: User = Depends(editors)):
    p = db.get(PaperImport, iid)
    if not p:
        raise HTTPException(404, "Import not found")
    ensure_subject_access(user, db.get(Subject, p.subject_id))
    return import_dict(p)


class ImportEditIn(BaseModel):
    questions: list[dict]


@router.put("/{iid}")
def edit_import(iid: int, data: ImportEditIn, db: Session = Depends(get_db), user: User = Depends(editors)):
    p = db.get(PaperImport, iid)
    if not p:
        raise HTTPException(404, "Import not found")
    ensure_subject_access(user, db.get(Subject, p.subject_id))
    keep = ("no", "text", "type", "marks", "unit_no", "co_code", "bloom_level", "difficulty", "options",
            "correct_option", "matches", "selected", "saved_id")
    p.questions = [{k: q.get(k) for k in keep if k in q} for q in data.questions]
    db.commit()
    return import_dict(p)


@router.post("/{iid}/save")
def save_to_bank(iid: int, request: Request, db: Session = Depends(get_db), user: User = Depends(editors)):
    """Adds every selected (and not yet saved) question to the question bank as a DRAFT."""
    p = db.get(PaperImport, iid)
    if not p:
        raise HTTPException(404, "Import not found")
    subject = ensure_subject_access(user, db.get(Subject, p.subject_id))
    units = {u.unit_no: u for u in subject.units}
    cos = {c.co_code: c for c in subject.course_outcomes}
    created, skipped = [], []
    questions = [dict(q) for q in p.questions or []]
    for q in questions:
        if not q.get("selected") or q.get("saved_id"):
            continue
        text = (q.get("text") or "").strip()
        qtype = q.get("type") if q.get("type") in ("mcq", "short", "long", "fill") else "short"
        options = q.get("options") if qtype == "mcq" else None
        correct = q.get("correct_option") if options else None
        if qtype == "mcq" and (not options or len(options) < 2 or correct is None):
            skipped.append({"no": q.get("no"), "reason": "MCQ needs options and the correct option"})
            continue
        if len(text) < 3:
            skipped.append({"no": q.get("no"), "reason": "Question text is empty"})
            continue
        unit = units.get(q.get("unit_no"))
        co = cos.get(q.get("co_code"))
        nq = Question(subject_id=subject.id, unit_id=unit.id if unit else None, text=text, type=qtype,
                      options=options, correct_option=correct, marks=max(1, int(q.get("marks") or 1)),
                      difficulty=q.get("difficulty") if q.get("difficulty") in ai.DIFFS else "Medium",
                      bloom_level=q.get("bloom_level") if q.get("bloom_level") in ai.BLOOMS else "Understand",
                      co_id=co.id if co else None, source="import", status="draft", created_by=user.id)
        db.add(nq)
        db.flush()
        q["saved_id"] = nq.id
        created.append(nq.id)
    p.questions = questions
    p.saved_count = sum(1 for q in questions if q.get("saved_id"))
    p.status = "saved" if p.saved_count else p.status
    db.commit()
    log_action(db, user.id, "save_imported_questions", "import", p.id, {"created": len(created)}, request)
    return {"created": created, "skipped": skipped, "import": import_dict(p)}


@router.delete("/{iid}")
def delete_import(iid: int, db: Session = Depends(get_db), user: User = Depends(editors)):
    p = db.get(PaperImport, iid)
    if not p:
        raise HTTPException(404, "Import not found")
    ensure_subject_access(user, db.get(Subject, p.subject_id))
    db.delete(p)
    db.commit()
    return {"ok": True}
