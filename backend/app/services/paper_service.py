"""Question paper building and shared paper logic.

Covers Module 4 (generation), Module 5 (validation wiring), Module 8 (versions)
and Module 17 (multi-set generation).
"""
from __future__ import annotations

import random
import uuid
from collections import Counter

from fastapi import HTTPException
from ..odm import Session

from ..models import (AnswerKey, CourseOutcome, ExamTemplate, PaperQuestion, PaperVersion, Question,
                      QuestionPaper, Subject, Topic, Unit, User)
from ..utils.time import iso
from . import gemini_service as ai
from . import settings_service, similarity_service, validation_service

DIFFS = ["Easy", "Medium", "Hard"]


# ---------------------------------------------------------------- serialisers
def question_dict(q: Question, with_key: bool = True) -> dict:
    d = {
        "id": q.id, "subject_id": q.subject_id, "unit_id": q.unit_id,
        "unit_no": q.unit.unit_no if q.unit else None, "unit_title": q.unit.title if q.unit else None,
        "topic_id": q.topic_id, "topic": q.topic.title if q.topic else None,
        "text": q.text, "type": q.type, "options": q.options, "correct_option": q.correct_option,
        "marks": q.marks, "difficulty": q.difficulty, "bloom_level": q.bloom_level,
        "co_id": q.co_id, "co_code": q.co.co_code if q.co else None, "source": q.source,
        "status": q.status, "created_at": iso(q.created_at),
        "has_answer_key": q.answer_key is not None,
        "answer_key_status": q.answer_key.status if q.answer_key else None,
    }
    if with_key and q.answer_key:
        d["answer_key"] = {"model_answer": q.answer_key.model_answer,
                           "marking_points": q.answer_key.marking_points,
                           "status": q.answer_key.status, "source": q.answer_key.source}
    return d


def paper_summary(p: QuestionPaper) -> dict:
    return {
        "id": p.id, "exam_name": p.exam_name, "exam_date": p.exam_date, "set_label": p.set_label,
        "group_code": p.group_code, "status": p.status, "version": p.version, "released": p.released,
        "subject_id": p.subject_id, "subject_code": p.subject.code, "subject_name": p.subject.name,
        "template_id": p.template_id, "template_name": p.template.name,
        "total_marks": p.template.total_marks, "duration_minutes": p.template.duration_minutes,
        "created_by": p.creator.name if p.creator else None, "created_by_id": p.created_by,
        "approved_by": p.approver.name if p.approver else None, "approved_at": iso(p.approved_at),
        "created_at": iso(p.created_at), "question_count": len(p.items), "has_qr": bool(p.qr_token),
        "qr_token": p.qr_token if p.status == "approved" else None,
    }


def paper_snapshot(p: QuestionPaper) -> dict:
    return {
        "subject_code": p.subject.code, "exam_name": p.exam_name, "set_label": p.set_label,
        "total_marks": p.template.total_marks,
        "questions": [{
            "item_id": it.id, "section": it.section, "question_no": it.question_no,
            "question_id": it.question_id, "text": it.question.text, "options": it.question.options,
            "marks": it.marks, "co_code": it.question.co.co_code if it.question.co else None,
            "difficulty": it.question.difficulty, "bloom_level": it.question.bloom_level,
            "unit_no": it.question.unit.unit_no if it.question.unit else None,
        } for it in p.items],
    }


def save_version(db: Session, paper: QuestionPaper, user: User | None, note: str, bump: bool = True) -> None:
    db.flush()
    db.expire_all()  # reload items AND their questions so the snapshot reflects every change
    if bump:
        paper.version += 1
    db.add(PaperVersion(paper_id=paper.id, version=paper.version, snapshot=paper_snapshot(paper),
                        note=note[:255], changed_by=user.id if user else None))


