"""Module 1: Authentication and role management."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from ..odm import or_
from ..odm import IntegrityError, Session

from ..auth.deps import get_current_user, require_role
from ..auth.security import create_access_token, hash_password, verify_password
from ..database import get_db
from ..models import User
from ..schemas.requests import ChangePasswordIn, LoginIn, UserCreate, UserUpdate
from ..services.audit import log_action
from ..utils.pagination import paginate
from ..utils.time import iso

router = APIRouter(prefix="/api", tags=["Auth & Users"])


def user_dict(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "department_id": u.department_id,
            "department": u.department.name if u.department else None, "register_no": u.register_no,
            "semester_id": u.semester_id, "semester": u.semester.name if u.semester else None,
            "is_active": u.is_active, "created_at": iso(u.created_at)}


@router.post("/auth/login")
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email.lower()).first()
    if not user or not verify_password(data.password, user.password_hash):
        log_action(db, user.id if user else None, "login_failed", "user", user.id if user else None,
                   {"email": data.email}, request)
        raise HTTPException(401, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(403, "Your account is deactivated. Contact the administrator.")
    log_action(db, user.id, "login", "user", user.id, None, request)
    return {"access_token": create_access_token(user.id, user.role), "token_type": "bearer",
            "user": user_dict(user)}


@router.post("/auth/logout")
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    log_action(db, user.id, "logout", "user", user.id, None, request)
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(get_current_user)):
    return user_dict(user)


@router.post("/auth/change-password")
def change_password(data: ChangePasswordIn, request: Request, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if not verify_password(data.old_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    user.password_hash = hash_password(data.new_password)
    db.commit()
    log_action(db, user.id, "change_password", "user", user.id, None, request)
    return {"ok": True}


# ---------------------------------------------------------------- admin user management
@router.get("/users")
def list_users(role: str | None = None, search: str | None = None, page: int = 1, size: int = 20,
               _: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    q = db.query(User)
    if role:
        q = q.filter(User.role == role)
    if search:
        like = f"%{search}%"
        q = q.filter(or_(User.name.ilike(like), User.email.ilike(like), User.register_no.ilike(like)))
    return paginate(q.order_by(User.role, User.name), page, size, user_dict)


@router.get("/users/students")
def list_students(department_id: int | None = Query(None), user: User = Depends(require_role(
        "admin", "faculty", "reviewer")), db: Session = Depends(get_db)):
    q = db.query(User).filter(User.role == "student", User.is_active.is_(True))
    dep = department_id or (user.department_id if user.role != "admin" else None)
    if dep:
        q = q.filter(User.department_id == dep)
    return [user_dict(u) for u in q.order_by(User.register_no).all()]


@router.post("/users", status_code=201)
def create_user(data: UserCreate, request: Request, admin: User = Depends(require_role("admin")),
                db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == data.email.lower()).first():
        raise HTTPException(409, "A user with this email already exists")
    u = User(name=data.name, email=data.email.lower(), password_hash=hash_password(data.password),
             role=data.role, department_id=data.department_id, register_no=data.register_no,
             semester_id=data.semester_id)
    db.add(u)
    db.commit()
    log_action(db, admin.id, "create_user", "user", u.id, {"email": u.email, "role": u.role}, request)
    return user_dict(u)


@router.put("/users/{user_id}")
def update_user(user_id: int, data: UserUpdate, request: Request, admin: User = Depends(require_role("admin")),
                db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == admin.id and (data.is_active is False or (data.role and data.role != "admin")):
        raise HTTPException(400, "You cannot deactivate or demote your own account")
    changes = data.model_dump(exclude_unset=True)
    pw = changes.pop("new_password", None)
    for k, v in changes.items():
        setattr(u, k, v)
    if pw:
        u.password_hash = hash_password(pw)
    db.commit()
    log_action(db, admin.id, "update_user", "user", u.id,
               {**changes, "password_reset": bool(pw)}, request)
    return user_dict(u)


@router.delete("/users/{user_id}")
def delete_user(user_id: int, request: Request, admin: User = Depends(require_role("admin")),
                db: Session = Depends(get_db)):
    """Deletes an account that has no exam records. Accounts with test attempts or review comments are kept
    (deactivate them instead, so marks and the review history stay intact)."""
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == admin.id:
        raise HTTPException(400, "You cannot delete your own account")
    if u.role == "admin" and db.query(User).filter(User.role == "admin", User.is_active.is_(True)).count() <= 1:
        raise HTTPException(400, "The last admin account cannot be deleted")
    name = f"{u.name} ({u.email})"
    try:
        db.delete(u)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This account has exam records (test attempts or review comments). "
                                 "Deactivate it instead, so marks and history are kept.")
    log_action(db, admin.id, "delete_user", "user", user_id, {"user": name}, request)
    return {"ok": True}

