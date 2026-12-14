"""Question bank and answer keys."""
from ..odm import Document, Field, relationship
from ..utils.time import utcnow

QUESTION_TYPES = ("mcq", "short", "long", "fill")
DIFFICULTIES = ("Easy", "Medium", "Hard")
BLOOM_LEVELS = ("Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create")


class Question(Document):
    __collection__ = "questions"
    __indexes__ = [(["subject_id", "status", "type", "marks"], {})]

    id = Field(pk=True)
    subject_id = Field(fk="subjects.id")
    unit_id = Field(fk="units.id")
    topic_id = Field(fk="topics.id", ondelete="SET NULL")
    text = Field()
    type = Field()                    # mcq / short / long / fill
    options = Field()                 # MCQ options (list of str)
    correct_option = Field()          # index in options
    marks = Field()
    difficulty = Field("Medium")
    bloom_level = Field("Understand")
    co_id = Field(fk="course_outcomes.id")
    source = Field("manual")          # AI / manual / import
    status = Field("draft")           # draft / approved
    embedding = Field()               # {"m": model, "v": [...]}
    created_by = Field(fk="users.id", ondelete="SET NULL")
    created_at = Field(utcnow)
    updated_at = Field(utcnow, onupdate=utcnow)

    unit = relationship("Unit", local="unit_id")
    topic = relationship("Topic", local="topic_id")
    co = relationship("CourseOutcome", local="co_id")
    answer_key = relationship("AnswerKey", fk="question_id", cascade=True)


class AnswerKey(Document):
    __collection__ = "answer_keys"

    id = Field(pk=True)
    question_id = Field(fk="questions.id", ondelete="CASCADE", unique=True)
    model_answer = Field()
    marking_points = Field(list)      # [{"point": "...", "marks": 1}]
    status = Field("draft")           # draft / approved
    source = Field("manual")
    updated_by = Field(fk="users.id", ondelete="SET NULL")
    updated_at = Field(utcnow, onupdate=utcnow)

    question = relationship("Question", local="question_id")
