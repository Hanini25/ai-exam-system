"""Pydantic request models (input validation for every endpoint)."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

Role = Literal["admin", "faculty", "reviewer", "student"]
QType = Literal["mcq", "short", "long", "fill"]
Difficulty = Literal["Easy", "Medium", "Hard"]
Bloom = Literal["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]


# ---------------- auth / users
class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=8, max_length=128)


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: Role
    department_id: Optional[int] = None
    register_no: Optional[str] = Field(default=None, max_length=40)
    semester_id: Optional[int] = None


class UserUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    role: Optional[Role] = None
    department_id: Optional[int] = None
    register_no: Optional[str] = Field(default=None, max_length=40)
    semester_id: Optional[int] = None
    is_active: Optional[bool] = None
    new_password: Optional[str] = Field(default=None, min_length=8, max_length=128)


# ---------------- academic configuration
class DepartmentIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=1, max_length=20)


class ProgrammeIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    code: str = Field(min_length=1, max_length=30)
    department_id: int


class SemesterIn(BaseModel):
    number: int = Field(ge=1, le=10)
    name: str = Field(min_length=1, max_length=40)


class SubjectIn(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=2, max_length=160)
    semester_id: int
    department_id: int
    programme_id: int
    credits: int = Field(default=3, ge=0, le=10)


class UnitIn(BaseModel):
    unit_no: int = Field(ge=1, le=20)
    title: str = Field(min_length=1, max_length=200)


class TopicIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class COIn(BaseModel):
    co_code: str = Field(pattern=r"^CO\d{1,2}$")
    description: str = Field(min_length=3)


class POIn(BaseModel):
    po_code: str = Field(pattern=r"^PS?O\d{1,2}$")
    description: str = Field(min_length=3)


class MatrixCell(BaseModel):
    co_id: int
    po_id: int
    strength: int = Field(ge=0, le=3)  # 0 = not mapped


class MatrixIn(BaseModel):
    cells: list[MatrixCell]


class SectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    type: QType
    count: int = Field(ge=1, le=60)
    attempt: Optional[int] = Field(default=None, ge=1, le=60)
    marks: int = Field(ge=1, le=100)
    instruction: Optional[str] = None

    @field_validator("attempt")
    @classmethod
    def attempt_le_count(cls, v, info):
        if v is not None and "count" in info.data and v > info.data["count"]:
            raise ValueError("attempt cannot be more than count")
        return v


class TemplateIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    subject_id: Optional[int] = None
    total_marks: int = Field(ge=1, le=500)
    duration_minutes: int = Field(ge=5, le=600)
    instructions: Optional[str] = None
    sections: list[SectionIn] = Field(min_length=1)
    required_units: list[int] = []
    difficulty_mix: dict[str, float] = {}
    bloom_mix: dict[str, float] = {}
    require_all_cos: bool = False


class SettingsIn(BaseModel):
    values: dict[str, str]


# ---------------- syllabus / questions
class ApplyUnitsIn(BaseModel):
    units: list[dict]  # [{"unit_no", "title", "topics": [...]}]
    replace: bool = False


class QuestionIn(BaseModel):
    subject_id: int
    unit_id: Optional[int] = None
    topic_id: Optional[int] = None
    text: str = Field(min_length=3)
    type: QType
    options: Optional[list[str]] = None
    correct_option: Optional[int] = None
    marks: int = Field(ge=1, le=100)
    difficulty: Difficulty = "Medium"
    bloom_level: Bloom = "Understand"
    co_id: Optional[int] = None
    status: Literal["draft", "approved"] = "draft"

    @field_validator("options")
    @classmethod
    def clean_options(cls, v):
        if v is None:
            return v
        v = [o.strip() for o in v if o and o.strip()]
        return v or None


class BulkIdsIn(BaseModel):
    ids: list[int] = Field(min_length=1)


class ClassifyIn(BaseModel):
    text: str = Field(min_length=3)
    marks: int = Field(default=2, ge=1, le=100)


class SimilarityIn(BaseModel):
    subject_id: int
    text: str = Field(min_length=3)
    exclude_id: Optional[int] = None


class MarkingPointIn(BaseModel):
    point: str = Field(min_length=1)
    marks: float = Field(gt=0)


class AnswerKeyIn(BaseModel):
    model_answer: str = Field(min_length=1)
    marking_points: list[MarkingPointIn] = Field(min_length=1)
    status: Literal["draft", "approved"] = "draft"


# ---------------- papers
class GenerateIn(BaseModel):
    subject_id: int
    template_id: int
    exam_name: str = Field(min_length=2, max_length=160)
    exam_date: Optional[str] = None
    unit_ids: list[int] = []
    difficulty_mix: dict[str, float] = {}
    ai_percent: int = Field(default=50, ge=0, le=100)
    sets: int = Field(default=1, ge=1, le=4)


class ItemReplaceIn(BaseModel):
    question_id: int


class ItemAddIn(BaseModel):
    question_id: int
    section: str


class ReorderIn(BaseModel):
    item_ids: list[int]


class CommentIn(BaseModel):
    comment: str = Field(min_length=1, max_length=2000)


class SubmitIn(BaseModel):
    override_reason: Optional[str] = Field(default=None, max_length=2000)


class VersionNoteIn(BaseModel):
    note: str = Field(min_length=1, max_length=255)


# ---------------- tests
class TestIn(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    subject_id: int
    paper_id: Optional[int] = None
    question_ids: list[int] = []
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    duration_minutes: int = Field(default=60, ge=1, le=600)
    is_practice: bool = False
    randomise: bool = True
    published: bool = True


class TestUpdate(BaseModel):
    title: Optional[str] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    duration_minutes: Optional[int] = Field(default=None, ge=1, le=600)
    published: Optional[bool] = None
    results_released: Optional[bool] = None
    randomise: Optional[bool] = None


class AnswerIn(BaseModel):
    question_id: int
    answer_text: Optional[str] = Field(default=None, max_length=20000)
    selected_option: Optional[int] = None


class AnswersIn(BaseModel):
    answers: list[AnswerIn]


class VerifyMarksIn(BaseModel):
    final_marks: float = Field(ge=0)
    faculty_remark: Optional[str] = None


class PracticeStartIn(BaseModel):
    subject_id: int
    unit_id: Optional[int] = None
    difficulty: Optional[Difficulty] = None
    count: int = Field(default=10, ge=1, le=30)


class PracticeCheckIn(BaseModel):
    question_id: int
    selected_option: int


class ChatTurnIn(BaseModel):
    role: str = "user"          # user / assistant
    text: str = Field(default="", max_length=4000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    summarise: bool = True
    history: list[ChatTurnIn] = Field(default_factory=list, max_length=20)
    engine: Optional[str] = None  # "gemini" / "ollama" (assistant switch); None = the app's setting
