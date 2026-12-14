"""Notifications centre (bell icon): alerts for reviews, approvals, tests, results, badges and timetables."""
from fastapi import APIRouter, Depends, HTTPException

from ..auth.deps import get_current_user
from ..database import get_db
from ..models import Notification, User
from ..odm import Session
from ..utils.time import iso

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


def note_dict(n: Notification) -> dict:
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link, "read": n.read,
            "created_at": iso(n.created_at)}


@router.get("")
def list_notifications(unread_only: bool = False, limit: int = 30, db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)):
    q = db.query(Notification).filter(Notification.user_id == user.id)
    if unread_only:
        q = q.filter(Notification.read.is_(False))
    unread = db.query(Notification).filter(Notification.user_id == user.id, Notification.read.is_(False)).count()
    rows = q.order_by(Notification.created_at.desc()).limit(max(1, min(limit, 100))).all()
    return {"unread": unread, "items": [note_dict(n) for n in rows]}


@router.get("/count")
def unread_count(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"unread": db.query(Notification).filter(Notification.user_id == user.id,
                                                    Notification.read.is_(False)).count()}


def _own(db: Session, nid: int, user: User) -> Notification:
    n = db.get(Notification, nid)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    return n


@router.post("/{nid}/read")
def mark_read(nid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _own(db, nid, user).read = True
    db.commit()
    return {"ok": True}


@router.post("/read-all")
def mark_all_read(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    n = db.query(Notification).filter(Notification.user_id == user.id, Notification.read.is_(False)) \
        .update({"read": True})
    return {"updated": n}


@router.delete("/{nid}")
def delete_notification(nid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.delete(_own(db, nid, user))
    db.commit()
    return {"ok": True}
