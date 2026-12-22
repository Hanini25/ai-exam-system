"""Module 2: Institutional academic configuration (+ units/topics, COs, POs, CO-PO matrix,
exam templates and admin settings)."""
from fastapi import APIRouter, Depends, HTTPException, Request
from ..odm import IntegrityError
from ..odm import Session

from ..auth.deps import STAFF, ensure_subject_access, get_current_user, require_role
from ..database import get_db
from ..models import (CoPoMatrix, CourseOutcome, Department, ExamTemplate, Programme, ProgrammeOutcome,
                      Question, Semester, Subject, Topic, Unit, User)
from ..schemas.requests import (COIn, DepartmentIn, MatrixIn, POIn, ProgrammeIn, SemesterIn, SettingsIn,
                                SubjectIn, TemplateIn, TopicIn, UnitIn)
from ..services import settings_service
from ..services.audit import log_action
from ..services.validation_service import section_totals

router = APIRouter(prefix="/api", tags=["Academic configuration"])
admin_only = require_role("admin")
staff = require_role(*STAFF)
editors = require_role("admin", "faculty")


def _commit(db: Session, what: str = "record"):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"This {what} already exists or is still in use")


# ---------------------------------------------------------------- departments / programmes / semesters
@router.get("/departments")
def list_departments(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [{"id": d.id, "name": d.name, "code": d.code} for d in db.query(Department).order_by(Department.name)]


@router.post("/departments", status_code=201)
def create_department(data: DepartmentIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    d = Department(**data.model_dump())
    db.add(d)
    _commit(db, "department")
    return {"id": d.id, **data.model_dump()}


@router.put("/departments/{item_id}")
def update_department(item_id: int, data: DepartmentIn, db: Session = Depends(get_db),
                      _: User = Depends(admin_only)):
    d = db.get(Department, item_id) or _404("Department")
    d.name, d.code = data.name, data.code
    _commit(db, "department")
    return {"id": d.id, **data.model_dump()}


@router.delete("/departments/{item_id}")
def delete_department(item_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    db.delete(db.get(Department, item_id) or _404("Department"))
    _commit(db, "department")
    return {"ok": True}


@router.get("/programmes")
def list_programmes(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [{"id": p.id, "name": p.name, "code": p.code, "department_id": p.department_id,
             "department": p.department.name} for p in db.query(Programme).order_by(Programme.name)]


@router.post("/programmes", status_code=201)
def create_programme(data: ProgrammeIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    p = Programme(**data.model_dump())
    db.add(p)
    _commit(db, "programme")
    return {"id": p.id, **data.model_dump()}


@router.put("/programmes/{item_id}")
def update_programme(item_id: int, data: ProgrammeIn, db: Session = Depends(get_db),
                     _: User = Depends(admin_only)):
    p = db.get(Programme, item_id) or _404("Programme")
    for k, v in data.model_dump().items():
        setattr(p, k, v)
    _commit(db, "programme")
    return {"id": p.id, **data.model_dump()}


@router.delete("/programmes/{item_id}")
def delete_programme(item_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    db.delete(db.get(Programme, item_id) or _404("Programme"))
    _commit(db, "programme")
    return {"ok": True}


@router.get("/semesters")
def list_semesters(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [{"id": s.id, "number": s.number, "name": s.name} for s in db.query(Semester).order_by(Semester.number)]


@router.post("/semesters", status_code=201)
def create_semester(data: SemesterIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    s = Semester(**data.model_dump())
    db.add(s)
    _commit(db, "semester")
    return {"id": s.id, **data.model_dump()}


@router.delete("/semesters/{item_id}")
def delete_semester(item_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    db.delete(db.get(Semester, item_id) or _404("Semester"))
    _commit(db, "semester")
    return {"ok": True}


# ---------------------------------------------------------------- subjects
def subject_dict(s: Subject, db: Session | None = None) -> dict:
    d = {"id": s.id, "code": s.code, "name": s.name, "semester_id": s.semester_id,
         "semester": s.semester.name if s.semester else None, "department_id": s.department_id,
         "department": s.department.name if s.department else None, "programme_id": s.programme_id,
         "programme": s.programme.name if s.programme else None, "credits": s.credits,
         "unit_count": len(s.units), "co_count": len(s.course_outcomes)}
    if db is not None:
        d["question_count"] = db.query(Question).filter(Question.subject_id == s.id).count()
    return d


@router.get("/subjects")
def list_subjects(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(Subject)
    if user.role != "admin" and user.department_id:
        q = q.filter(Subject.department_id == user.department_id)
    return [subject_dict(s, db) for s in q.order_by(Subject.code)]


@router.get("/subjects/{subject_id}")
def get_subject(subject_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = ensure_subject_access(user, db.get(Subject, subject_id))
    d = subject_dict(s, db)
    d["units"] = [{"id": u.id, "unit_no": u.unit_no, "title": u.title,
                   "topics": [{"id": t.id, "title": t.title} for t in u.topics]} for u in s.units]
    d["course_outcomes"] = [{"id": c.id, "co_code": c.co_code, "description": c.description}
                            for c in s.course_outcomes]
    return d


@router.post("/subjects", status_code=201)
def create_subject(data: SubjectIn, request: Request, db: Session = Depends(get_db),
                   admin: User = Depends(admin_only)):
    s = Subject(**data.model_dump())
    db.add(s)
    _commit(db, "subject code")
    log_action(db, admin.id, "create_subject", "subject", s.id, data.model_dump(), request)
    return subject_dict(s)


@router.put("/subjects/{subject_id}")
def update_subject(subject_id: int, data: SubjectIn, db: Session = Depends(get_db),
                   _: User = Depends(admin_only)):
    s = db.get(Subject, subject_id) or _404("Subject")
    for k, v in data.model_dump().items():
        setattr(s, k, v)
    _commit(db, "subject code")
    return subject_dict(s)


@router.delete("/subjects/{subject_id}")
def delete_subject(subject_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    s = db.get(Subject, subject_id) or _404("Subject")
    if db.query(Question).filter(Question.subject_id == s.id).count():
        raise HTTPException(409, "This subject has questions. Delete them first.")
    db.delete(s)
    _commit(db, "subject")
    return {"ok": True}


# ---------------------------------------------------------------- units & topics
@router.post("/subjects/{subject_id}/units", status_code=201)
def add_unit(subject_id: int, data: UnitIn, db: Session = Depends(get_db), user: User = Depends(editors)):
    ensure_subject_access(user, db.get(Subject, subject_id))
    u = Unit(subject_id=subject_id, **data.model_dump())
    db.add(u)
    _commit(db, "unit number")
    return {"id": u.id, "unit_no": u.unit_no, "title": u.title, "topics": []}


@router.put("/units/{unit_id}")
def update_unit(unit_id: int, data: UnitIn, db: Session = Depends(get_db), user: User = Depends(editors)):
    u = db.get(Unit, unit_id) or _404("Unit")
    ensure_subject_access(user, db.get(Subject, u.subject_id))
    u.unit_no, u.title = data.unit_no, data.title
    _commit(db, "unit number")
    return {"id": u.id, "unit_no": u.unit_no, "title": u.title}


@router.delete("/units/{unit_id}")
def delete_unit(unit_id: int, db: Session = Depends(get_db), user: User = Depends(editors)):
    u = db.get(Unit, unit_id) or _404("Unit")
    ensure_subject_access(user, db.get(Subject, u.subject_id))
    if db.query(Question).filter(Question.unit_id == u.id).count():
        raise HTTPException(409, "Questions are linked to this unit. Move or delete them first.")
    db.delete(u)
    _commit(db, "unit")
    return {"ok": True}


@router.post("/units/{unit_id}/topics", status_code=201)
def add_topic(unit_id: int, data: TopicIn, db: Session = Depends(get_db), user: User = Depends(editors)):
    u = db.get(Unit, unit_id) or _404("Unit")
    ensure_subject_access(user, db.get(Subject, u.subject_id))
    t = Topic(unit_id=unit_id, title=data.title)
    db.add(t)
    _commit(db, "topic")
    return {"id": t.id, "title": t.title}


@router.put("/topics/{topic_id}")
def update_topic(topic_id: int, data: TopicIn, db: Session = Depends(get_db), user: User = Depends(editors)):
    t = db.get(Topic, topic_id) or _404("Topic")
    ensure_subject_access(user, db.get(Subject, t.unit.subject_id))
    t.title = data.title
    _commit(db, "topic")
    return {"id": t.id, "title": t.title}


@router.delete("/topics/{topic_id}")
def delete_topic(topic_id: int, db: Session = Depends(get_db), user: User = Depends(editors)):
    t = db.get(Topic, topic_id) or _404("Topic")
    ensure_subject_access(user, db.get(Subject, t.unit.subject_id))
    db.query(Question).filter(Question.topic_id == t.id).update({Question.topic_id: None})
    db.delete(t)
    _commit(db, "topic")
    return {"ok": True}


# ---------------------------------------------------------------- course outcomes
@router.get("/subjects/{subject_id}/cos")
def list_cos(subject_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = ensure_subject_access(user, db.get(Subject, subject_id))
    return [{"id": c.id, "co_code": c.co_code, "description": c.description} for c in s.course_outcomes]


@router.post("/subjects/{subject_id}/cos", status_code=201)
def add_co(subject_id: int, data: COIn, db: Session = Depends(get_db), user: User = Depends(editors)):
    ensure_subject_access(user, db.get(Subject, subject_id))
    c = CourseOutcome(subject_id=subject_id, **data.model_dump())
    db.add(c)
    _commit(db, "CO code")
    return {"id": c.id, **data.model_dump()}


@router.put("/cos/{co_id}")
def update_co(co_id: int, data: COIn, db: Session = Depends(get_db), user: User = Depends(editors)):
    c = db.get(CourseOutcome, co_id) or _404("CO")
    ensure_subject_access(user, db.get(Subject, c.subject_id))
    c.co_code, c.description = data.co_code, data.description
    _commit(db, "CO code")
    return {"id": c.id, **data.model_dump()}


@router.delete("/cos/{co_id}")
def delete_co(co_id: int, db: Session = Depends(get_db), user: User = Depends(editors)):
    c = db.get(CourseOutcome, co_id) or _404("CO")
    ensure_subject_access(user, db.get(Subject, c.subject_id))
    if db.query(Question).filter(Question.co_id == c.id).count():
        raise HTTPException(409, "Questions are mapped to this CO. Re-map them first.")
    db.delete(c)
    _commit(db, "CO")
    return {"ok": True}


# ---------------------------------------------------------------- programme outcomes
@router.get("/programmes/{programme_id}/pos")
def list_pos(programme_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.query(ProgrammeOutcome).filter(ProgrammeOutcome.programme_id == programme_id).all()
    rows.sort(key=lambda p: (p.po_code.startswith("PSO"), int("".join(ch for ch in p.po_code if ch.isdigit()))))
    return [{"id": p.id, "po_code": p.po_code, "description": p.description} for p in rows]


@router.post("/programmes/{programme_id}/pos", status_code=201)
def add_po(programme_id: int, data: POIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    p = ProgrammeOutcome(programme_id=programme_id, **data.model_dump())
    db.add(p)
    _commit(db, "PO code")
    return {"id": p.id, **data.model_dump()}


@router.put("/pos/{po_id}")
def update_po(po_id: int, data: POIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    p = db.get(ProgrammeOutcome, po_id) or _404("PO")
    p.po_code, p.description = data.po_code, data.description
    _commit(db, "PO code")
    return {"id": p.id, **data.model_dump()}


@router.delete("/pos/{po_id}")
def delete_po(po_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    db.delete(db.get(ProgrammeOutcome, po_id) or _404("PO"))
    _commit(db, "PO")
    return {"ok": True}


# ---------------------------------------------------------------- CO-PO matrix
@router.get("/subjects/{subject_id}/matrix")
def get_matrix(subject_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = ensure_subject_access(user, db.get(Subject, subject_id))
    cos = s.course_outcomes
    pos = list_pos(s.programme_id, db, user)
    cells = db.query(CoPoMatrix).filter(CoPoMatrix.co_id.in_([c.id for c in cos])).all() if cos else []
    return {"cos": [{"id": c.id, "co_code": c.co_code, "description": c.description} for c in cos],
            "pos": pos, "cells": [{"co_id": c.co_id, "po_id": c.po_id, "strength": c.strength} for c in cells]}


@router.put("/subjects/{subject_id}/matrix")
def save_matrix(subject_id: int, data: MatrixIn, request: Request, db: Session = Depends(get_db),
                user: User = Depends(editors)):
    s = ensure_subject_access(user, db.get(Subject, subject_id))
    co_ids = {c.id for c in s.course_outcomes}
    po_ids = {p.id for p in db.query(ProgrammeOutcome).filter(ProgrammeOutcome.programme_id == s.programme_id)}
    db.query(CoPoMatrix).filter(CoPoMatrix.co_id.in_(co_ids)).delete(synchronize_session=False)
    for cell in data.cells:
        if cell.strength and cell.co_id in co_ids and cell.po_id in po_ids:
            db.add(CoPoMatrix(co_id=cell.co_id, po_id=cell.po_id, strength=cell.strength))
    db.commit()
    log_action(db, user.id, "update_copo_matrix", "subject", s.id, {"cells": len(data.cells)}, request)
    return get_matrix(subject_id, db, user)


# ---------------------------------------------------------------- exam templates (blueprints)
def template_dict(t: ExamTemplate) -> dict:
    rules = t.rules or {}
    return {"id": t.id, "name": t.name, "subject_id": t.subject_id, "total_marks": t.total_marks,
            "duration_minutes": t.duration_minutes, "instructions": t.instructions, "sections": t.sections,
            "required_units": rules.get("required_units", []), "difficulty_mix": rules.get("difficulty_mix", {}),
            "bloom_mix": rules.get("bloom_mix", {}), "require_all_cos": rules.get("require_all_cos", False),
            "computed_total": section_totals(t.sections)}


def _template_payload(data: TemplateIn) -> dict:
    sections = [s.model_dump() for s in data.sections]
    names = [s["name"] for s in sections]
    if len(names) != len(set(names)):
        raise HTTPException(422, "Section names must be unique")
    for s in sections:
        s["attempt"] = s["attempt"] or s["count"]
    if section_totals(sections) != data.total_marks:
        raise HTTPException(422, f"Sections add up to {section_totals(sections)} marks but total marks is "
                                 f"{data.total_marks}")
    for mix_name in ("difficulty_mix", "bloom_mix"):
        mix = getattr(data, mix_name)
        if mix and abs(sum(mix.values()) - 100) > 0.5:
            raise HTTPException(422, f"{mix_name.replace('_', ' ').title()} must add up to 100%")
    return {"name": data.name, "subject_id": data.subject_id, "total_marks": data.total_marks,
            "duration_minutes": data.duration_minutes, "instructions": data.instructions, "sections": sections,
            "rules": {"required_units": data.required_units, "difficulty_mix": data.difficulty_mix,
                      "bloom_mix": data.bloom_mix, "require_all_cos": data.require_all_cos}}


@router.get("/templates")
def list_templates(subject_id: int | None = None, db: Session = Depends(get_db), _: User = Depends(staff)):
    q = db.query(ExamTemplate)
    if subject_id:
        q = q.filter((ExamTemplate.subject_id == subject_id) | (ExamTemplate.subject_id.is_(None)))
    return [template_dict(t) for t in q.order_by(ExamTemplate.name)]


@router.post("/templates", status_code=201)
def create_template(data: TemplateIn, request: Request, db: Session = Depends(get_db),
                    admin: User = Depends(admin_only)):
    t = ExamTemplate(**_template_payload(data))
    db.add(t)
    db.commit()
    log_action(db, admin.id, "create_template", "template", t.id, {"name": t.name}, request)
    return template_dict(t)


@router.put("/templates/{template_id}")
def update_template(template_id: int, data: TemplateIn, db: Session = Depends(get_db),
                    _: User = Depends(admin_only)):
    t = db.get(ExamTemplate, template_id) or _404("Template")
    for k, v in _template_payload(data).items():
        setattr(t, k, v)
    db.commit()
    return template_dict(t)


@router.delete("/templates/{template_id}")
def delete_template(template_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    t = db.get(ExamTemplate, template_id) or _404("Template")
    from ..models import QuestionPaper
    used = db.query(QuestionPaper).filter(QuestionPaper.template_id == t.id).all()
    if used:
        names = ", ".join(f"{p.exam_name} (Set {p.set_label})" for p in used[:5]) + (" ..." if len(used) > 5 else "")
        raise HTTPException(409, f"This blueprint is used by {len(used)} question paper(s): {names}. "
                                 "Delete those papers first (Question papers page), then delete the blueprint.")
    db.delete(t)
    _commit(db, "template")
    return {"ok": True}


# ---------------------------------------------------------------- settings
@router.get("/settings")
def get_settings(db: Session = Depends(get_db), _: User = Depends(staff)):
    values = settings_service.get_all(db)
    return [{"key": k, "value": values[k], "description": settings_service.DESCRIPTIONS.get(k, "")}
            for k in settings_service.DEFAULTS]


@router.put("/settings")
def put_settings(data: SettingsIn, request: Request, db: Session = Depends(get_db),
                 admin: User = Depends(admin_only)):
    settings_service.update(db, data.values)
    log_action(db, admin.id, "update_settings", "settings", None, data.values, request)
    return get_settings(db, admin)


def _404(what: str):
    raise HTTPException(404, f"{what} not found")
