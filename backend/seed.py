"""Create the database, all tables and realistic demo data.

Usage (from the backend folder):
    python seed.py          # asks for confirmation, then RESETS all tables
    python seed.py --yes    # no confirmation

Demo logins are printed at the end.
"""
import random
import sys
from datetime import timedelta

from app.auth.security import hash_password
from app.database import SessionLocal, database, ensure_indexes, sync_counters
from app.models import (AnswerKey, CoPoMatrix, CourseOutcome, Department, ExamTemplate, PaperQuestion,
                        PaperVersion, Programme, ProgrammeOutcome, Question, QuestionPaper, ReviewComment,
                        Semester, StudentAnswer, Subject, Test, TestAttempt, Topic, Unit, User)
from app.services import paper_service, qr_service
from app.utils.time import utcnow
from seed_data import ABILITY, COS, MATRIX, POS, Q, STUDENTS, UNITS


def reset_database():
    """Drops every collection of the MongoDB database, then creates the indexes again."""
    mdb = database()
    for name in mdb.list_collection_names():
        mdb.drop_collection(name)
    ensure_indexes()


def main(force: bool = False):
    if not force and "--yes" not in sys.argv:
        ok = input("This will DELETE all existing data and load demo data. Continue? (yes/no): ")
        if ok.strip().lower() not in ("y", "yes"):
            print("Cancelled.")
            return
    random.seed(42)
    reset_database()
    db = SessionLocal()

    # ---------------- academic structure
    ce = Department(name="Computer Engineering", code="CE")
    ece = Department(name="Electronics and Communication Engineering", code="ECE")
    db.add_all([ce, ece])
    db.flush()
    prog = Programme(name="Diploma in Computer Engineering", code="DCE", department_id=ce.id)
    db.add(prog)
    sems = [Semester(number=i, name=f"Semester {['I', 'II', 'III', 'IV', 'V', 'VI'][i - 1]}") for i in range(1, 7)]
    db.add_all(sems)
    db.flush()

    # ---------------- users
    pw = {r: hash_password(p) for r, p in
          (("admin", "Admin@123"), ("faculty", "Faculty@123"), ("reviewer", "Reviewer@123"), ("student", "Student@123"))}
    admin = User(name="System Administrator", email="admin@ptlee.edu.in", password_hash=pw["admin"], role="admin",
                 department_id=ce.id)
    fac1 = User(name="R. Lakshmi", email="faculty1@ptlee.edu.in", password_hash=pw["faculty"], role="faculty",
                department_id=ce.id)
    fac2 = User(name="K. Senthil", email="faculty2@ptlee.edu.in", password_hash=pw["faculty"], role="faculty",
                department_id=ce.id)
    hod = User(name="S. Ramesh (HOD)", email="hod@ptlee.edu.in", password_hash=pw["reviewer"], role="reviewer",
               department_id=ce.id)
    db.add_all([admin, fac1, fac2, hod])
    students = []
    for i, (name, reg) in enumerate(STUDENTS, 1):
        s = User(name=name, email=f"student{i}@ptlee.edu.in", password_hash=pw["student"], role="student",
                 department_id=ce.id, register_no=reg, semester_id=sems[3].id)
        students.append(s)
    db.add_all(students)
    db.flush()

    # ---------------- subject, units, topics, COs, POs, matrix
    subj = Subject(code="1052234440", name="Python Programming", semester_id=sems[3].id, department_id=ce.id,
                   programme_id=prog.id, credits=4)
    db.add(subj)
    db.flush()
    units, topics = {}, {}
    for no, title, tlist in UNITS:
        u = Unit(subject_id=subj.id, unit_no=no, title=title)
        db.add(u)
        db.flush()
        units[no] = u
        for t in tlist:
            tp = Topic(unit_id=u.id, title=t)
            db.add(tp)
            db.flush()
            topics[(no, t)] = tp
    cos = {}
    for code, desc in COS:
        c = CourseOutcome(subject_id=subj.id, co_code=code, description=desc)
        db.add(c)
        db.flush()
        cos[code] = c
    pos = {}
    for code, desc in POS:
        p = ProgrammeOutcome(programme_id=prog.id, po_code=code, description=desc)
        db.add(p)
        db.flush()
        pos[code] = p
    for co, row in MATRIX.items():
        for po, strength in row.items():
            db.add(CoPoMatrix(co_id=cos[co].id, po_id=pos[po].id, strength=strength))

    # ---------------- templates (blueprints)
    unit_test = ExamTemplate(
        name="Internal Assessment Test (50 marks)", subject_id=None, total_marks=50, duration_minutes=120,
        instructions="Answer the questions as directed. Draw neat diagrams and write programs wherever necessary.",
        sections=[
            {"name": "PART A", "type": "mcq", "count": 10, "attempt": 10, "marks": 1,
             "instruction": "Answer all questions. Choose the correct answer"},
            {"name": "PART B", "type": "short", "count": 5, "attempt": 5, "marks": 2,
             "instruction": "Answer all questions"},
            {"name": "PART C", "type": "long", "count": 5, "attempt": 3, "marks": 10,
             "instruction": "Answer any THREE questions"},
        ],
        rules={"required_units": [1, 2, 3, 4, 5], "difficulty_mix": {"Easy": 30, "Medium": 50, "Hard": 20},
               "bloom_mix": {}, "require_all_cos": True})
    quiz = ExamTemplate(
        name="Unit Test / Online Quiz (25 marks)", subject_id=None, total_marks=25, duration_minutes=60,
        instructions="Answer all questions in Parts A and B and any ONE question in Part C.",
        sections=[
            {"name": "PART A", "type": "mcq", "count": 5, "attempt": 5, "marks": 1, "instruction": "Answer all questions"},
            {"name": "PART B", "type": "short", "count": 5, "attempt": 5, "marks": 2, "instruction": "Answer all questions"},
            {"name": "PART C", "type": "long", "count": 2, "attempt": 1, "marks": 10,
             "instruction": "Answer any ONE question"},
        ],
        rules={"required_units": [], "difficulty_mix": {"Easy": 40, "Medium": 40, "Hard": 20}, "bloom_mix": {},
               "require_all_cos": False})
    # the college's Internal Assessment format (DOTE model question paper): 20x1 + any 5 of 8 x2 + any 3 of 5 x10 = 60
    college_ia = ExamTemplate(
        name="Internal Assessment Test (60 marks)", subject_id=None, total_marks=60, duration_minutes=120,
        instructions=None,
        sections=[
            {"name": "PART A", "type": "mcq", "count": 20, "attempt": 20, "marks": 1, "instruction": "Answer all questions"},
            {"name": "PART B", "type": "short", "count": 8, "attempt": 5, "marks": 2,
             "instruction": "Answer any 5 questions"},
            {"name": "PART C", "type": "long", "count": 5, "attempt": 3, "marks": 10,
             "instruction": "Answer any 3 questions"},
        ],
        rules={"required_units": [1, 2, 3, 4, 5], "difficulty_mix": {"Easy": 30, "Medium": 50, "Hard": 20},
               "bloom_mix": {}, "require_all_cos": True})
    db.add_all([unit_test, quiz, college_ia])
    db.flush()

    # ---------------- question bank (40 questions, all approved with answer keys)
    bank = []
    for (unit_no, topic, qtype, marks, diff, bloom, qtext, options, correct, model, points) in Q:
        q = Question(subject_id=subj.id, unit_id=units[unit_no].id, topic_id=topics[(unit_no, topic)].id,
                     text=qtext, type=qtype, options=options, correct_option=correct, marks=marks, difficulty=diff,
                     bloom_level=bloom, co_id=cos[f"CO{unit_no}"].id, source="manual", status="approved",
                     created_by=fac1.id)
        db.add(q)
        db.flush()
        if qtype == "mcq":
            model = f"({'abcd'[correct]}) {options[correct]}"
            points = [("Correct option", marks)]
        db.add(AnswerKey(question_id=q.id, model_answer=model,
                         marking_points=[{"point": p, "marks": m} for p, m in points],
                         status="approved", source="manual", updated_by=fac1.id))
        bank.append(q)
    db.flush()

    def pick(qtype, unit_no, n=1, skip=()):
        out = [q for q in bank if q.type == qtype and units[unit_no].id == q.unit_id and q.id not in skip]
        return out[:n]

    # ---------------- Paper 1: approved + released quiz used for the completed online test
    used = set()
    p1_questions = {"PART A": [pick("mcq", u)[0] for u in range(1, 6)],
                    "PART B": [pick("short", u)[0] for u in range(1, 6)],
                    "PART C": [pick("long", 2)[0], pick("long", 4)[0]]}
    now = utcnow()
    p1 = QuestionPaper(subject_id=subj.id, template_id=quiz.id, exam_name="Unit Test 1", set_label="A",
                       status="approved", version=1, created_by=fac1.id, approved_by=hod.id,
                       approved_at=now - timedelta(days=12), released=True, created_at=now - timedelta(days=15))
    db.add(p1)
    db.flush()
    pos_no = 0
    for sec, qs in p1_questions.items():
        for q in qs:
            pos_no += 1
            used.add(q.id)
            db.add(PaperQuestion(paper_id=p1.id, question_id=q.id, section=sec, question_no=pos_no,
                                 position=pos_no, marks=q.marks))
    db.flush()
    db.refresh(p1)
    p1.qr_token = qr_service.new_token()
    p1.content_hash = qr_service.content_hash(paper_service.paper_snapshot(p1))
    db.add(PaperVersion(paper_id=p1.id, version=1, snapshot=paper_service.paper_snapshot(p1), note="Approved",
                        changed_by=hod.id))
    db.add_all([ReviewComment(paper_id=p1.id, user_id=fac1.id, comment="Submitted for review", action="submit"),
                ReviewComment(paper_id=p1.id, user_id=hod.id, comment="Well balanced. Approved.", action="approve")])

    # ---------------- Paper 2: under review (for the reviewer demo), no overlap with paper 1
    p2 = QuestionPaper(subject_id=subj.id, template_id=unit_test.id, exam_name="Internal Assessment Test 1",
                       set_label="A", status="under_review", version=2, created_by=fac1.id,
                       created_at=now - timedelta(days=1))
    db.add(p2)
    db.flush()
    sections = {"PART A": [q for q in bank if q.type == "mcq" and q.id not in used][:10],
                "PART B": [q for q in bank if q.type == "short" and q.id not in used][:5],
                "PART C": [q for q in bank if q.type == "long" and q.id not in used][:5]}
    pos_no = 0
    for sec, qs in sections.items():
        for q in qs:
            pos_no += 1
            db.add(PaperQuestion(paper_id=p2.id, question_id=q.id, section=sec, question_no=pos_no,
                                 position=pos_no, marks=q.marks))
    db.flush()
    db.refresh(p2)
    snap = paper_service.paper_snapshot(p2)
    db.add(PaperVersion(paper_id=p2.id, version=1, snapshot=snap, note="Generated (AI share 0%)", changed_by=fac1.id))
    db.add(PaperVersion(paper_id=p2.id, version=2, snapshot=snap, note="Submitted for review", changed_by=fac1.id))
    db.add(ReviewComment(paper_id=p2.id, user_id=fac1.id, comment="Submitted for review", action="submit"))

    # ---------------- Online test from paper 1 with 10 evaluated attempts
    t1 = Test(title="Unit Test 1 (Online)", subject_id=subj.id, paper_id=p1.id,
              start_time=now - timedelta(days=10), end_time=now - timedelta(days=10) + timedelta(hours=2),
              duration_minutes=60, is_practice=False, randomise=True, published=True, results_released=True,
              created_by=fac1.id, created_at=now - timedelta(days=11))
    db.add(t1)
    db.flush()
    qids = [it.question_id for it in p1.items]
    qmap = {q.id: q for q in bank}
    for s, ability in zip(students, ABILITY):
        started = t1.start_time + timedelta(minutes=random.randint(0, 5))
        order = qids[:]
        random.shuffle(order)
        a = TestAttempt(test_id=t1.id, student_id=s.id, started_at=started, deadline=started + timedelta(minutes=60),
                        submitted_at=started + timedelta(minutes=random.randint(35, 59)), question_order=order,
                        option_orders={}, status="evaluated")
        db.add(a)
        db.flush()
        long_choice = random.choice([q for q in p1_questions["PART C"]]).id
        total = 0.0
        for qid in order:
            q = qmap[qid]
            ans = StudentAnswer(attempt_id=a.id, question_id=qid, verified_by=fac1.id,
                                verified_at=a.submitted_at + timedelta(days=1))
            if q.type == "mcq":
                correct = random.random() < ability + 0.05
                ans.selected_option = q.correct_option if correct else (q.correct_option + 1) % len(q.options)
                ans.final_marks = float(q.marks) if correct else 0.0
            elif q.type == "long" and qid != long_choice:
                ans.final_marks = None  # "answer any ONE": the other long question is not attempted
                ans.verified_by = ans.verified_at = None
                continue
            else:
                ratio = max(0.0, min(1.0, random.gauss(ability, 0.15)))
                words = q.answer_key.model_answer.split()
                ans.answer_text = " ".join(words[:max(3, int(len(words) * ratio))])
                final = round(ratio * q.marks * 2) / 2
                ai_mark = max(0.0, min(q.marks, final + random.choice([-0.5, 0, 0, 0.5])))
                pts = q.answer_key.marking_points
                ans.ai_suggested_marks = ai_mark
                ans.ai_justification = {
                    "points": [{"point": p["point"], "awarded": round(p["marks"] * ratio * 2) / 2, "max": p["marks"],
                                "reason": "Covers the expected idea" if ratio > 0.5 else "Partially covered"}
                               for p in pts],
                    "total": ai_mark, "feedback": "Good attempt." if ratio > 0.6 else "Revise this topic."}
                ans.final_marks = final
                ans.faculty_remark = None if final == ai_mark else "Adjusted after review"
            total += ans.final_marks or 0
            db.add(ans)
        a.total_marks = total

    # ---------------- practice test + an upcoming scheduled test
    db.add(Test(title="Practice: Data Structures (MCQ)", subject_id=subj.id, paper_id=None,
                question_ids=[q.id for q in bank if q.type == "mcq" and q.unit_id == units[3].id],
                duration_minutes=15, is_practice=True, randomise=True, published=True, results_released=True,
                created_by=fac2.id))
    db.commit()
    from add_subjects import add_all
    add_all(db)  # every Computer Engineering subject (DOTE R2023)
    db.close()
    sync_counters()

    print("\nDatabase created and demo data loaded.\n")
    print("Demo logins (change these passwords after the demo!):")
    print("  Admin     admin@ptlee.edu.in      Admin@123")
    print("  Faculty   faculty1@ptlee.edu.in   Faculty@123   (also faculty2@ptlee.edu.in)")
    print("  Reviewer  hod@ptlee.edu.in        Reviewer@123")
    print("  Student   student1@ptlee.edu.in   Student@123   (student1 ... student10)")


if __name__ == "__main__":
    main()
