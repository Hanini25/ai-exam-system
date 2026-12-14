"""New feature: student progress page and achievement badges (students see their own; staff can mentor)."""
from fastapi import APIRouter, Depends, HTTPException

from ..auth.deps import STAFF, require_role
from ..database import get_db
from ..models import Badge, User
from ..odm import Session
from ..services import badge_service

router = APIRouter(prefix="/api/progress", tags=["Student progress & badges"])


@router.get("/me")
def my_progress(db: Session = Depends(get_db), user: User = Depends(require_role("student"))):
    return badge_service.progress(db, user)


@router.get("/students/{student_id}")
def student_progress(student_id: int, db: Session = Depends(get_db), user: User = Depends(require_role(*STAFF))):
    st = db.get(User, student_id)
    if not st or st.role != "student" or (user.role != "admin" and user.department_id
                                         and st.department_id != user.department_id):
        raise HTTPException(404, "Student not found")
    return badge_service.progress(db, st)


@router.get("/class")
def class_badges(db: Session = Depends(get_db), user: User = Depends(require_role(*STAFF))):
    """Badges earned per student of the department (for mentoring and encouragement)."""
    q = db.query(User).filter(User.role == "student", User.is_active.is_(True))
    if user.role != "admin" and user.department_id:
        q = q.filter(User.department_id == user.department_id)
    students = q.order_by(User.register_no).all()
    counts: dict[int, list] = {}
    for b in db.query(Badge).filter(Badge.student_id.in_([s.id for s in students])):
        counts.setdefault(b.student_id, []).append(b.icon)
    return [{"id": s.id, "name": s.name, "register_no": s.register_no, "badges": counts.get(s.id, []),
             "badge_count": len(counts.get(s.id, []))} for s in students]
