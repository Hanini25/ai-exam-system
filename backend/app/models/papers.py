"""Question papers, versions, review comments and exported documents."""
from ..odm import Document, Field, relationship
from ..utils.time import utcnow

PAPER_STATUSES = ("draft", "under_review", "approved", "rejected")


class QuestionPaper(Document):
    __collection__ = "question_papers"

    id = Field(pk=True)
    subject_id = Field(fk="subjects.id")
    template_id = Field(fk="exam_templates.id")
    exam_name = Field()
    exam_date = Field()
    set_label = Field("A")
    group_code = Field(index=True)    # links Sets A-D
    status = Field("draft", index=True)
    version = Field(1)
    validation_override = Field()
    released = Field(False)           # visible to students as past paper
    qr_token = Field(unique=True)
    content_hash = Field()
    created_by = Field(fk="users.id", ondelete="SET NULL")
    approved_by = Field(fk="users.id", ondelete="SET NULL")
    approved_at = Field()
    created_at = Field(utcnow)

    subject = relationship("Subject", local="subject_id")
    template = relationship("ExamTemplate", local="template_id")
    creator = relationship("User", local="created_by")
    approver = relationship("User", local="approved_by")
    items = relationship("PaperQuestion", fk="paper_id", many=True, order_by="position", cascade=True)


class PaperQuestion(Document):
    __collection__ = "paper_questions"

    id = Field(pk=True)
    paper_id = Field(fk="question_papers.id", ondelete="CASCADE")
    question_id = Field(fk="questions.id")
    section = Field()
    question_no = Field()
    position = Field()
    marks = Field()

    question = relationship("Question", local="question_id")


class PaperVersion(Document):
    __collection__ = "paper_versions"

    id = Field(pk=True)
    paper_id = Field(fk="question_papers.id", ondelete="CASCADE")
    version = Field()
    snapshot = Field(dict)
    note = Field()
    changed_by = Field(fk="users.id", ondelete="SET NULL")
    changed_at = Field(utcnow)

    user = relationship("User", local="changed_by")


class ReviewComment(Document):
    __collection__ = "review_comments"

    id = Field(pk=True)
    paper_id = Field(fk="question_papers.id", ondelete="CASCADE")
    user_id = Field(fk="users.id")
    comment = Field()
    action = Field()                  # comment/approve/reject/submit
    created_at = Field(utcnow)

    user = relationship("User", local="user_id")


class ExportedFile(Document):
    __collection__ = "exported_files"

    id = Field(pk=True)
    paper_id = Field(fk="question_papers.id", ondelete="SET NULL")
    kind = Field()                    # paper / answer_key / copo_report / attainment / timetable
    fmt = Field()                     # pdf / docx
    file_name = Field()
    file_path = Field()
    created_by = Field(fk="users.id", ondelete="SET NULL")
    created_at = Field(utcnow)

    paper = relationship("QuestionPaper", local="paper_id")
    creator = relationship("User", local="created_by")
