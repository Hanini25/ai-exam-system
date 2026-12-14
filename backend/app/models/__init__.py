"""Every MongoDB collection of the system as a Python class (see app/odm.py)."""
from .academic import (CoPoMatrix, CourseOutcome, Department, ExamTemplate, Programme,  # noqa: F401
                       ProgrammeOutcome, Semester, Subject, SyllabusVersion, Topic, Unit)
from .assessment import PracticePaper, ScriptCheck, StudentAnswer, Test, TestAttempt  # noqa: F401
from .extras import Badge, ExamTimetable, Notification, PaperImport  # noqa: F401
from .papers import ExportedFile, PaperQuestion, PaperVersion, QuestionPaper, ReviewComment  # noqa: F401
from .questions import AnswerKey, Question  # noqa: F401
from .system import AuditLog, FileBlob, Setting, User  # noqa: F401
