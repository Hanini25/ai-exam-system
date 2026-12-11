"""Audit logging helper: every important action is recorded in audit_logs."""
import json

from fastapi import Request
from sqlalchemy.orm import Session

from ..models import AuditLog


def log_action(db: Session, user_id: int | None, action: str, entity: str | None = None,
               entity_id: int | None = None, details=None, request: Request | None = None,
               commit: bool = True) -> None:
    if details is not None and not isinstance(details, str):
        details = json.dumps(details, default=str)[:4000]
    ip = None
    if request is not None and request.client:
        ip = request.client.host
    db.add(AuditLog(user_id=user_id, action=action, entity=entity, entity_id=entity_id,
                    details=details, ip=ip))
    if commit:
        db.commit()
