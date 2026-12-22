"""Module 3 (question bank), Module 7 (answer keys), Module 15 (Bloom/difficulty tagging)
and Module 16 (semantic similarity checker)."""
import csv
import io

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from ..odm import or_
from ..odm import Session

from ..auth.deps import STAFF, ensure_subject_access, require_role
from ..database import get_db
from ..models import AnswerKey, CourseOutcome, PaperQuestion, Question, Subject, Topic, Unit, User
from ..schemas.requests import AnswerKeyIn, BulkIdsIn, ClassifyIn, QuestionIn, SimilarityIn
from ..services import gemini_service as ai
from ..services import similarity_service
from ..services.audit import log_action
from ..services.paper_service import question_dict, question_locked
from ..utils.pagination import paginate

router = APIRouter(prefix="/api", tags=["Question bank"])
staff = require_role(*STAFF)
editors = require_role("admin", "faculty")


def _get(db: Session, qid: int, user: User) -> Question:
    q = db.get(Question, qid)
    if not q:
        raise HTTPException(404, "Question not found")
    ensure_subject_access(user, db.get(Subject, q.subject_id))
    return q


def _validate_links(db: Session, data: QuestionIn):
    if data.unit_id:
        u = db.get(Unit, data.unit_id)
        if not u or u.subject_id != data.subject_id:
            raise HTTPException(422, "Unit does not belong to this subject")
    if data.topic_id:
        t = db.get(Topic, data.topic_id)
        if not t or t.unit_id != data.unit_id:
            raise HTTPException(422, "Topic does not belong to the selected unit")
    if data.co_id:
        c = db.get(CourseOutcome, data.co_id)
        if not c or c.subject_id != data.subject_id:
            raise HTTPException(422, "CO does not belong to this subject")
    if data.type == "mcq":
        if not data.options or len(data.options) < 2:
            raise HTTPException(422, "MCQ needs at least 2 options")
        if data.correct_option is None or not (0 <= data.correct_option < len(data.options)):
            raise HTTPException(422, "Select the correct option for the MCQ")
    if data.status == "approved" and not data.co_id:
        raise HTTPException(422, "Map the question to a CO before approving it")


# ---------------------------------------------------------------- list / CRUD
@router.get("/questions")
def list_questions(subject_id: int, unit_id: int | None = None, co_id: int | None = None,
                   difficulty: str | None = None, bloom_level: str | None = None, type: str | None = None,
                   status: str | None = None, source: str | None = None, marks: int | None = None,
                   search: str | None = None, page: int = 1, size: int = 20,
                   db: Session = Depends(get_db), user: User = Depends(staff)):
    ensure_subject_access(user, db.get(Subject, subject_id))
    q = db.query(Question).filter(Question.subject_id == subject_id)
    for col, val in ((Question.unit_id, unit_id), (Question.co_id, co_id), (Question.difficulty, difficulty),
                     (Question.bloom_level, bloom_level), (Question.type, type), (Question.status, status),
                     (Question.source, source), (Question.marks, marks)):
        if val not in (None, ""):
            q = q.filter(col == val)
    if search:
        q = q.filter(Question.text.ilike(f"%{search}%"))
    return paginate(q.order_by(Question.id.desc()), page, size, lambda x: question_dict(x, with_key=False))