def renumber(paper: QuestionPaper) -> None:
    order = {s["name"]: i for i, s in enumerate(paper.template.sections)}
    items = sorted(paper.items, key=lambda it: (order.get(it.section, 99), it.position))
    counter = 0
    for pos, it in enumerate(items, 1):
        counter += 1
        it.position = pos
        it.question_no = counter


def assert_editable(paper: QuestionPaper, user: User) -> None:
    if paper.status not in ("draft", "rejected"):
        raise HTTPException(409, f"Paper is '{paper.status}'. Only draft or rejected papers can be edited.")
    if user.role == "faculty" and paper.created_by != user.id:
        raise HTTPException(403, "Only the faculty member who created this paper can edit it.")


def question_locked(db: Session, question_id: int) -> str | None:
    """A question used in a paper that is under review or approved cannot be edited."""
    paper_ids = [pid for (pid,) in db.query(PaperQuestion).filter(PaperQuestion.question_id == question_id)
                 .values("paper_id")]
    row = (db.query(QuestionPaper).filter(QuestionPaper.id.in_(paper_ids),
                                          QuestionPaper.status.in_(["approved", "under_review"])).first()
           if paper_ids else None)
    if row:
        return (f"Used in '{row.exam_name}' (Set {row.set_label}), which is {row.status.replace('_', ' ')}. "
                "Duplicate it instead.")
    return None


# ---------------------------------------------------------------- generation helpers
def distribute(count: int, mix: dict[str, float] | None) -> dict[str, int]:
    """Turn a percentage mix into whole counts that add up to `count` (largest remainder)."""
    mix = {k: float(v) for k, v in (mix or {}).items() if float(v or 0) > 0}
    if not mix:
        mix = {"Easy": 30, "Medium": 50, "Hard": 20}
    total = sum(mix.values())
    raw = {k: count * v / total for k, v in mix.items()}
    out = {k: int(v) for k, v in raw.items()}
    rest = count - sum(out.values())
    for k in sorted(raw, key=lambda k: raw[k] - out[k], reverse=True)[:rest]:
        out[k] += 1
    return out


def pick_from_bank(candidates: list[Question], n: int, targets: dict[str, int],
                   unit_usage: Counter) -> list[Question]:
    """Choose n questions meeting difficulty targets and spreading across units."""
    pool = list(candidates)
    random.shuffle(pool)
    chosen: list[Question] = []

    def take(filter_fn, limit):
        nonlocal pool
        picked = 0
        while picked < limit:
            options = [q for q in pool if filter_fn(q)]
            if not options:
                break
            options.sort(key=lambda q: unit_usage[q.unit_id])  # least-used unit first
            q = options[0]
            chosen.append(q)
            pool.remove(q)
            unit_usage[q.unit_id] += 1
            picked += 1

    for diff, need in targets.items():
        take(lambda q, d=diff: q.difficulty == d, min(need, n - len(chosen)))
    take(lambda q: True, n - len(chosen))  # fill any gap with any difficulty
    return chosen


def subject_context(subject: Subject, unit_ids: list[int] | None) -> tuple[list[dict], list[dict]]:
    units = [u for u in subject.units if not unit_ids or u.id in unit_ids]
    unit_data = [{"unit_no": u.unit_no, "title": u.title, "topics": [t.title for t in u.topics]} for u in units]
    cos = [{"co_code": c.co_code, "description": c.description} for c in subject.course_outcomes]
    return unit_data, cos


def save_ai_question(db: Session, subject: Subject, g: ai.GeneratedQuestion, user: User) -> Question:
    unit = next((u for u in subject.units if u.unit_no == g.unit_no), None)
    topic = None
    if unit and g.topic:
        topic = next((t for t in unit.topics if t.title.lower() == g.topic.lower()), None) or \
            next((t for t in unit.topics if g.topic.lower() in t.title.lower()
                  or t.title.lower() in g.topic.lower()), None)
    co = next((c for c in subject.course_outcomes if c.co_code == g.co_code), None)
    q = Question(subject_id=subject.id, unit_id=unit.id if unit else None, topic_id=topic.id if topic else None,
                 text=g.text.strip(), type=g.type, options=g.options, correct_option=g.correct_option,
                 marks=g.marks, difficulty=g.difficulty, bloom_level=g.bloom_level,
                 co_id=co.id if co else None, source="AI", status="draft", created_by=user.id)
    db.add(q)
    db.flush()
    return q


