"""New features: notifications, previous-paper imports, exam timetables and student badges."""
from ..odm import Document, Field, relationship
from ..utils.time import utcnow


class Notification(Document):
    """A bell-icon alert for one user (paper to review, paper approved, test scheduled ...)."""
    __collection__ = "notifications"
    __indexes__ = [(["user_id", "read", "-created_at"], {})]

    id = Field(pk=True)
    user_id = Field(fk="users.id", ondelete="CASCADE")
    kind = Field("info")              # review / approved / rejected / test / results / import / info
    title = Field()
    body = Field()
    link = Field()                    # page in the app, e.g. /papers/12
    read = Field(False)
    created_at = Field(utcnow)


class PaperImport(Document):
    """A previous-year question paper (PDF / photo / text) read by AI and split into questions."""
    __collection__ = "paper_imports"

    id = Field(pk=True)
    subject_id = Field(fk="subjects.id", ondelete="CASCADE")
    title = Field()
    original_name = Field()
    file_path = Field()
    extracted_text = Field()
    questions = Field(list)           # [{text, type, marks, unit_no, co_code, bloom_level, difficulty, ...}]
    status = Field("extracted")       # extracted / saved
    saved_count = Field(0)
    created_by = Field(fk="users.id", ondelete="SET NULL")
    created_at = Field(utcnow)

    subject = relationship("Subject", local="subject_id")


class ExamTimetable(Document):
    """Semester exam timetable with hall seating plans."""
    __collection__ = "exam_timetables"

    id = Field(pk=True)
    title = Field()
    exam_name = Field()
    department_id = Field(fk="departments.id")
    start_date = Field()              # "2026-12-15"
    slots = Field(list)               # [{"date": "...", "session": "FN", "start": "10:00", "end": "13:00",
                                      #   "subject_id": 1, "subject_code": "...", "subject_name": "...", "semester": 3}]
    halls = Field(list)               # [{"name": "Hall 1", "rows": 5, "cols": 6}]
    seating = Field(dict)             # {"<date>|<session>": [{"hall": "Hall 1", "seats": [[...], ...]}]}
    status = Field("draft")           # draft / published
    created_by = Field(fk="users.id", ondelete="SET NULL")
    created_at = Field(utcnow)


class Badge(Document):
    """An achievement badge earned by a student (practice streaks, top scores, CO mastery ...)."""
    __collection__ = "badges"
    __indexes__ = [(["student_id", "code"], {"unique": True})]

    id = Field(pk=True)
    student_id = Field(fk="users.id", ondelete="CASCADE")
    code = Field()
    title = Field()
    description = Field()
    icon = Field()
    earned_at = Field(utcnow)

    student = relationship("User", local="student_id")