@router.get("/questions/{qid}")
def get_question(qid: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    q = _get(db, qid, user)
    d = question_dict(q)
    d["locked_reason"] = question_locked(db, q.id)
    return d


@router.post("/questions", status_code=201)
def create_question(data: QuestionIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(editors)):
    ensure_subject_access(user, db.get(Subject, data.subject_id))
    _validate_links(db, data)
    payload = data.model_dump()
    if data.type != "mcq":
        payload["options"], payload["correct_option"] = None, None
    q = Question(**payload, source="manual", created_by=user.id)
    db.add(q)
    db.commit()
    log_action(db, user.id, "create_question", "question", q.id, None, request)
    return question_dict(q)


@router.put("/questions/{qid}")
def update_question(qid: int, data: QuestionIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(editors)):
    q = _get(db, qid, user)
    if (reason := question_locked(db, q.id)):
        raise HTTPException(409, reason)
    if data.subject_id != q.subject_id:
        raise HTTPException(422, "A question cannot be moved to another subject")
    _validate_links(db, data)
    text_changed = data.text != q.text
    for k, v in data.model_dump().items():
        setattr(q, k, v)
    if data.type != "mcq":
        q.options, q.correct_option = None, None
    if text_changed:
        q.embedding = None
    db.commit()
    log_action(db, user.id, "update_question", "question", q.id, {"text_changed": text_changed}, request)
    return question_dict(q)


@router.delete("/questions/{qid}")
def delete_question(qid: int, request: Request, db: Session = Depends(get_db), user: User = Depends(editors)):
    q = _get(db, qid, user)
    if db.query(PaperQuestion).filter(PaperQuestion.question_id == q.id).count():
        raise HTTPException(409, "This question is used in a question paper and cannot be deleted.")
    db.delete(q)
    db.commit()
    log_action(db, user.id, "delete_question", "question", qid, None, request)
    return {"ok": True}


@router.post("/questions/{qid}/duplicate", status_code=201)
def duplicate_question(qid: int, db: Session = Depends(get_db), user: User = Depends(editors)):
    q = _get(db, qid, user)
    copy = Question(subject_id=q.subject_id, unit_id=q.unit_id, topic_id=q.topic_id, text=q.text, type=q.type,
                    options=q.options, correct_option=q.correct_option, marks=q.marks, difficulty=q.difficulty,
                    bloom_level=q.bloom_level, co_id=q.co_id, source="manual", status="draft",
                    created_by=user.id)
    db.add(copy)
    db.flush()
    if q.answer_key:
        db.add(AnswerKey(question_id=copy.id, model_answer=q.answer_key.model_answer,
                         marking_points=q.answer_key.marking_points, status="draft", updated_by=user.id))
    db.commit()
    db.refresh(copy)
    return question_dict(copy)


@router.post("/questions/bulk-delete")
def bulk_delete_questions(data: BulkIdsIn, request: Request, db: Session = Depends(get_db),
                          user: User = Depends(editors)):
    """Deletes the selected questions; questions used in a question paper are kept (listed with the reason)."""
    deleted, skipped = [], []
    for qid in dict.fromkeys(data.ids):
        try:
            q = _get(db, qid, user)
        except HTTPException as exc:
            skipped.append({"id": qid, "reason": exc.detail})
            continue
        if db.query(PaperQuestion).filter(PaperQuestion.question_id == q.id).count():
            skipped.append({"id": qid, "reason": "Used in a question paper"})
            continue
        db.delete(q)
        deleted.append(qid)
    db.commit()
    log_action(db, user.id, "delete_questions", "question", None, {"deleted": deleted}, request)
    return {"deleted": deleted, "skipped": skipped}


@router.post("/questions/approve")
def approve_questions(data: BulkIdsIn, request: Request, db: Session = Depends(get_db),
                      user: User = Depends(editors)):
    approved, skipped = [], []
    for qid in data.ids:
        q = _get(db, qid, user)
        if not q.co_id:
            skipped.append({"id": qid, "reason": "No CO mapped"})
            continue
        q.status = "approved"
        approved.append(qid)
    db.commit()
    log_action(db, user.id, "approve_questions", "question", None, {"ids": approved}, request)
    return {"approved": approved, "skipped": skipped}


# ---------------------------------------------------------------- bulk import (CSV / Excel)
IMPORT_COLUMNS = ["unit_no", "topic", "text", "type", "marks", "difficulty", "bloom_level", "co_code",
                  "options", "correct_option"]


def _rows_from_upload(filename: str, content: bytes) -> list[dict]:
    if filename.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        ws = load_workbook(io.BytesIO(content), read_only=True, data_only=True).active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        header = [str(h or "").strip().lower() for h in rows[0]]
        return [{header[i]: ("" if v is None else str(v)).strip() for i, v in enumerate(r) if i < len(header)}
                for r in rows[1:] if any(v not in (None, "") for v in r)]
    text = content.decode("utf-8-sig", errors="ignore")
    return [{(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            for row in csv.DictReader(io.StringIO(text))]


@router.post("/questions/import")
async def import_questions(request: Request, subject_id: int = Form(...), file: UploadFile = File(...),
                           db: Session = Depends(get_db), user: User = Depends(editors)):
    subject = ensure_subject_access(user, db.get(Subject, subject_id))
    rows = _rows_from_upload(file.filename or "", await file.read())
    units = {u.unit_no: u for u in subject.units}
    cos = {c.co_code.upper(): c for c in subject.course_outcomes}
    created, errors = 0, []
    for i, r in enumerate(rows, start=2):
        try:
            qtype = r.get("type", "short").lower()
            if qtype not in ("mcq", "short", "long", "fill"):
                raise ValueError(f"invalid type '{qtype}'")
            text = r.get("text", "")
            if len(text) < 3:
                raise ValueError("question text is empty")
            marks = int(float(r.get("marks") or 0))
            if marks < 1:
                raise ValueError("marks must be at least 1")
            unit = units.get(int(float(r["unit_no"]))) if r.get("unit_no") else None
            topic = None
            if unit and r.get("topic"):
                topic = next((t for t in unit.topics if t.title.lower() == r["topic"].lower()), None)
                if topic is None:
                    topic = Topic(unit_id=unit.id, title=r["topic"][:255])
                    db.add(topic)
                    db.flush()
            options, correct = None, None
            if qtype == "mcq":
                options = [o.strip() for o in r.get("options", "").split("|") if o.strip()]
                c = r.get("correct_option", "").strip().lower()
                correct = "abcdefgh".index(c) if c in "abcdefgh" and len(c) == 1 else int(float(c))
                if len(options) < 2 or not (0 <= correct < len(options)):
                    raise ValueError("MCQ needs options separated by | and a valid correct_option (a-d or 0-3)")
            diff = (r.get("difficulty") or "Medium").capitalize()
            bloom = (r.get("bloom_level") or "Understand").capitalize()
            co = cos.get((r.get("co_code") or "").upper())
            db.add(Question(subject_id=subject_id, unit_id=unit.id if unit else None,
                            topic_id=topic.id if topic else None, text=text, type=qtype, options=options,
                            correct_option=correct, marks=marks,
                            difficulty=diff if diff in ("Easy", "Medium", "Hard") else "Medium",
                            bloom_level=bloom if bloom in ai.BLOOMS else "Understand",
                            co_id=co.id if co else None, source="import", status="draft", created_by=user.id))
            created += 1
        except (ValueError, KeyError) as exc:
            errors.append({"row": i, "error": str(exc)})
    db.commit()
    log_action(db, user.id, "import_questions", "subject", subject_id, {"created": created,
                                                                         "errors": len(errors)}, request)
    return {"created": created, "errors": errors, "columns": IMPORT_COLUMNS}


# ---------------------------------------------------------------- M15: Bloom / difficulty suggestion
@router.post("/ai/classify")
def classify_text(data: ClassifyIn, _: User = Depends(editors)):
    return ai.classify_question(data.text, data.marks).model_dump()


@router.post("/questions/{qid}/suggest-tags")
def suggest_tags(qid: int, db: Session = Depends(get_db), user: User = Depends(editors)):
    q = _get(db, qid, user)
    out = ai.classify_question(q.text, q.marks).model_dump()
    out["current"] = {"bloom_level": q.bloom_level, "difficulty": q.difficulty}
    return out


# ---------------------------------------------------------------- M7: answer keys
@router.post("/questions/{qid}/answer-key/generate")
def generate_answer_key(qid: int, request: Request, db: Session = Depends(get_db),
                        user: User = Depends(editors)):
    q = _get(db, qid, user)
    subject = db.get(Subject, q.subject_id)
    out = ai.generate_answer_key(subject_name=subject.name, question=q.text, qtype=q.type, marks=q.marks,
                                 options=q.options, correct_option=q.correct_option)
    log_action(db, user.id, "ai_answer_key", "question", q.id, None, request)
    # returned as a draft for faculty to edit; saved only when faculty press Save
    return {"model_answer": out.model_answer,
            "marking_points": [p.model_dump() for p in out.marking_points], "source": "AI"}


@router.put("/questions/{qid}/answer-key")
def save_answer_key(qid: int, data: AnswerKeyIn, request: Request, source: str = "manual",
                    db: Session = Depends(get_db), user: User = Depends(editors)):
    q = _get(db, qid, user)
    if (reason := question_locked(db, q.id)):
        raise HTTPException(409, reason)
    total = sum(p.marks for p in data.marking_points)
    if abs(total - q.marks) > 1e-6:
        raise HTTPException(422, f"Marking points add up to {total:g} but the question carries {q.marks} marks")
    points = [p.model_dump() for p in data.marking_points]
    if q.answer_key:
        q.answer_key.model_answer, q.answer_key.marking_points = data.model_answer, points
        q.answer_key.status, q.answer_key.updated_by = data.status, user.id
        q.answer_key.source = "AI" if source == "AI" else q.answer_key.source
    else:
        db.add(AnswerKey(question_id=q.id, model_answer=data.model_answer, marking_points=points,
                         status=data.status, source="AI" if source == "AI" else "manual", updated_by=user.id))
    db.commit()
    db.refresh(q)
    log_action(db, user.id, "save_answer_key", "question", q.id, {"status": data.status}, request)
    return question_dict(q)


# ---------------------------------------------------------------- M16: similarity checker
@router.post("/similarity/check")
def similarity_check(data: SimilarityIn, db: Session = Depends(get_db), user: User = Depends(staff)):
    ensure_subject_access(user, db.get(Subject, data.subject_id))
    exclude = {data.exclude_id} if data.exclude_id else set()
    matches = similarity_service.check_text(db, data.subject_id, data.text, exclude)
    for m in matches:
        q = db.get(Question, m["id"])
        m["unit_no"] = q.unit.unit_no if q and q.unit else None
        m["marks"] = q.marks if q else None
    dup, sim = similarity_service.thresholds(db)
    return {"matches": matches, "thresholds": {"duplicate": dup, "similar": sim}}


@router.get("/questions/{qid}/similar")
def similar_to_question(qid: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    q = _get(db, qid, user)
    return similarity_check(SimilarityIn(subject_id=q.subject_id, text=q.text, exclude_id=q.id), db, user)


@router.get("/subjects/{subject_id}/duplicates")
def bank_duplicates(subject_id: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    """Scan the whole question bank of a subject for duplicate / reworded pairs."""
    ensure_subject_access(user, db.get(Subject, subject_id))
    qs = db.query(Question).filter(Question.subject_id == subject_id).all()
    similarity_service.ensure_embeddings(db, qs)
    dup, sim = similarity_service.thresholds(db)
    pairs = similarity_service.pairwise_within(qs, dup, sim)
    by_id = {q.id: q for q in qs}
    return [{**p, "a_text": by_id[p["a"]].text, "b_text": by_id[p["b"]].text}
            for p in sorted(pairs, key=lambda x: x["score"], reverse=True)[:100]]


@router.get("/questions-search")
def quick_search(subject_id: int, text: str = "", type: str | None = None, marks: int | None = None,
                 db: Session = Depends(get_db), user: User = Depends(staff)):
    """Small helper used by pickers (e.g. choosing a replacement question)."""
    ensure_subject_access(user, db.get(Subject, subject_id))
    q = db.query(Question).filter(Question.subject_id == subject_id)
    if text:
        q = q.filter(or_(Question.text.ilike(f"%{text}%")))
    if type:
        q = q.filter(Question.type == type)
    if marks:
        q = q.filter(Question.marks == marks)
    return [question_dict(x, with_key=False) for x in q.order_by(Question.id.desc()).limit(50)]