def build_paper(db: Session, user: User, subject: Subject, template: ExamTemplate, exam_name: str,
                unit_ids: list[int] | None, difficulty_mix: dict | None, ai_percent: int,
                set_label: str = "A", group_code: str | None = None, exam_date: str | None = None,
                exclude_ids: set[int] | None = None) -> QuestionPaper:
    exclude_ids = set(exclude_ids or set())
    mix = difficulty_mix or (template.rules or {}).get("difficulty_mix")
    unit_data, cos = subject_context(subject, unit_ids)
    if not unit_data:
        raise HTTPException(400, "This subject has no units/topics yet. Add the syllabus units first.")

    paper = QuestionPaper(subject_id=subject.id, template_id=template.id, exam_name=exam_name,
                          exam_date=exam_date, set_label=set_label, group_code=group_code,
                          status="draft", version=1, created_by=user.id)
    db.add(paper)
    db.flush()

    unit_usage: Counter = Counter()
    unit_id_by_no = {u.unit_no: u.id for u in subject.units}
    paper_texts: list[str] = []   # every question already in this paper (AI must not repeat them)
    position = 0
    for sec in template.sections:
        count, marks, qtype = int(sec["count"]), int(sec["marks"]), sec.get("type") or "short"
        targets = distribute(count, mix)
        n_ai = round(count * max(0, min(100, ai_percent)) / 100)
        n_bank = count - n_ai

        candidates = (db.query(Question)
                      .filter(Question.subject_id == subject.id, Question.status == "approved",
                              Question.type == qtype, Question.marks == marks).all())
        candidates = [q for q in candidates if q.id not in exclude_ids
                      and (not unit_ids or q.unit_id in unit_ids)]
        chosen = pick_from_bank(candidates, n_bank, targets, unit_usage)
        exclude_ids.update(q.id for q in chosen)

        shortfall = count - len(chosen)  # AI makes up for AI share + any bank shortage
        if shortfall > 0:
            got = Counter(q.difficulty for q in chosen)
            ai_targets = {d: max(0, targets.get(d, 0) - got.get(d, 0)) for d in DIFFS}
            while sum(ai_targets.values()) > shortfall:
                k = max(ai_targets, key=ai_targets.get)
                ai_targets[k] -= 1
            while sum(ai_targets.values()) < shortfall:
                ai_targets["Medium"] += 1
            avoid = paper_texts + [q.text for q in chosen] + [q.text for q in candidates[:30]]
            # explicit unit plan: always give the next question to the least-used selected unit,
            # so every required unit (and its CO) is covered
            plan_usage = Counter({no: unit_usage[unit_id_by_no.get(no)] for no in (u["unit_no"] for u in unit_data)})
            unit_plan = []
            for _ in range(shortfall):
                no = min(plan_usage, key=lambda n: (plan_usage[n], n))
                unit_plan.append(no)
                plan_usage[no] += 1
            generated = ai.generate_questions(
                subject_code=subject.code, subject_name=subject.name, units=unit_data, cos=cos,
                qtype=qtype, marks=marks, count=shortfall, difficulty_targets=ai_targets, avoid=avoid,
                unit_plan=unit_plan)
            for g in generated:
                q = save_ai_question(db, subject, g, user)
                chosen.append(q)
                unit_usage[q.unit_id] += 1
                exclude_ids.add(q.id)

        for q in chosen:
            position += 1
            paper_texts.append(q.text)
            db.add(PaperQuestion(paper_id=paper.id, question_id=q.id, section=sec["name"],
                                 question_no=position, position=position, marks=marks))
    db.flush()
    db.refresh(paper)
    renumber(paper)
    # quality pass: replace accidental duplicates and draft answer keys for the AI questions
    try:
        fix_duplicates(db, paper, user)
        draft_missing_keys(db, paper, user)
    except ai.AIServiceError:
        pass  # the paper is still usable; faculty can run "Fix problems" later
    db.flush()
    db.refresh(paper)
    db.add(PaperVersion(paper_id=paper.id, version=1, snapshot=paper_snapshot(paper),
                        note=f"Generated (AI share {ai_percent}%)", changed_by=user.id))
    return paper


