"""Handwritten answer-sheet checking: photos -> AI transcript + suggested marks -> faculty verification."""
from __future__ import annotations

import io
import uuid

from ..config import settings
from ..models import QuestionPaper, ScriptCheck
from . import blobstore
from . import gemini_service as ai

SCRIPT_DIR = settings.UPLOAD_DIR / "scripts"
SCRIPT_DIR.mkdir(parents=True, exist_ok=True)


def paper_questions(p: QuestionPaper) -> list[dict]:
    limits = {s["name"]: int(s.get("attempt") or s["count"]) for s in p.template.sections
              if int(s.get("attempt") or s["count"]) < int(s["count"])}
    out = []
    for it in p.items:
        q, key = it.question, it.question.answer_key
        if key and key.marking_points:
            pts, model = key.marking_points, key.model_answer
        elif q.type == "mcq" and q.options and q.correct_option is not None:
            pts, model = [{"point": "Correct option", "marks": it.marks}], q.options[q.correct_option]
        else:
            pts, model = [{"point": "Correct and complete answer", "marks": it.marks}], ""
        out.append({"no": it.question_no, "section": it.section, "type": q.type, "marks": it.marks,
                    "text": q.text, "options": q.options if q.type == "mcq" else None,
                    "correct_option": q.correct_option if q.type == "mcq" else None,
                    "model_answer": model, "marking_points": pts, "attempt_limit": limits.get(it.section),
                    "has_key": bool(key) or q.type == "mcq"})
    return out


def save_images(db, files: list[tuple[str, bytes]]) -> list[str]:
    """Shrinks phone photos (max 2000 px, JPEG) – faster upload to the AI and less storage."""
    from PIL import Image, ImageOps

    names = []
    for _, raw in files:
        img = Image.open(io.BytesIO(raw))
        img = ImageOps.exif_transpose(img).convert("RGB")  # phone photos are often rotated
        img.thumbnail((2000, 2000))
        name = f"{uuid.uuid4().hex}.jpg"
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=85)
        blobstore.save(db, SCRIPT_DIR / name, buf.getvalue())
        names.append(name)
    return names


def image_bytes(db, name: str) -> bytes:
    data = blobstore.read(db, SCRIPT_DIR / name)
    if data is None:
        raise FileNotFoundError(name)
    return data


def totals(questions: list[dict], answers: dict, field: str) -> float:
    """Sum of marks; in 'answer any N' sections only the best N answers count."""
    score, parts = 0.0, {}
    for q in questions:
        v = float((answers.get(str(q["no"])) or {}).get(field) or 0)
        if q.get("attempt_limit"):
            parts.setdefault(q["section"], (q["attempt_limit"], []))[1].append(v)
        else:
            score += v
    for limit, marks in parts.values():
        score += sum(sorted(marks, reverse=True)[:limit])
    return score


def run_ai(db, s: ScriptCheck, questions: list[dict]) -> None:
    """Read the photos and suggest marks. On failure the sheet waits for typed answers."""
    try:
        reading = ai.read_answer_sheet(s.paper.subject.name, questions, [image_bytes(db, n) for n in s.images])
    except ai.AIServiceError as exc:
        s.status = "needs_typing"
        s.notes = str(exc)
        s.answers = {str(q["no"]): {"transcript": "", "answered": False, "ai_marks": None, "points": [],
                                    "feedback": "", "final_marks": None} for q in questions}
        return
    by_no = {r.no: r for r in reading.results}
    answers = {}
    for q in questions:
        r = by_no.get(q["no"])
        if r and r.answered and r.transcript.strip():
            marks = min(float(q["marks"]), max(0.0, round(r.awarded * 2) / 2))
            answers[str(q["no"])] = {"transcript": r.transcript.strip(), "answered": True, "ai_marks": marks,
                                     "points": [p.model_dump() for p in r.points], "feedback": r.feedback,
                                     "final_marks": marks}
        else:
            answers[str(q["no"])] = {"transcript": "", "answered": False, "ai_marks": 0.0, "points": [],
                                     "feedback": "Not answered on the sheet", "final_marks": 0.0}
    s.answers = answers
    s.legibility = (reading.legibility or "")[:10]
    s.notes = reading.notes
    s.status = "ai_checked"
    s.ai_total = totals(questions, answers, "ai_marks")
    s.final_total = totals(questions, answers, "final_marks")


def recheck_text(s: ScriptCheck, questions: list[dict], nos: list[int] | None = None) -> str:
    """Mark typed/corrected transcripts (no images needed). Uses AI, or an offline estimate if AI is busy."""
    answers = dict(s.answers or {})
    todo = []
    for q in questions:
        a = dict(answers.get(str(q["no"])) or {})
        if nos and q["no"] not in nos:
            continue
        text = (a.get("transcript") or "").strip()
        if q["type"] == "mcq" and q.get("options"):
            letter = text[:3].strip("() .").lower()[:1]
            chosen = "abcd".index(letter) if letter and letter in "abcd" else None
            ok = chosen is not None and chosen == q.get("correct_option")
            a.update(answered=bool(text), ai_marks=float(q["marks"]) if ok else 0.0, points=[],
                     feedback="Correct option" if ok else ("Not answered" if not text else "Wrong option"))
            a["final_marks"] = a["ai_marks"]
            answers[str(q["no"])] = a
        elif not text:
            a.update(answered=False, ai_marks=0.0, final_marks=0.0, points=[], feedback="Not answered")
            answers[str(q["no"])] = a
        else:
            todo.append(q)
    mode = "AI"
    if todo:
        res = {}
        try:
            for i in range(0, len(todo), 8):
                res.update(ai.evaluate_practice_batch(s.paper.subject.name, [
                    {"no": q["no"], "text": q["text"], "marks": q["marks"], "model_answer": q["model_answer"],
                     "marking_points": q["marking_points"],
                     "answer": answers[str(q["no"])]["transcript"]} for q in todo[i:i + 8]]))
        except ai.AIServiceError:
            mode = "offline"
        for q in todo:
            a = dict(answers[str(q["no"])])
            r = res.get(q["no"])
            if r:
                m = min(float(q["marks"]), max(0.0, round(r.awarded * 2) / 2))
                a.update(answered=True, ai_marks=m, points=[p.model_dump() for p in r.points], feedback=r.feedback)
            else:
                e = ai.local_practice_eval(a["transcript"], q["model_answer"], q["marking_points"], q["marks"])
                a.update(answered=True, ai_marks=e["awarded"], points=e["points"],
                         feedback="Offline estimate (AI busy) – please verify.")
            a["final_marks"] = a["ai_marks"]
            answers[str(q["no"])] = a
    s.answers = answers
    if s.status in ("needs_typing", "verified"):  # marks changed -> faculty must confirm again
        s.status = "ai_checked"
    s.ai_total = totals(questions, answers, "ai_marks")
    s.final_total = totals(questions, answers, "final_marks")
    return mode
