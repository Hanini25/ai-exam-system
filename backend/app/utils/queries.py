"""Small MongoDB query helpers that replace the SQL JOINs of the old version."""
from ..odm import Session


def department_subject_ids(db: Session, department_id: int | None) -> list[int]:
    """Ids of all subjects of one department (used instead of JOIN subjects ... WHERE department_id)."""
    from ..models import Subject
    return db.query(Subject).filter(Subject.department_id == department_id).ids()


def paper_ids(db: Session, *conds) -> list[int]:
    from ..models import QuestionPaper
    return db.query(QuestionPaper).filter(*conds).ids()


def question_ids_in_papers(db: Session, *paper_conds) -> set[int]:
    """Question ids used in the papers that match the given conditions."""
    from ..models import PaperQuestion
    ids = paper_ids(db, *paper_conds)
    if not ids:
        return set()
    return {qid for (qid,) in db.query(PaperQuestion).filter(PaperQuestion.paper_id.in_(ids)).values("question_id")}


def unreleased_question_ids(db: Session) -> set[int]:
    """Questions that appear in any paper not yet released to students (never shown in practice)."""
    from ..models import QuestionPaper
    return question_ids_in_papers(db, QuestionPaper.released.is_(False))
