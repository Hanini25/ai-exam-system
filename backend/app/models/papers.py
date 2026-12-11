"""Question papers, versions, review comments and exported documents."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from ..utils.time import utcnow

PAPER_STATUSES = ("draft", "under_review", "approved", "rejected")


class QuestionPaper(Base):
    __tablename__ = "question_papers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), index=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("exam_templates.id"))
    exam_name: Mapped[str] = mapped_column(String(160))
    exam_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    set_label: Mapped[str] = mapped_column(String(2), default="A")
    group_code: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)  # links Sets A-D
    status: Mapped[str] = mapped_column(String(15), default="draft", index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    validation_override: Mapped[str | None] = mapped_column(Text, nullable=True)
    released: Mapped[bool] = mapped_column(Boolean, default=False)  # visible to students as past paper
    qr_token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    subject = relationship("Subject")
    template = relationship("ExamTemplate")
    creator = relationship("User", foreign_keys=[created_by])
    approver = relationship("User", foreign_keys=[approved_by])
    items = relationship("PaperQuestion", order_by="PaperQuestion.position",
                         cascade="all, delete-orphan")


class PaperQuestion(Base):
    __tablename__ = "paper_questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("question_papers.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"))
    section: Mapped[str] = mapped_column(String(40))
    question_no: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer)
    marks: Mapped[int] = mapped_column(Integer)

    question = relationship("Question")


class PaperVersion(Base):
    __tablename__ = "paper_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("question_papers.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict] = mapped_column(JSON)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    changed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user = relationship("User")


class ReviewComment(Base):
    __tablename__ = "review_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("question_papers.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    comment: Mapped[str] = mapped_column(Text)
    action: Mapped[str | None] = mapped_column(String(20), nullable=True)  # comment/approve/reject/submit
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user = relationship("User")


class ExportedFile(Base):
    __tablename__ = "exported_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    paper_id: Mapped[int | None] = mapped_column(ForeignKey("question_papers.id", ondelete="SET NULL"),
                                                 nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(20))   # paper / answer_key / copo_report / attainment
    fmt: Mapped[str] = mapped_column(String(5))     # pdf / docx
    file_name: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(400))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    paper = relationship("QuestionPaper")
    creator = relationship("User")
