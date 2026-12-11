"""Online tests, attempts and student answers."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from ..utils.time import utcnow


class Test(Base):
    __tablename__ = "tests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), index=True)
    paper_id: Mapped[int | None] = mapped_column(ForeignKey("question_papers.id"), nullable=True)
    question_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)  # used when built from a pool
    start_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    end_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60)
    is_practice: Mapped[bool] = mapped_column(Boolean, default=False)
    randomise: Mapped[bool] = mapped_column(Boolean, default=True)
    published: Mapped[bool] = mapped_column(Boolean, default=True)
    results_released: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    subject = relationship("Subject")
    paper = relationship("QuestionPaper")


class TestAttempt(Base):
    __tablename__ = "test_attempts"
    __table_args__ = (UniqueConstraint("test_id", "student_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("tests.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    deadline: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    auto_submitted: Mapped[bool] = mapped_column(Boolean, default=False)
    question_order: Mapped[list] = mapped_column(JSON)            # list of question ids
    option_orders: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # {qid: [idx,...]}
    status: Mapped[str] = mapped_column(String(15), default="in_progress")  # in_progress/submitted/evaluated
    total_marks: Mapped[float | None] = mapped_column(Float, nullable=True)

    test = relationship("Test")
    student = relationship("User")
    answers = relationship("StudentAnswer", cascade="all, delete-orphan")


class StudentAnswer(Base):
    __tablename__ = "student_answers"
    __table_args__ = (UniqueConstraint("attempt_id", "question_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("test_attempts.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"))
    answer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    selected_option: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ai_suggested_marks: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_justification: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    final_marks: Mapped[float | None] = mapped_column(Float, nullable=True)
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    faculty_remark: Mapped[str | None] = mapped_column(Text, nullable=True)

    question = relationship("Question")


class PracticePaper(Base):
    """A personal practice paper made by AI for one student (never used for real exams)."""
    __tablename__ = "practice_papers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    total_marks: Mapped[int] = mapped_column(Integer)
    difficulty: Mapped[str] = mapped_column(String(10), default="Mixed")
    unit_nos: Mapped[list | None] = mapped_column(JSON, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="AI")  # AI / Question bank
    questions: Mapped[list] = mapped_column(JSON)   # incl. answers – never sent before submit
    answers: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    results: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="ready")  # ready / submitted
    time_minutes: Mapped[int] = mapped_column(Integer, default=30)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    subject = relationship("Subject")


class ScriptCheck(Base):
    """A handwritten answer sheet (photos) checked with AI help and verified by faculty."""
    __tablename__ = "script_checks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("question_papers.id"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    register_no: Mapped[str | None] = mapped_column(String(40), nullable=True)
    student_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    images: Mapped[list] = mapped_column(JSON, default=list)          # stored file names
    answers: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # {no: {...}}
    ai_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    final_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(15), default="ai_checked")  # ai_checked/needs_typing/verified
    legibility: Mapped[str | None] = mapped_column(String(10), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    paper = relationship("QuestionPaper")
    student = relationship("User", foreign_keys=[student_id])
    checker = relationship("User", foreign_keys=[verified_by])