# ---------------------------------------------------------------- automatic quality fixes
def regenerate_slot(db: Session, paper: QuestionPaper, item: PaperQuestion, user: User,
                    unit_no: int | None = None) -> Question:
    """Replace one paper slot with a fresh AI question (same type/marks), optionally from another unit."""
    old = item.question
    target_no = unit_no or (old.unit.unit_no if old.unit else None)
    units, cos = subject_context(paper.subject, None)
    if target_no:
        units = [u for u in units if u["unit_no"] == target_no] or units
    generated = ai.generate_questions(
        subject_code=paper.subject.code, subject_name=paper.subject.name, units=units, cos=cos,
        qtype=old.type, marks=item.marks, count=1, difficulty_targets={old.difficulty: 1},
        avoid=[i.question.text for i in paper.items], unit_plan=[target_no] if target_no else None)
    q = save_ai_question(db, paper.subject, generated[0], user)
    item.question_id = q.id
    db.flush()
    db.refresh(item)
    return q


def fix_duplicates(db: Session, paper: QuestionPaper, user: User) -> int:
    """Regenerate the later question of every duplicate pair inside the paper."""
    questions = [it.question for it in paper.items]
    similarity_service.ensure_embeddings(db, questions)
    dup, _sim = similarity_service.thresholds(db)
    pairs = [p for p in similarity_service.pairwise_within(questions, dup, dup) if p["level"] == "duplicate"]
    by_qid = {it.question_id: it for it in paper.items}
    fixed = 0
    for p in pairs:
        it = by_qid.get(max(p["a"], p["b"])) or by_qid.get(p["b"])
        if it is None:
            continue
        regenerate_slot(db, paper, it, user)
        fixed += 1
    if fixed:
        db.refresh(paper)
        similarity_service.ensure_embeddings(db, [it.question for it in paper.items])
    return fixed


def draft_missing_keys(db: Session, paper: QuestionPaper, user: User) -> int:
    """Create DRAFT answer keys for questions without one (MCQs need no AI; others in batches of 5)."""
    missing = [it for it in paper.items if it.question.answer_key is None]
    made = 0
    pending = []
    for it in missing:
        q = it.question
        if q.type == "mcq" and q.options and q.correct_option is not None:
            db.add(AnswerKey(question_id=q.id, model_answer=f"({'abcdefgh'[q.correct_option]}) "
                                                              f"{q.options[q.correct_option]}",
                             marking_points=[{"point": "Correct option", "marks": q.marks}],
                             status="draft", source="AI", updated_by=user.id))
            made += 1
        else:
            pending.append(it)
    for i in range(0, len(pending), 10):
        batch = pending[i:i + 10]
        keys = ai.generate_answer_keys_batch(paper.subject.name, [
            {"no": it.question_no, "text": it.question.text, "type": it.question.type, "marks": it.marks}
            for it in batch])
        for it in batch:
            k = keys.get(it.question_no)
            if k:
                db.add(AnswerKey(question_id=it.question_id, model_answer=k.model_answer,
                                 marking_points=[p.model_dump() for p in k.marking_points],
                                 status="draft", source="AI", updated_by=user.id))
                made += 1
    db.flush()
    db.expire_all()
    return made


