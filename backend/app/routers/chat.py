"""Module 20: AI assistant (real conversation) + smart search + voice input.

Flow: (1) the message is sorted into chat or search (instantly on the server; the AI only for unclear
requests), (2) for a search the backend queries ONLY data the user's role may see, (3) results are
returned as cards, (4) the AI answers - streamed word by word on /api/chat/stream.
Unauthorised data is never sent to the AI. Voice input is handled in the browser (Web Speech API).
"""
import json
from collections import Counter

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from ..auth.deps import get_current_user
from ..database import get_db
from ..models import CourseOutcome, PaperQuestion, Question, QuestionPaper, Subject, Topic, Unit, User
from ..odm import Session, or_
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


def _search(data: ChatIn, db: Session, user: User) -> tuple[dict, str, list[dict], list[dict]]:
    """Sorts the message into chat / search and runs the search. Returns (filters, intent, cards, history)."""
    subj_q = db.query(Subject)
    if user.role != "admin" and user.department_id:
        subj_q = subj_q.filter(Subject.department_id == user.department_id)
    subjects = subj_q.all()
    allowed_ids = [s.id for s in subjects] or [0]
    history = [h.model_dump() for h in data.history]

    f = ai.parse_search_query(data.message, [{"code": s.code, "name": s.name} for s in subjects], history)
    intent = (f.intent or "questions").lower()
    if intent not in ("questions", "papers", "syllabus"):
        return f.model_dump(), "chat", [], history
    subject = next((s for s in subjects if f.subject and s.code.lower() == f.subject.lower()), None)
    subject_ids = [subject.id] if subject else allowed_ids
    if user.role == "student" and intent == "questions":
        intent = "papers"  # students cannot browse the question bank (it contains upcoming exam questions)

    # one lookup each for units and COs (instead of one database round trip per question)
    units = {u.id: u for u in db.query(Unit).filter(Unit.subject_id.in_(subject_ids))}
    cos = {c.id: c for c in db.query(CourseOutcome).filter(CourseOutcome.subject_id.in_(subject_ids))}
    subj_by_id = {s.id: s for s in subjects}
    cards: list[dict] = []

    if intent == "syllabus":
        su = [u for u in units.values() if not f.unit_no or u.unit_no == f.unit_no]
        q = db.query(Topic).filter(Topic.unit_id.in_([u.id for u in su] or [0]))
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
            by_paper = {p.id: p for p in papers}
            items = db.query(PaperQuestion).filter(PaperQuestion.paper_id.in_(list(by_paper) or [0])).all()
            qs = {q.id: q for q in db.query(Question).filter(Question.id.in_([it.question_id for it in items] or [0]))}
            words = [w for w in (f.keyword or "").lower().split() if len(w) > 2]
            for it in sorted(items, key=lambda i: (i.paper_id, i.position or 0)):
                qq = qs.get(it.question_id)
                if not qq:
                    continue
                unit, co = units.get(qq.unit_id), cos.get(qq.co_id)
                if f.unit_no and (not unit or unit.unit_no != f.unit_no):
                    continue
                if f.co_code and (not co or co.co_code != f.co_code.upper()):
                    continue
                if f.difficulty and qq.difficulty != f.difficulty:
                    continue
                if f.question_type and qq.type != f.question_type:
                    continue
                if words and not any(w in qq.text.lower() for w in words):
                    continue
                p = by_paper[it.paper_id]
                s = subj_by_id.get(p.subject_id) or p.subject
                cards.append({"kind": "paper_question", "title": qq.text,
                              "subtitle": f"{s.code} · {p.exam_name} Set {p.set_label} · Q{it.question_no}"
                                          f" · {it.marks} marks", "paper_id": p.id if user.role != "student" else None})
                if len(cards) >= 30:
                    break
        else:
            for p in papers[:20]:
                s = subj_by_id.get(p.subject_id) or p.subject
                cards.append({"kind": "paper", "title": f"{p.exam_name} (Set {p.set_label})",
                              "subtitle": f"{s.code} - {s.name} · approved {iso(p.approved_at)[:10]}",
                              "paper_id": p.id if user.role != "student" else None})

    else:  # question bank (staff only)
        q = db.query(Question).filter(Question.subject_id.in_(subject_ids))
        if f.unit_no:
            q = q.filter(Question.unit_id.in_([u.id for u in units.values() if u.unit_no == f.unit_no] or [0]))
        if f.co_code:
            q = q.filter(Question.co_id.in_([c.id for c in cos.values() if c.co_code == f.co_code.upper()] or [0]))
        if f.difficulty:
            q = q.filter(Question.difficulty == f.difficulty)
        if f.bloom_level:
            q = q.filter(Question.bloom_level == f.bloom_level)
        if f.question_type:
            q = q.filter(Question.type == f.question_type)
        q = _keyword_filter(q, Question.text, f.keyword or f.topic)
        found = q.order_by(Question.id.desc()).limit(25).all()
        used = Counter(it.question_id for it in db.query(PaperQuestion).filter(
            PaperQuestion.question_id.in_([qq.id for qq in found] or [0])))
        for qq in found:
            unit, co = units.get(qq.unit_id), cos.get(qq.co_id)
            cards.append({"kind": "question", "title": qq.text, "question_id": qq.id,
                          "subtitle": f"Unit {unit.unit_no if unit else '-'} · {co.co_code if co else 'no CO'}"
                                      f" · {qq.marks}m · {qq.difficulty} · {qq.bloom_level} · {qq.status}"
                                      + (f" · used in {used[qq.id]} paper(s)" if used[qq.id] else "")})
    return f.model_dump(), intent, cards, history


def _result_lines(cards: list[dict]) -> list[str]:
    # Only the results this user may already see are sent to the AI.
    return [f"{c['title']} ({c['subtitle']})" for c in cards]


@router.post("")
def chat(data: ChatIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Whole answer at once (kept for older app versions and tests)."""
    filters, intent, cards, history = _search(data, db, user)
    reply, used = None, None
    if intent == "chat" or data.summarise:
        with ai.engine_override(data.engine):
            reply = ai.chat_reply(data.message, history, None if intent == "chat" else _result_lines(cards),
                                  user.role, user.name)
            used = ai.answered_by()
    log_action(db, user.id, "chat_message" if intent == "chat" else "chat_search", "chat", None,
               {"message": data.message[:200], "results": len(cards), "engine": used})
    return {"filters": filters, "intent": intent, "results": cards, "summary": reply, "reply": reply, "engine": used}


@router.post("/stream")
def chat_stream(data: ChatIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The answer streamed word by word (newline-delimited JSON): first {"type": "meta", results ...},
    then {"type": "text", "t": "..."} pieces, then {"type": "done", "engine": "gemini" | "ollama"}."""
    filters, intent, cards, history = _search(data, db, user)
    log_action(db, user.id, "chat_message" if intent == "chat" else "chat_search", "chat", None,
               {"message": data.message[:200], "results": len(cards), "engine": data.engine or "default"})
    lines = None if intent == "chat" else _result_lines(cards)
    role, name = user.role, user.name

    def events():
        info: dict = {}
        yield json.dumps({"type": "meta", "intent": intent, "filters": filters, "results": cards}) + "\n"
        for piece in ai.chat_stream(data.message, history, lines, role, name, data.engine, info):
            yield json.dumps({"type": "text", "t": piece}) + "\n"
        yield json.dumps({"type": "done", "engine": info.get("engine")}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
