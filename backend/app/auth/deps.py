"""FastAPI dependencies for authentication and role-based access control.

Every protected endpoint uses `require_role(...)` so permissions are enforced on
the server, not only by hiding buttons in the browser.
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Subject, User
from .security import decode_token

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not logged in")
    payload = decode_token(creds.credentials)
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired. Please log in again.")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not found or deactivated")
    return user


def require_role(*roles: str):
    """Usage: user: User = Depends(require_role("admin", "faculty"))"""

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission for this action")
        return user

    return checker


STAFF = ("admin", "faculty", "reviewer")


def ensure_subject_access(user: User, subject: Subject | None) -> Subject:
    """Faculty and reviewers may only work with subjects of their own department."""
    if subject is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subject not found")
    if user.role == "admin":
        return subject
    if user.department_id and subject.department_id != user.department_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This subject belongs to another department")
    return subject