def fix_coverage(db: Session, paper: QuestionPaper, user: User) -> list[int]:
    """Bring missing required units into the paper by regenerating questions of over-used units."""
    rules = paper.template.rules or {}
    required = rules.get("required_units") or [u.unit_no for u in paper.subject.units]
    added = []
    for unit_no in required:
        db.refresh(paper)
        counts = Counter(it.question.unit.unit_no for it in paper.items if it.question.unit)
        if counts.get(unit_no):
            continue
        # take a slot from the most-used unit (prefer AI/draft questions, never the last of its unit)
        donors = sorted((it for it in paper.items if it.question.unit and counts[it.question.unit.unit_no] > 1),
                        key=lambda it: (-counts[it.question.unit.unit_no], it.question.status == "approved"))
        if not donors:
            break
        regenerate_slot(db, paper, donors[0], user, unit_no=unit_no)
        added.append(unit_no)
    return added


def auto_fix(db: Session, paper: QuestionPaper, user: User) -> dict:
    """Each step is saved as soon as it succeeds, so an AI limit half-way loses nothing."""
    result = {"units_added": [], "duplicates_replaced": 0, "answer_keys_drafted": 0, "stopped": None}
    steps = (("units_added", fix_coverage), ("duplicates_replaced", fix_duplicates),
             ("answer_keys_drafted", draft_missing_keys))
    for key, step in steps:
        try:
            db.refresh(paper)
            result[key] = step(db, paper, user)
            db.commit()
        except ai.AIServiceError as exc:
            db.rollback()
            result["stopped"] = str(exc)
            break
    db.refresh(paper)
    renumber(paper)
    return result


def approve_reviewed(db: Session, paper: QuestionPaper, user: User) -> dict:
    """Faculty confirms they reviewed every question: approve questions (with a CO) and their keys."""
    approved = keys = 0
    skipped = []
    for it in paper.items:
        q = it.question
        if not q.co_id:
            skipped.append(it.question_no)
            continue
        if q.status != "approved":
            q.status = "approved"
            approved += 1
        if q.answer_key and q.answer_key.status != "approved":
            q.answer_key.status = "approved"
            q.answer_key.updated_by = user.id
            keys += 1
    db.flush()
    return {"questions_approved": approved, "keys_approved": keys, "skipped_no_co": skipped}


def build_multi_set(db: Session, user: User, subject: Subject, template: ExamTemplate, exam_name: str,
                    unit_ids, difficulty_mix, ai_percent: int, sets: int, exam_date=None) -> list[QuestionPaper]:
    labels = "ABCD"[:max(1, min(4, sets))]
    group = uuid.uuid4().hex[:12]
    used: set[int] = set()
    papers = []
    for label in labels:
        p = build_paper(db, user, subject, template, exam_name, unit_ids, difficulty_mix, ai_percent,
                        set_label=label, group_code=group, exam_date=exam_date, exclude_ids=used)
        used.update(it.question_id for it in p.items)
        papers.append(p)
    return papers


# ---------------------------------------------------------------- validation wiring
def validate(db: Session, paper: QuestionPaper) -> dict:
    questions = [it.question for it in paper.items]
    similarity_service.ensure_embeddings(db, questions)
    dup, sim = similarity_service.thresholds(db)
    pairs = similarity_service.pairwise_within(questions, dup, sim)

    lookback = int(settings_service.get_float(db, "repeat_lookback_papers"))
    recent = (db.query(QuestionPaper)
              .filter(QuestionPaper.subject_id == paper.subject_id, QuestionPaper.status == "approved",
                      QuestionPaper.id != paper.id)
              .filter((QuestionPaper.group_code != paper.group_code) | (QuestionPaper.group_code.is_(None)))
              .order_by(QuestionPaper.approved_at.desc()).limit(lookback).all())
    used: dict[int, list[str]] = {}
    for rp in recent:
        for it in rp.items:
            used.setdefault(it.question_id, []).append(f"{rp.exam_name} (Set {rp.set_label})")
    repeats = [{"question_id": q.id, "papers": used[q.id]} for q in questions if q.id in used]

    items = [{
        "question_id": it.question_id, "section": it.section, "marks": it.marks, "type": it.question.type,
        "unit_no": it.question.unit.unit_no if it.question.unit else None,
        "difficulty": it.question.difficulty, "bloom_level": it.question.bloom_level,
        "co_code": it.question.co.co_code if it.question.co else None,
        "has_answer_key": it.question.answer_key is not None,
        "answer_key_approved": bool(it.question.answer_key and it.question.answer_key.status == "approved"),
        "status": it.question.status,
    } for it in paper.items]
    template = {"total_marks": paper.template.total_marks, "sections": paper.template.sections,
                "rules": paper.template.rules}
    required_units = [u.unit_no for u in paper.subject.units]
    cos = [c.co_code for c in paper.subject.course_outcomes]
    result = validation_service.validate_paper(
        template, items, required_units, cos, pairs, repeats,
        tolerance=settings_service.get_float(db, "mix_tolerance_percent"))
    result["similar_pairs"] = pairs
    result["repeats"] = repeats
    return result


