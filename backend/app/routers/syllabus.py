"""Module 3 (part 1): Syllabus upload, text extraction and AI-assisted unit/topic extraction."""
import io
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from ..auth.deps import STAFF, ensure_subject_access, require_role
from ..config import settings
from ..database import get_db
from ..models import Subject, SyllabusVersion, Topic, Unit, User
from ..schemas.requests import ApplyUnitsIn
from ..services import gemini_service as ai
from ..services.audit import log_action
from ..utils.time import iso

router = APIRouter(prefix="/api", tags=["Syllabus"])
editors = require_role("admin", "faculty")


def extract_text(filename: str, content: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    if ext == ".docx":
        from docx import Document
        doc = Document(io.BytesIO(content))
        lines = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                lines.append(" | ".join(c.text for c in row.cells))
        return "\n".join(lines)
    if ext == ".txt":
        return content.decode("utf-8", errors="ignore")
    raise HTTPException(415, "Only PDF, DOCX or TXT syllabus files are supported")


def version_dict(v: SyllabusVersion) -> dict:
    return {"id": v.id, "subject_id": v.subject_id, "version": v.version, "regulation": v.regulation,
            "original_name": v.original_name, "is_active": v.is_active, "uploaded_at": iso(v.uploaded_at),
            "text_length": len(v.extracted_text or ""), "preview": (v.extracted_text or "")[:1500]}


@router.get("/subjects/{subject_id}/syllabus")
def list_versions(subject_id: int, db: Session = Depends(get_db), user: User = Depends(require_role(*STAFF))):
    ensure_subject_access(user, db.get(Subject, subject_id))
    rows = (db.query(SyllabusVersion).filter(SyllabusVersion.subject_id == subject_id)
            .order_by(SyllabusVersion.uploaded_at.desc()).all())
    return [version_dict(v) for v in rows]


@router.post("/subjects/{subject_id}/syllabus", status_code=201)
async def upload_syllabus(subject_id: int, request: Request, file: UploadFile = File(...),
                          version: str = Form(...), regulation: str = Form(""),
                          db: Session = Depends(get_db), user: User = Depends(editors)):
    ensure_subject_access(user, db.get(Subject, subject_id))
    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File is larger than {settings.MAX_UPLOAD_MB} MB")
    text = extract_text(file.filename or "file", content)
    stored = settings.UPLOAD_DIR / f"syllabus_{subject_id}_{uuid.uuid4().hex}{Path(file.filename or '').suffix}"
    from ..services import blobstore
    blobstore.save(db, stored, content)
    db.query(SyllabusVersion).filter(SyllabusVersion.subject_id == subject_id).update(
        {SyllabusVersion.is_active: False})
    v = SyllabusVersion(subject_id=subject_id, version=version[:30], regulation=regulation[:60] or None,
                        file_path=str(stored), original_name=file.filename, extracted_text=text,
                        is_active=True, uploaded_by=user.id)
    db.add(v)
    db.commit()
    log_action(db, user.id, "upload_syllabus", "syllabus", v.id, {"file": file.filename}, request)
    return version_dict(v)


@router.get("/syllabus/{version_id}/download")
def download_syllabus(version_id: int, db: Session = Depends(get_db), user: User = Depends(require_role(*STAFF))):
    from urllib.parse import quote

    from fastapi.responses import Response

    from ..services import blobstore
    v = db.get(SyllabusVersion, version_id)
    data = blobstore.read(db, v.file_path) if v else None
    if data is None:
        raise HTTPException(404, "File not found")
    ensure_subject_access(user, db.get(Subject, v.subject_id))
    name = v.original_name or Path(v.file_path).name
    return Response(data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


@router.post("/syllabus/{version_id}/extract-units")
def ai_extract_units(version_id: int, db: Session = Depends(get_db), user: User = Depends(editors)):
    """AI proposes units/topics from the syllabus text. Nothing is saved until faculty confirm."""
    v = db.get(SyllabusVersion, version_id)
    if not v:
        raise HTTPException(404, "Syllabus version not found")
    ensure_subject_access(user, db.get(Subject, v.subject_id))
    if not (v.extracted_text or "").strip():
        raise HTTPException(400, "No text could be read from this file (it may be a scanned image).")
    return ai.extract_units_from_syllabus(v.extracted_text).model_dump()


@router.post("/subjects/{subject_id}/units/apply")
def apply_units(subject_id: int, data: ApplyUnitsIn, request: Request, db: Session = Depends(get_db),
                user: User = Depends(editors)):
    """Save faculty-confirmed units/topics. Existing units with the same number are updated (topics merged)."""
    subject = ensure_subject_access(user, db.get(Subject, subject_id))
    existing = {u.unit_no: u for u in subject.units}
    for item in data.units:
        no = int(item.get("unit_no"))
        title = str(item.get("title") or f"Unit {no}")[:200]
        unit = existing.get(no)
        if unit is None:
            unit = Unit(subject_id=subject_id, unit_no=no, title=title)
            db.add(unit)
            db.flush()
            existing[no] = unit
        else:
            unit.title = title
        have = {t.title.lower() for t in unit.topics}
        if data.replace:
            for t in list(unit.topics):
                if t.title.lower() not in {str(x).lower() for x in item.get("topics", [])}:
                    unit.topics.remove(t)
            have = {t.title.lower() for t in unit.topics}
        for title in item.get("topics", []):
            title = str(title).strip()[:255]
            if title and title.lower() not in have:
                db.add(Topic(unit_id=unit.id, title=title))
                have.add(title.lower())
    db.commit()
    log_action(db, user.id, "apply_units", "subject", subject_id, {"units": len(data.units)}, request)
    return {"ok": True}
