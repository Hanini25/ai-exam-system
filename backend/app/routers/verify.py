"""Module 19: Public QR verification page (no login). Never reveals any question."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import QuestionPaper
from ..services import paper_service, qr_service
from ..utils.time import iso

router = APIRouter(prefix="/api/verify", tags=["Public verification"])


@router.get("/{token}")
def verify(token: str, db: Session = Depends(get_db)):
    p = db.query(QuestionPaper).filter(QuestionPaper.qr_token == token).first()
    if not p or p.status != "approved":
        return {"valid": False, "message": "This QR code does not match any approved question paper."}
    current = qr_service.content_hash(paper_service.paper_snapshot(p))
    intact = current == p.content_hash
    return {
        "valid": True,
        "intact": intact,
        "message": "Authentic question paper." if intact else
                   "WARNING: this paper was modified after approval.",
        "institution": "P.T. Lee Chengalvaraya Naicker Polytechnic College",
        "subject": f"{p.subject.code} - {p.subject.name}",
        "exam": p.exam_name,
        "set": p.set_label,
        "version": p.version,
        "approved_by": p.approver.name if p.approver else None,
        "approved_at": iso(p.approved_at),
        "fingerprint": p.content_hash[:16] if p.content_hash else None,
    }