# ---------------------------------------------------------------- export data
def export_data(db: Session, paper: QuestionPaper, with_keys: bool = False) -> dict:
    from . import qr_service
    from ..config import settings as app_settings

    cfg = settings_service.get_all(db)
    sections = []
    for sec in paper.template.sections:
        qs = []
        for it in paper.items:
            if it.section != sec["name"]:
                continue
            q = it.question
            entry = {"no": it.question_no, "text": q.text, "options": q.options if q.type == "mcq" else None,
                     "marks": it.marks, "co_code": q.co.co_code if q.co else None, "bloom_level": q.bloom_level}
            if with_keys:
                key: AnswerKey | None = q.answer_key
                if key:
                    entry["answer_key"] = {"model_answer": key.model_answer, "marking_points": key.marking_points}
                elif q.type == "mcq" and q.options and q.correct_option is not None:
                    entry["answer_key"] = {"model_answer": f"({'abcdefgh'[q.correct_option]}) "
                                                           f"{q.options[q.correct_option]}",
                                           "marking_points": [{"point": "Correct option", "marks": q.marks}]}
            qs.append(entry)
        sections.append({**sec, "questions": qs})
    verify_url = f"{app_settings.FRONTEND_URL}/verify/{paper.qr_token}" if paper.qr_token else None
    return {
        "college_name": cfg["college_name"], "college_address": cfg["college_address"],
        "department_name": cfg["department_name"],
        "subject_code": paper.subject.code, "subject_name": paper.subject.name,
        "semester": paper.subject.semester.name if paper.subject.semester else None,
        "exam_name": paper.exam_name, "exam_date": paper.exam_date, "set_label": paper.set_label,
        "multi_set": bool(paper.group_code),
        "duration_minutes": paper.template.duration_minutes, "total_marks": paper.template.total_marks,
        "instructions": paper.template.instructions, "sections": sections, "version": paper.version,
        "approved_by": paper.approver.name if paper.approver else None,
        "approved_at": paper.approved_at.strftime("%d-%m-%Y") if paper.approved_at else None,
        "verify_url": verify_url, "qr_png": qr_service.qr_png(verify_url) if verify_url else None,
    }


def get_paper_or_404(db: Session, paper_id: int) -> QuestionPaper:
    paper = db.get(QuestionPaper, paper_id)
    if not paper:
        raise HTTPException(404, "Question paper not found")
    return paper


def co_lookup(db: Session, subject_id: int) -> dict[str, CourseOutcome]:
    return {c.co_code: c for c in db.query(CourseOutcome).filter(CourseOutcome.subject_id == subject_id)}


def unit_topic_lookup(subject: Subject) -> tuple[dict[int, Unit], dict[tuple[int, str], Topic]]:
    units = {u.unit_no: u for u in subject.units}
    topics = {(u.unit_no, t.title.lower()): t for u in subject.units for t in u.topics}
    return units, topics
