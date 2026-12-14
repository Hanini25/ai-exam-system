"""Institutional academic configuration: departments, subjects, syllabus, COs, POs, templates."""
from ..odm import Document, Field, relationship
from ..utils.time import utcnow


class Department(Document):
    __collection__ = "departments"

    id = Field(pk=True)
    name = Field(unique=True)
    code = Field(unique=True)


class Programme(Document):
    __collection__ = "programmes"

    id = Field(pk=True)
    name = Field()
    code = Field(unique=True)
    department_id = Field(fk="departments.id")

    department = relationship("Department", local="department_id")


class Semester(Document):
    __collection__ = "semesters"

    id = Field(pk=True)
    number = Field(unique=True)
    name = Field()


class Subject(Document):
    __collection__ = "subjects"

    id = Field(pk=True)
    code = Field(unique=True)
    name = Field()
    semester_id = Field(fk="semesters.id")
    department_id = Field(fk="departments.id")
    programme_id = Field(fk="programmes.id")
    credits = Field(3)

    semester = relationship("Semester", local="semester_id")
    department = relationship("Department", local="department_id")
    programme = relationship("Programme", local="programme_id")
    units = relationship("Unit", fk="subject_id", many=True, order_by="unit_no", cascade=True)
    course_outcomes = relationship("CourseOutcome", fk="subject_id", many=True, order_by="co_code", cascade=True)


class SyllabusVersion(Document):
    __collection__ = "syllabus_versions"

    id = Field(pk=True)
    subject_id = Field(fk="subjects.id", ondelete="CASCADE")
    version = Field()
    regulation = Field()
    file_path = Field()
    original_name = Field()
    extracted_text = Field()
    is_active = Field(True)
    uploaded_by = Field(fk="users.id", ondelete="SET NULL")
    uploaded_at = Field(utcnow)


class Unit(Document):
    __collection__ = "units"
    __indexes__ = [(["subject_id", "unit_no"], {"unique": True})]

    id = Field(pk=True)
    subject_id = Field(fk="subjects.id")
    unit_no = Field()
    title = Field()

    topics = relationship("Topic", fk="unit_id", many=True, order_by="id", cascade=True)


class Topic(Document):
    __collection__ = "topics"

    id = Field(pk=True)
    unit_id = Field(fk="units.id")
    title = Field()

    unit = relationship("Unit", local="unit_id")


class CourseOutcome(Document):
    __collection__ = "course_outcomes"
    __indexes__ = [(["subject_id", "co_code"], {"unique": True})]

    id = Field(pk=True)
    subject_id = Field(fk="subjects.id")
    co_code = Field()
    description = Field()


class ProgrammeOutcome(Document):
    __collection__ = "programme_outcomes"
    __indexes__ = [(["programme_id", "po_code"], {"unique": True})]

    id = Field(pk=True)
    programme_id = Field(fk="programmes.id")
    po_code = Field()
    description = Field()


class CoPoMatrix(Document):
    __collection__ = "co_po_matrix"
    __indexes__ = [(["co_id", "po_id"], {"unique": True})]

    id = Field(pk=True)
    co_id = Field(fk="course_outcomes.id", ondelete="CASCADE")
    po_id = Field(fk="programme_outcomes.id", ondelete="CASCADE")
    strength = Field()  # 1 = low, 2 = medium, 3 = high


class ExamTemplate(Document):
    """Examination blueprint.

    sections (list), e.g.
      [{"name": "PART A", "type": "mcq", "count": 10, "attempt": 10, "marks": 1,
        "instruction": "Answer all questions"}]
    rules (dict), e.g.
      {"required_units": [1,2,3,4,5], "difficulty_mix": {"Easy": 40, "Medium": 40, "Hard": 20},
       "bloom_mix": {"Remember": 20, ...}, "require_all_cos": true}
    """
    __collection__ = "exam_templates"

    id = Field(pk=True)
    name = Field()
    subject_id = Field(fk="subjects.id")
    total_marks = Field()
    duration_minutes = Field()
    instructions = Field()
    sections = Field(list)
    rules = Field(dict)
    created_at = Field(utcnow)
