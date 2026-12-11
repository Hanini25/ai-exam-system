"""Add every Computer Engineering subject (DOTE R2023) to the database.

Safe to run any time: existing data is kept, subjects that already exist are skipped.
    python add_subjects.py
"""
from app.database import Base, SessionLocal, engine
from app.models import (CoPoMatrix, CourseOutcome, Department, Programme, ProgrammeOutcome, Semester, Subject,
                        Topic, Unit)
from seed_subjects import DEFAULT_MATRIX, PYTHON_OFFICIAL, S

ROMAN = ["I", "II", "III", "IV", "V", "VI"]


def add_all(db) -> int:
    dept = db.query(Department).filter(Department.code == "CE").first()
    prog = db.query(Programme).filter(Programme.code == "DCE").first()
    if not dept or not prog:
        raise SystemExit("Run seed.py first (Computer Engineering department / programme not found).")
    sems = {s.number: s for s in db.query(Semester)}
    for n in range(1, 7):
        if n not in sems:
            sems[n] = Semester(number=n, name=f"Semester {ROMAN[n - 1]}")
            db.add(sems[n])
    db.flush()
    pos = {p.po_code: p for p in db.query(ProgrammeOutcome).filter(ProgrammeOutcome.programme_id == prog.id)}

    # give the demo Python subject its official code and semester
    code, name, sem = PYTHON_OFFICIAL
    py = db.query(Subject).filter(Subject.code.in_(["PYP-301", code])).first()
    if py:
        py.code, py.name, py.semester_id = code, name, sems[sem].id

    added = 0
    for code, name, sem, units, cos in S:
        if db.query(Subject).filter(Subject.code == code).first():
            continue
        subj = Subject(code=code, name=name, semester_id=sems[sem].id, department_id=dept.id,
                       programme_id=prog.id, credits=4)
        db.add(subj)
        db.flush()
        for i, (title, topics) in enumerate(units, 1):
            u = Unit(subject_id=subj.id, unit_no=i, title=title)
            db.add(u)
            db.flush()
            for t in topics:
                db.add(Topic(unit_id=u.id, title=t))
        for i, desc in enumerate(cos, 1):
            co = CourseOutcome(subject_id=subj.id, co_code=f"CO{i}", description=desc)
            db.add(co)
            db.flush()
            for po_code, strength in DEFAULT_MATRIX[i].items():
                if po_code in pos:
                    db.add(CoPoMatrix(co_id=co.id, po_id=pos[po_code].id, strength=strength))
        added += 1
    db.commit()
    return added


if __name__ == "__main__":
    Base.metadata.create_all(engine)
    session = SessionLocal()
    try:
        n = add_all(session)
        print(f"Added {n} Computer Engineering subject(s). Total now: {session.query(Subject).count()}")
    finally:
        session.close()
