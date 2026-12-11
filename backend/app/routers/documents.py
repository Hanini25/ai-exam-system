"""Module 9: Secure examination document management + audit log viewer."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..auth.deps import STAFF, ensure_subject_access, require_role
from ..database import get_db
from ..models import AuditLog, ExportedFile, QuestionPaper, Subject, User
from ..services.audit import log_action
from ..utils.pagination import paginate
from ..utils.time import iso

router = APIRouter(prefix="/api", tags=["Documents & audit"])

MEDIA = {"pdf": "application/pdf",
         "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def _can_access(user: User, f: ExportedFile) -> bool:
    if user.role == "admin":
        return True
    if f.paper is None:
        return f.created_by == user.id
    if user.department_id and f.paper.subject.department_id != user.department_id:
        return False
    if user.role == "reviewer":
        return True
    # faculty: own papers only
    return f.paper.created_by == user.id or f.created_by == user.id


def doc_dict(f: ExportedFile) -> dict:
    return {"id": f.id, "paper_id": f.paper_id, "kind": f.kind, "fmt": f.fmt, "file_name": f.file_name,
            "created_by": f.creator.name if f.creator else None, "created_at": iso(f.created_at),
            "exam_name": f.paper.exam_name if f.paper else None,
            "set_label": f.paper.set_label if f.paper else None,
            "subject_code": f.paper.subject.code if f.paper else None,
            "paper_version": f.paper.version if f.paper else None}


@router.get("/documents")
def list_documents(paper_id: int | None = None, db: Session = Depends(get_db),
                   user: User = Depends(require_role(*STAFF))):
    q = db.query(ExportedFile)
    if paper_id:
        q = q.filter(ExportedFile.paper_id == paper_id)
    return [doc_dict(f) for f in q.order_by(ExportedFile.created_at.desc()).limit(500) if _can_access(user, f)]


@router.get("/documents/{doc_id}/download")
def download(doc_id: int, request: Request, db: Session = Depends(get_db),
             user: User = Depends(require_role(*STAFF))):
    from urllib.parse import quote

    from fastapi.responses import Response

    from ..services import blobstore
    f = db.get(ExportedFile, doc_id)
    data = blobstore.read(db, f.file_path) if f else None
    if data is None:
        raise HTTPException(404, "Document not found")
    if not _can_access(user, f):
        log_action(db, user.id, "download_denied", "document", f.id, None, request)
        raise HTTPException(403, "You are not allowed to download this document")
    log_action(db, user.id, "download", "document", f.id, {"file": f.file_name}, request)
    return Response(data, media_type=MEDIA.get(f.fmt, "application/octet-stream"),
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(f.file_name)}"})


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: int, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(require_role("admin"))):
    f = db.get(ExportedFile, doc_id)
    if not f:
        raise HTTPException(404, "Document not found")
    from ..services import blobstore
    blobstore.delete(db, f.file_path)
    db.delete(f)
    db.commit()
    log_action(db, user.id, "delete_document", "document", doc_id, None, request)
    return {"ok": True}


@router.get("/audit-logs")
def audit_logs(action: str | None = None, user_id: int | None = None, entity: str | None = None,
               date_from: str | None = None, date_to: str | None = None, page: int = 1, size: int = 50,
               db: Session = Depends(get_db), _: User = Depends(require_role("admin"))):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action == action)
    if user_id:
        q = q.filter(AuditLog.user_id == user_id)
    if entity:
        q = q.filter(AuditLog.entity == entity)
    if date_from:
        q = q.filter(AuditLog.timestamp >= date_from)
    if date_to:
        q = q.filter(AuditLog.timestamp <= date_to + " 23:59:59")
    return paginate(q.order_by(AuditLog.id.desc()), page, size, lambda a: {
        "id": a.id, "user": a.user.name if a.user else "-", "role": a.user.role if a.user else "-",
        "action": a.action, "entity": a.entity, "entity_id": a.entity_id, "details": a.details, "ip": a.ip,
        "timestamp": iso(a.timestamp)})


@router.get("/audit-logs/actions")
def audit_actions(db: Session = Depends(get_db), _: User = Depends(require_role("admin"))):
    return sorted({a for (a,) in db.query(AuditLog.action).distinct()})


@router.get("/papers-for-subject/{subject_id}")
def approved_papers(subject_id: int, db: Session = Depends(get_db), user: User = Depends(require_role(*STAFF))):
    """Helper for test scheduling: approved papers of a subject."""
    ensure_subject_access(user, db.get(Subject, subject_id))
    rows = (db.query(QuestionPaper).filter(QuestionPaper.subject_id == subject_id,
                                           QuestionPaper.status == "approved")
            .order_by(QuestionPaper.approved_at.desc()).all())
    return [{"id": p.id, "label": f"{p.exam_name} - Set {p.set_label} (v{p.version})"} for p in rows]
