"""Module 20: Chatbot and voice search.

Flow: (1) AI turns the message into structured filters, (2) the backend queries ONLY data the
user's role may see, (3) results are returned as cards, (4) optional short AI summary of those
results. Unauthorised data is never sent to the AI. Voice input is handled in the browser
(Web Speech API) and arrives here as text.
"""
from fastapi import APIRouter, Depends
from ..odm import or_
from ..odm import Session

from ..auth.deps import get_current_user
from ..database import get_db
from ..models import CourseOutcome, PaperQuestion, Question, QuestionPaper, Subject, Topic, Unit, User
from ..schemas.requests import ChatIn
from ..services import gemini_service as ai
from ..services.audit import log_action
from ..utils.time import iso

router = APIRouter(prefix="/api/chat", tags=["Chatbot"])


def _keyword_filter(query, column, keyword: str | None):
    if not keyword:
        return query
    words = [w for w in keyword.split() if len(w) > 2][:4]
    if not words:
        return query
    return query.filter(or_(*[column.ilike(f"%{w}%") for w in words]))


@router.post("")
def chat(data: ChatIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    subj_q = db.query(Subject)
    if user.role != "admin" and user.department_id:
        subj_q = subj_q.filter(Subject.department_id == user.department_id)
    subjects = subj_q.all()
    allowed_ids = [s.id for s in subjects] or [0]

    f = ai.parse_search_query(data.message, [{"code": s.code, "name": s.name} for s in subjects],
                              [h.model_dump() for h in data.history])
    subject = next((s for s in subjects if f.subject and s.code.lower() == f.subject.lower()), None)
    subject_ids = [subject.id] if subject else allowed_ids
    intent = (f.intent or "questions").lower()
    history = [h.model_dump() for h in data.history]
    if intent not in ("questions", "papers", "syllabus"):
        # plain conversation: a real AI answer, no database search
        with ai.engine_override(data.engine):
            reply = ai.chat_reply(data.message, history, None, user.role, user.name)
            used = ai.answered_by()
        log_action(db, user.id, "chat_message", "chat", None, {"message": data.message[:200], "engine": used})
        return {"filters": f.model_dump(), "intent": "chat", "results": [], "summary": reply, "reply": reply,
                "engine": used}
    if user.role == "student" and intent == "questions":
        intent = "papers"  # students cannot browse the question bank (it contains upcoming exam questions)

    cards: list[dict] = []
    if intent == "syllabus":
        subj_by_id = {s.id: s for s in subjects}
        uq = db.query(Unit).filter(Unit.subject_id.in_(subject_ids))
        if f.unit_no:
            uq = uq.filter(Unit.unit_no == f.unit_no)
        units = {u.id: u for u in uq}
        q = db.query(Topic).filter(Topic.unit_id.in_(list(units) or [0]))
        q = _keyword_filter(q, Topic.title, f.topic or f.keyword)
        for t in q.limit(30):
            u = units[t.unit_id]
            s = subj_by_id.get(u.subject_id) or db.get(Subject, u.subject_id)
            cards.append({"kind": "topic", "title": t.title, "subtitle": f"{s.code} · Unit {u.unit_no}: {u.title}"})

    elif intent == "papers":
        q = db.query(QuestionPaper).filter(QuestionPaper.subject_id.in_(subject_ids),
                                           QuestionPaper.status == "approved")
        if user.role == "student":
            q = q.filter(QuestionPaper.released.is_(True))
        papers = q.order_by(QuestionPaper.approved_at.desc()).all()
        if f.year:
            papers = [p for p in papers if p.approved_at and p.approved_at.year == f.year]
        # search inside the questions of the allowed papers
        if f.keyword or f.unit_no or f.co_code or f.difficulty or f.question_type:
            for p in papers:
                for it in p.items:
                    qq = it.question
                    if f.unit_no and (not qq.unit or qq.unit.unit_no != f.unit_no):
                        continue
                    if f.co_code and (not qq.co or qq.co.co_code != f.co_code.upper()):
                        continue
                    if f.difficulty and qq.difficulty != f.difficulty:
                        continue
                    if f.question_type and qq.type != f.question_type:
                        continue
                    if f.keyword and not any(w in qq.text.lower() for w in f.keyword.lower().split() if len(w) > 2):
                        continue
                    cards.append({"kind": "paper_question", "title": qq.text,
                                  "subtitle": f"{p.subject.code} · {p.exam_name} Set {p.set_label} · Q{it.question_no}"
                                              f" · {it.marks} marks", "paper_id": p.id if user.role != "student" else None})
                    if len(cards) >= 30:
                        break
        else:
            for p in papers[:20]:
                cards.append({"kind": "paper", "title": f"{p.exam_name} (Set {p.set_label})",
                              "subtitle": f"{p.subject.code} - {p.subject.name} · approved {iso(p.approved_at)[:10]}",
                              "paper_id": p.id if user.role != "student" else None})

    else:  # question bank (staff only)
        q = db.query(Question).filter(Question.subject_id.in_(subject_ids))
        if f.unit_no:
            q = q.filter(Question.unit_id.in_(db.query(Unit).filter(Unit.subject_id.in_(subject_ids),
                                                                    Unit.unit_no == f.unit_no).ids()))
        if f.co_code:
            q = q.filter(Question.co_id.in_(db.query(CourseOutcome).filter(
                CourseOutcome.subject_id.in_(subject_ids), CourseOutcome.co_code == f.co_code.upper()).ids()))
        if f.difficulty:
            q = q.filter(Question.difficulty == f.difficulty)
        if f.bloom_level:
            q = q.filter(Question.bloom_level == f.bloom_level)
        if f.question_type:
            q = q.filter(Question.type == f.question_type)
        q = _keyword_filter(q, Question.text, f.keyword or f.topic)
        for qq in q.order_by(Question.id.desc()).limit(25):
            used = db.query(PaperQuestion).filter(PaperQuestion.question_id == qq.id).count()
            cards.append({"kind": "question", "title": qq.text, "question_id": qq.id,
                          "subtitle": f"Unit {qq.unit.unit_no if qq.unit else '-'} · {qq.co.co_code if qq.co else 'no CO'}"
                                      f" · {qq.marks}m · {qq.difficulty} · {qq.bloom_level} · {qq.status}"
                                      + (f" · used in {used} paper(s)" if used else "")})

    summary = None
    if data.summarise:
        # Only the results this user may already see are sent to the AI.
        with ai.engine_override(data.engine):
            summary = ai.chat_reply(data.message, history, [f"{c['title']} ({c['subtitle']})" for c in cards],
                                    user.role, user.name)
            used = ai.answered_by()
    else:
        used = None
    log_action(db, user.id, "chat_search", "chat", None, {"message": data.message[:200], "results": len(cards)})
    return {"filters": f.model_dump(), "intent": intent, "results": cards, "summary": summary, "engine": used}
