"""Notifications centre: small helper used by the workflow to tell users what needs their attention."""
from ..models import Notification, Subject, User
from ..odm import Session


def notify(db: Session, user_ids, kind: str, title: str, body: str = "", link: str | None = None,
           exclude: int | None = None) -> int:
    """Create one notification for each user id (duplicates and `exclude` are skipped). Not committed."""
    n = 0
    for uid in dict.fromkeys(u for u in user_ids if u and u != exclude):
        db.add(Notification(user_id=uid, kind=kind, title=title[:200], body=(body or "")[:1000], link=link))
        n += 1
    return n


def staff_ids(db: Session, roles: tuple[str, ...], department_id: int | None) -> list[int]:
    q = db.query(User).filter(User.role.in_(list(roles)), User.is_active.is_(True))
    if department_id:
        q = q.filter((User.department_id == department_id) | (User.role == "admin"))
    return q.ids()


def students_of_subject(db: Session, subject: Subject) -> list[int]:
    """Students of the subject's department (and semester, when students have one set)."""
    q = db.query(User).filter(User.role == "student", User.is_active.is_(True))
    if subject.department_id:
        q = q.filter(User.department_id == subject.department_id)
    rows = q.all()
    same_sem = [u.id for u in rows if u.semester_id == subject.semester_id]
    return same_sem or [u.id for u in rows if not u.semester_id]
