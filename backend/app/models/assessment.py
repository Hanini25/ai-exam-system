"""Online tests, attempts and student answers."""
from ..odm import Document, Field, relationship
from ..utils.time import utcnow


class Test(Document):
    __collection__ = "tests"

    id = Field(pk=True)
    title = Field()
    subject_id = Field(fk="subjects.id")
    paper_id = Field(fk="question_papers.id")
    question_ids = Field()            # used when built from a pool
    start_time = Field()
    end_time = Field()
    duration_minutes = Field(60)
    is_practice = Field(False)
    randomise = Field(True)
    published = Field(True)
    results_released = Field(False)
    created_by = Field(fk="users.id", ondelete="SET NULL")
    created_at = Field(utcnow)

    subject = relationship("Subject", local="subject_id")
    paper = relationship("QuestionPaper", local="paper_id")


class TestAttempt(Document):
    __collection__ = "test_attempts"
    __indexes__ = [(["test_id", "student_id"], {"unique": True})]

    id = Field(pk=True)
    test_id = Field(fk="tests.id", ondelete="CASCADE")
    student_id = Field(fk="users.id")
    started_at = Field(utcnow)
    deadline = Field()
    submitted_at = Field()
    auto_submitted = Field(False)
    question_order = Field(list)      # list of question ids
    option_orders = Field()           # {qid: [idx,...]}
    status = Field("in_progress")     # in_progress/submitted/evaluated
    total_marks = Field()

    test = relationship("Test", local="test_id")
    student = relationship("User", local="student_id")
    answers = relationship("StudentAnswer", fk="attempt_id", many=True, order_by="id", cascade=True)


class StudentAnswer(Document):
    __collection__ = "student_answers"
    __indexes__ = [(["attempt_id", "question_id"], {"unique": True})]

    id = Field(pk=True)
    attempt_id = Field(fk="test_attempts.id", ondelete="CASCADE")
    question_id = Field(fk="questions.id")
    answer_text = Field()
    selected_option = Field()
    ai_suggested_marks = Field()
    ai_justification = Field()
    final_marks = Field()
    verified_by = Field(fk="users.id", ondelete="SET NULL")
    verified_at = Field()
    faculty_remark = Field()

    question = relationship("Question", local="question_id")


class PracticePaper(Document):
    """A personal practice paper made by AI for one student (never used for real exams)."""
    __collection__ = "practice_papers"

    id = Field(pk=True)
    student_id = Field(fk="users.id", ondelete="CASCADE")
    subject_id = Field(fk="subjects.id")
    total_marks = Field()
    difficulty = Field("Mixed")
    unit_nos = Field()
    source = Field("AI")              # AI / Question bank
    questions = Field(list)           # incl. answers – never sent before submit
    answers = Field()
    results = Field()
    score = Field()
    status = Field("ready")           # ready / submitted
    time_minutes = Field(30)
    created_at = Field(utcnow)
    submitted_at = Field()

    subject = relationship("Subject", local="subject_id")


class ScriptCheck(Document):
    """A handwritten answer sheet (photos) checked with AI help and verified by faculty."""
    __collection__ = "script_checks"

    id = Field(pk=True)
    paper_id = Field(fk="question_papers.id")
    student_id = Field(fk="users.id", ondelete="SET NULL")
    register_no = Field()
    student_name = Field()
    images = Field(list)              # stored file names
    answers = Field()                 # {no: {...}}
    ai_total = Field()
    final_total = Field()
    status = Field("ai_checked")      # ai_checked/needs_typing/verified
    legibility = Field()
    notes = Field()
    created_by = Field(fk="users.id", ondelete="SET NULL")
    verified_by = Field(fk="users.id", ondelete="SET NULL")
    created_at = Field(utcnow)
    verified_at = Field()

    paper = relationship("QuestionPaper", local="paper_id")
    student = relationship("User", local="student_id")
    checker = relationship("User", local="verified_by")
