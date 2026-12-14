"""Admin: see where the data is stored (MongoDB) and move everything to MongoDB Atlas with one click."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..auth.deps import require_role
from ..config import ENV_FILE, settings
from ..database import SessionLocal
from ..models import User
from ..services import cloud_db
from ..services.cloud_db import describe
from ..services.audit import log_action

router = APIRouter(prefix="/api/admin/database", tags=["Database (MongoDB)"])
admin = require_role("admin")

SUMMARY = {"users": "Users", "subjects": "Subjects", "questions": "Questions", "question_papers": "Question papers",
           "tests": "Online tests", "test_attempts": "Test attempts", "practice_papers": "Practice papers",
           "script_checks": "Answer sheets", "file_blobs": "Stored files", "notifications": "Notifications", "audit_logs": "Audit log entries"}


def _has_local_backup() -> bool:
    return ENV_FILE.exists() and any(ln.startswith("LOCAL_MONGODB_URI=") for ln in ENV_FILE.read_text().splitlines())


@router.get("")
def status(_: User = Depends(admin)):
    c = cloud_db.counts()
    from ..odm import client
    try:
        version = client().server_info().get("version")
    except Exception:  # noqa: BLE001
        version = None
    return {"current": {**describe(settings.MONGODB_URI), "server": f"MongoDB {version}" if version else None},
            "local_backup": _has_local_backup(),
            "summary": [{"label": label, "count": c.get(t, 0)} for t, label in SUMMARY.items()],
            "total_rows": sum(c.values())}


class LinkIn(BaseModel):
    url: str = Field(min_length=10, max_length=600)
    overwrite: bool = False


@router.post("/test")
def test_link(data: LinkIn, _: User = Depends(admin)):
    try:
        return cloud_db.test(data.url)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except Exception as exc:  # wrong password, host, network ...
        raise HTTPException(422, f"Could not connect: {str(exc)[:220]}")


@router.post("/move-to-cloud")
def move(data: LinkIn, request: Request, user: User = Depends(admin)):
    if describe(settings.MONGODB_URI)["cloud"]:
        raise HTTPException(409, "The data is already in the cloud.")
    try:
        result = cloud_db.copy_all(data.url, overwrite=data.overwrite)  # link cleaned inside
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except Exception as exc:
        raise HTTPException(502, f"Copy failed – nothing was switched: {str(exc)[:240]}")
    db = SessionLocal()
    try:
        log_action(db, user.id, "database_moved_to_cloud", "system", None,
                   {"host": describe(data.url)["host"], "rows": result["rows"]}, request)
    finally:
        db.close()
    cloud_db.switch_env(cloud_db.clean_link(data.url), settings.MONGODB_URI)
    cloud_db.restart_soon()
    return {**result, "now": describe(cloud_db.clean_link(data.url))}


@router.post("/use-local")
def use_local(request: Request, user: User = Depends(admin)):
    local = cloud_db.switch_back_env()
    if not local:
        raise HTTPException(409, "No local database link is saved.")
    db = SessionLocal()
    try:
        log_action(db, user.id, "database_switched_to_local", "system", None, None, request)
    finally:
        db.close()
    cloud_db.restart_soon()
    return {"now": describe(local)}


@router.get("/link")
def cloud_link(request: Request, _: User = Depends(admin)):
    """The full cloud link (with password), so it can be copied into Render's settings.
    Only answered on this computer (never by the online server), because it contains the password."""
    import os
    host = request.client.host if request.client else ""
    if os.getenv("RENDER") or os.getenv("FRONTEND_DIST") or host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "The link can only be copied on the computer that runs the app.")
    if not describe(settings.MONGODB_URI)["cloud"]:
        raise HTTPException(409, "The data is not in the cloud yet.")
    return {"url": settings.MONGODB_URI, "database": settings.MONGODB_DB}

