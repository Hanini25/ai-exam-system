"""Institutional academic configuration: departments, subjects, syllabus, COs, POs, templates."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from ..utils.time import utcnow


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)


class Programme(Base):
    __tablename__ = "programmes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    code: Mapped[str] = mapped_column(String(30), unique=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))

    department = relationship("Department")


class Semester(Base):
    __tablename__ = "semesters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    number: Mapped[int] = mapped_column(Integer, unique=True)
    name: Mapped[str] = mapped_column(String(40))


class Subject(Base):
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id"))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    programme_id: Mapped[int] = mapped_column(ForeignKey("programmes.id"))
    credits: Mapped[int] = mapped_column(Integer, default=3)

    semester = relationship("Semester")
    department = relationship("Department")
    programme = relationship("Programme")
    units = relationship("Unit", order_by="Unit.unit_no", cascade="all, delete-orphan")
    course_outcomes = relationship("CourseOutcome", order_by="CourseOutcome.co_code",
                                   cascade="all, delete-orphan")


class SyllabusVersion(Base):
    __tablename__ = "syllabus_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), index=True)
    version: Mapped[str] = mapped_column(String(30))
    regulation: Mapped[str | None] = mapped_column(String(60), nullable=True)
    file_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    original_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Unit(Base):
    __tablename__ = "units"
    __table_args__ = (UniqueConstraint("subject_id", "unit_no"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), index=True)
    unit_no: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))

    topics = relationship("Topic", order_by="Topic.id", cascade="all, delete-orphan",
                          back_populates="unit")


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("units.id"), index=True)
    title: Mapped[str] = mapped_column(String(255))

    unit = relationship("Unit", back_populates="topics")


class CourseOutcome(Base):
    __tablename__ = "course_outcomes"
    __table_args__ = (UniqueConstraint("subject_id", "co_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), index=True)
    co_code: Mapped[str] = mapped_column(String(10))
    description: Mapped[str] = mapped_column(Text)


class ProgrammeOutcome(Base):
    __tablename__ = "programme_outcomes"
    __table_args__ = (UniqueConstraint("programme_id", "po_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    programme_id: Mapped[int] = mapped_column(ForeignKey("programmes.id"), index=True)
    po_code: Mapped[str] = mapped_column(String(10))
    description: Mapped[str] = mapped_column(Text)


class CoPoMatrix(Base):
    __tablename__ = "co_po_matrix"
    __table_args__ = (UniqueConstraint("co_id", "po_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    co_id: Mapped[int] = mapped_column(ForeignKey("course_outcomes.id", ondelete="CASCADE"))
    po_id: Mapped[int] = mapped_column(ForeignKey("programme_outcomes.id", ondelete="CASCADE"))
    strength: Mapped[int] = mapped_column(Integer)  # 1 = low, 2 = medium, 3 = high


class ExamTemplate(Base):
    """Examination blueprint.

    sections (JSON list), e.g.
      [{"name": "PART A", "type": "mcq", "count": 10, "attempt": 10, "marks": 1,
        "instruction": "Answer all questions"}]
    rules (JSON), e.g.
      {"required_units": [1,2,3,4,5], "difficulty_mix": {"Easy": 40, "Medium": 40, "Hard": 20},
       "bloom_mix": {"Remember": 20, ...}, "require_all_cos": true}
    """
    __tablename__ = "exam_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id"), nullable=True)
    total_marks: Mapped[int] = mapped_column(Integer)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    sections: Mapped[list] = mapped_column(JSON)
    rules: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
