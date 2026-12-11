"""Question bank and answer keys."""
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from ..utils.time import utcnow

QUESTION_TYPES = ("mcq", "short", "long", "fill")
DIFFICULTIES = ("Easy", "Medium", "Hard")
BLOOM_LEVELS = ("Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create")


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), index=True)
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("units.id"), nullable=True, index=True)
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id"), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(String(10))                 # mcq / short / long / fill
    options: Mapped[list | None] = mapped_column(JSON, nullable=True)   # MCQ options (list of str)
    correct_option: Mapped[int | None] = mapped_column(Integer, nullable=True)  # index in options
    marks: Mapped[int] = mapped_column(Integer)
    difficulty: Mapped[str] = mapped_column(String(10), default="Medium")
    bloom_level: Mapped[str] = mapped_column(String(12), default="Understand")
    co_id: Mapped[int | None] = mapped_column(ForeignKey("course_outcomes.id"), nullable=True)
    source: Mapped[str] = mapped_column(String(10), default="manual")  # AI / manual / import
    status: Mapped[str] = mapped_column(String(10), default="draft")   # draft / approved
    embedding: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # {"m": model, "v": [...]}
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    unit = relationship("Unit")
    topic = relationship("Topic")
    co = relationship("CourseOutcome")
    answer_key = relationship("AnswerKey", uselist=False, back_populates="question",
                              cascade="all, delete-orphan")


class AnswerKey(Base):
    __tablename__ = "answer_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), unique=True)
    model_answer: Mapped[str] = mapped_column(Text)
    marking_points: Mapped[list] = mapped_column(JSON)  # [{"point": "...", "marks": 1}]
    status: Mapped[str] = mapped_column(String(10), default="draft")  # draft / approved
    source: Mapped[str] = mapped_column(String(10), default="manual")
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    question = relationship("Question", back_populates="answer_key")
