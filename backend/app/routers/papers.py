"""Question papers: Module 4 (generation), 5 (validation), 6 (CO-PO mapping report),
8 (review & approval workflow), 17 (multi-set), 18 (export), 19 (QR authenticity)."""
import re
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Request
from ..odm import IntegrityError, Session

from ..auth.deps import STAFF, ensure_subject_access, require_role
from ..config import settings
from ..database import get_db
from ..models import (CoPoMatrix, ExamTemplate, ExportedFile, PaperQuestion, PaperVersion, ProgrammeOutcome,
                      Question, QuestionPaper, ReviewComment, Subject, User)
from ..schemas.requests import (BulkIdsIn, CommentIn, GenerateIn, ItemAddIn, ItemReplaceIn, ReorderIn, SubmitIn,
                                VersionNoteIn)
from ..services import export_service, paper_service, qr_service, settings_service, similarity_service
from ..services import gemini_service as ai
from ..services import blobstore
from ..services.audit import log_action
from ..utils.queries import department_subject_ids
from ..utils.time import iso, utcnow

router = APIRouter(prefix="/api/papers", tags=["Question papers"])
staff = require_role(*STAFF)
editors = require_role("admin", "faculty")
reviewers = require_role("admin", "reviewer")


def _paper(db: Session, paper_id: int, user: User) -> QuestionPaper:
    p = paper_service.get_paper_or_404(db, paper_id)
    ensure_subject_access(user, p.subject)
    return p


def _detail(db: Session, p: QuestionPaper) -> dict:
    d = paper_service.paper_summary(p)
    d["template"] = {"sections": p.template.sections, "instructions": p.template.instructions,
                     "rules": p.template.rules}
    d["validation_override"] = p.validation_override
    d["items"] = [{"item_id": it.id, "section": it.section, "question_no": it.question_no, "marks": it.marks,
                   "question": paper_service.question_dict(it.question)} for it in p.items]
    d["comments"] = [{"id": c.id, "user": c.user.name, "role": c.user.role, "comment": c.comment,
                      "action": c.action, "created_at": iso(c.created_at)}
                     for c in db.query(ReviewComment).filter(ReviewComment.paper_id == p.id)
                     .order_by(ReviewComment.created_at)]
    d["sets"] = []
    if p.group_code:
        d["sets"] = [{"id": s.id, "set_label": s.set_label, "status": s.status}
                     for s in db.query(QuestionPaper).filter(QuestionPaper.group_code == p.group_code)
                     .order_by(QuestionPaper.set_label)]
    return d


# ---------------------------------------------------------------- list / generate
@router.get("")
def list_papers(status: str | None = None, subject_id: int | None = None, db: Session = Depends(get_db),
                user: User = Depends(staff)):
    q = db.query(QuestionPaper)
    if user.role != "admin" and user.department_id:
        q = q.filter(QuestionPaper.subject_id.in_(department_subject_ids(db, user.department_id)))
    if status:
        q = q.filter(QuestionPaper.status == status)
    if subject_id:
        q = q.filter(QuestionPaper.subject_id == subject_id)
    return [paper_service.paper_summary(p) for p in q.order_by(QuestionPaper.created_at.desc()).limit(300)]


@router.post("/generate", status_code=201)
def generate(data: GenerateIn, request: Request, db: Session = Depends(get_db), user: User = Depends(editors)):
    subject = ensure_subject_access(user, db.get(Subject, data.subject_id))
    template = db.get(ExamTemplate, data.template_id)
    if not template:
        raise HTTPException(404, "Exam template not found")
    if data.difficulty_mix and abs(sum(data.difficulty_mix.values()) - 100) > 0.5:
        raise HTTPException(422, "Difficulty mix must add up to 100%")
    try:
        if data.sets > 1:
            papers = paper_service.build_multi_set(db, user, subject, template, data.exam_name, data.unit_ids,
                                                   data.difficulty_mix, data.ai_percent, data.sets, data.exam_date)
        else:
            papers = [paper_service.build_paper(db, user, subject, template, data.exam_name, data.unit_ids,
                                                data.difficulty_mix, data.ai_percent, exam_date=data.exam_date)]
        db.commit()
    except ai.AIServiceError:
        db.rollback()
        raise
    except HTTPException:
        db.rollback()
        raise
    for p in papers:
        log_action(db, user.id, "generate_paper", "paper", p.id,
                   {"set": p.set_label, "ai_percent": data.ai_percent}, request, commit=False)
    db.commit()
    ai_count = sum(1 for p in papers for it in p.items if it.question.source == "AI")
    return {"papers": [paper_service.paper_summary(p) for p in papers], "ai_questions": ai_count}


@router.get("/{paper_id}")
def get_paper(paper_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(staff)):
    p = _paper(db, paper_id, user)
    log_action(db, user.id, "view_paper", "paper", p.id, None, request)
    return _detail(db, p)


def _delete_problem(db: Session, p: QuestionPaper, user: User) -> str | None:
    """Why this user may NOT delete this paper (None = allowed).
    Draft / rejected: the setter, HOD or admin. Under review: HOD or admin (the setter withdraws it first).
    Approved (official, QR-verified): admin only. Never while an online test uses it (students' marks)."""
    from ..models import Test
    if db.query(Test).filter(Test.paper_id == p.id).count():
        return "An online test uses this paper. Delete the test first."
    if user.role == "faculty":
        if p.created_by != user.id:
            return "Only the setter, the HOD or the admin can delete this paper."
        if p.status == "under_review":
            return "It is under review. Withdraw it from review first."
        if p.status == "approved":
            return "Approved papers can only be deleted by the admin."
    if user.role == "reviewer" and p.status == "approved":
        return "Approved papers can only be deleted by the admin."
    return None


def _delete(db: Session, p: QuestionPaper) -> str | None:
    """Deletes the paper with its questions list, versions and review comments. Returns a reason when other
    records (students' practice papers, checked answer sheets) still use it."""
    try:
        db.delete(p)
        db.commit()
        return None
    except IntegrityError as exc:
        db.rollback()
        msg = str(exc)
        if "Practice" in msg:
            return "Students have practice papers made from this paper."
        if "ScriptCheck" in msg:
            return "Answer sheets were checked against this paper."
        return "Other records still use this paper."


@router.delete("/{paper_id}")
def delete_paper(paper_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(staff)):
    p = _paper(db, paper_id, user)
    if reason := _delete_problem(db, p, user):
        raise HTTPException(409 if "test" in reason or "use" in reason else 403, reason)
    title = f"{p.exam_name} (Set {p.set_label})"
    if reason := _delete(db, p):
        raise HTTPException(409, reason)
    log_action(db, user.id, "delete_paper", "paper", paper_id, {"paper": title}, request)
    return {"ok": True}


@router.post("/bulk-delete")
def bulk_delete_papers(data: BulkIdsIn, request: Request, db: Session = Depends(get_db),
                       user: User = Depends(staff)):
    """Deletes the selected papers that may be deleted; the others are listed with the reason."""
    deleted, skipped = [], []
    for pid in dict.fromkeys(data.ids):
        try:
            p = _paper(db, pid, user)
        except HTTPException as exc:
            skipped.append({"id": pid, "reason": exc.detail})
            continue
        name = f"{p.exam_name} (Set {p.set_label})"
        reason = _delete_problem(db, p, user) or _delete(db, p)
        if reason:
            skipped.append({"id": pid, "paper": name, "reason": reason})
        else:
            deleted.append(pid)
    log_action(db, user.id, "delete_papers", "paper", None, {"deleted": deleted, "skipped": len(skipped)}, request)
    return {"deleted": deleted, "skipped": skipped}


# ---------------------------------------------------------------- editing items
def _item(p: QuestionPaper, item_id: int) -> PaperQuestion:
    it = next((i for i in p.items if i.id == item_id), None)
    if not it:
        raise HTTPException(404, "Item not found in this paper")
    return it


def _section(p: QuestionPaper, name: str) -> dict:
    sec = next((s for s in p.template.sections if s["name"] == name), None)
    if not sec:
        raise HTTPException(422, f"Section '{name}' is not in the blueprint")
    return sec


def _check_question_for(p: QuestionPaper, q: Question | None, sec: dict):
    if not q or q.subject_id != p.subject_id:
        raise HTTPException(422, "Question not found in this subject")
    if any(i.question_id == q.id for i in p.items):
        raise HTTPException(409, "This question is already in the paper")
    if q.marks != int(sec["marks"]):
        raise HTTPException(422, f"{sec['name']} needs {sec['marks']}-mark questions")


@router.get("/{paper_id}/items/{item_id}/alternatives")
def alternatives(paper_id: int, item_id: int, db: Session = Depends(get_db), user: User = Depends(editors)):
    p = _paper(db, paper_id, user)
    it = _item(p, item_id)
    sec = _section(p, it.section)
    used = {i.question_id for i in p.items}
    qs = (db.query(Question).filter(Question.subject_id == p.subject_id, Question.marks == sec["marks"],
                                    Question.type == sec.get("type", it.question.type))
          .order_by(Question.status.desc(), Question.id.desc()).limit(200).all())
    same_unit = [q for q in qs if q.id not in used and q.unit_id == it.question.unit_id]
    others = [q for q in qs if q.id not in used and q.unit_id != it.question.unit_id]
    return [paper_service.question_dict(q, with_key=False) for q in (same_unit + others)[:60]]


@router.put("/{paper_id}/items/{item_id}")
def replace_item(paper_id: int, item_id: int, data: ItemReplaceIn, db: Session = Depends(get_db),
                 user: User = Depends(editors)):
    p = _paper(db, paper_id, user)
    paper_service.assert_editable(p, user)
    it = _item(p, item_id)
    _check_question_for(p, db.get(Question, data.question_id), _section(p, it.section))
    old = it.question_id
    it.question_id = data.question_id
    paper_service.save_version(db, p, user, f"Replaced Q{it.question_no} (#{old} -> #{data.question_id})")
    db.commit()
    return _detail(db, p)


@router.post("/{paper_id}/items/{item_id}/regenerate")
def regenerate_item(paper_id: int, item_id: int, db: Session = Depends(get_db), user: User = Depends(editors)):
    """Ask AI for a fresh question in the same slot (same type, marks, unit and difficulty)."""
    p = _paper(db, paper_id, user)
    paper_service.assert_editable(p, user)
    it = _item(p, item_id)
    paper_service.regenerate_slot(db, p, it, user)
    paper_service.draft_missing_keys(db, p, user)
    paper_service.save_version(db, p, user, f"AI regenerated Q{it.question_no}")
    db.commit()
    return _detail(db, p)


@router.post("/{paper_id}/items")
def add_item(paper_id: int, data: ItemAddIn, db: Session = Depends(get_db), user: User = Depends(editors)):
    p = _paper(db, paper_id, user)
    paper_service.assert_editable(p, user)
    sec = _section(p, data.section)
    _check_question_for(p, db.get(Question, data.question_id), sec)
    last = max([i.position for i in p.items if i.section == data.section] or [0])
    db.add(PaperQuestion(paper_id=p.id, question_id=data.question_id, section=data.section, question_no=0,
                         position=last + 1, marks=int(sec["marks"])))
    db.flush()
    db.refresh(p)
    paper_service.renumber(p)
    paper_service.save_version(db, p, user, f"Added question #{data.question_id} to {data.section}")
    db.commit()
    return _detail(db, p)


@router.delete("/{paper_id}/items/{item_id}")
def remove_item(paper_id: int, item_id: int, db: Session = Depends(get_db), user: User = Depends(editors)):
    p = _paper(db, paper_id, user)
    paper_service.assert_editable(p, user)
    it = _item(p, item_id)
    p.items.remove(it)
    db.flush()
    paper_service.renumber(p)
    paper_service.save_version(db, p, user, f"Removed question #{it.question_id}")
    db.commit()
    return _detail(db, p)


@router.put("/{paper_id}/reorder")
def reorder(paper_id: int, data: ReorderIn, db: Session = Depends(get_db), user: User = Depends(editors)):
    p = _paper(db, paper_id, user)
    paper_service.assert_editable(p, user)
    pos = {iid: i for i, iid in enumerate(data.item_ids)}
    for it in p.items:
        if it.id in pos:
            it.position = pos[it.id]
    paper_service.renumber(p)
    paper_service.save_version(db, p, user, "Reordered questions")
    db.commit()
    return _detail(db, p)


@router.post("/{paper_id}/auto-fix")
def auto_fix(paper_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(editors)):
    """One click: cover missing units/COs, replace duplicate questions, draft missing answer keys (AI)."""
    p = _paper(db, paper_id, user)
    paper_service.assert_editable(p, user)
    result = paper_service.auto_fix(db, p, user)
    paper_service.save_version(db, p, user, "Auto-fix: " + ", ".join(
        f"{k.replace('_', ' ')} {v if not isinstance(v, list) else len(v)}" for k, v in result.items()))
    db.commit()
    log_action(db, user.id, "auto_fix_paper", "paper", p.id, result, request)
    detail = _detail(db, p)
    detail["fix_result"] = result
    detail["validation"] = paper_service.validate(db, p)
    return detail


@router.post("/{paper_id}/approve-reviewed")
def approve_reviewed(paper_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(editors)):
    """The setter confirms they reviewed all questions and answer keys of this paper."""
    p = _paper(db, paper_id, user)
    paper_service.assert_editable(p, user)
    result = paper_service.approve_reviewed(db, p, user)
    paper_service.save_version(db, p, user, f"Setter approved {result['questions_approved']} reviewed question(s)")
    db.commit()
    log_action(db, user.id, "approve_reviewed_questions", "paper", p.id, result, request)
    detail = _detail(db, p)
    detail["approve_result"] = result
    return detail


@router.post("/{paper_id}/versions")
def save_named_version(paper_id: int, data: VersionNoteIn, db: Session = Depends(get_db),
                       user: User = Depends(editors)):
    p = _paper(db, paper_id, user)
    paper_service.assert_editable(p, user)
    paper_service.save_version(db, p, user, data.note)
    db.commit()
    return {"version": p.version}


# ---------------------------------------------------------------- M5 validation / M16 similarity
@router.get("/{paper_id}/validate")
def validate(paper_id: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    return paper_service.validate(db, _paper(db, paper_id, user))


@router.get("/{paper_id}/similarity")
def paper_similarity(paper_id: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    """For each question in the paper, find similar questions elsewhere in the bank."""
    p = _paper(db, paper_id, user)
    bank = db.query(Question).filter(Question.subject_id == p.subject_id).all()
    similarity_service.ensure_embeddings(db, bank)
    dup, sim = similarity_service.thresholds(db)
    in_paper = {it.question_id for it in p.items}
    out = []
    for it in p.items:
        q = it.question
        cands = [{"id": b.id, "text": b.text, "vector": b.embedding["v"], "status": b.status}
                 for b in bank if b.id not in in_paper and b.embedding
                 and q.embedding and b.embedding.get("m") == q.embedding.get("m")]
        matches = similarity_service.compare(q.text, q.embedding["v"], cands, dup, sim, 3) if q.embedding else []
        if matches:
            out.append({"item_id": it.id, "question_no": it.question_no, "question_id": q.id, "matches": matches})
    return out


# ---------------------------------------------------------------- M8 workflow
def _comment(db, p, user, text, action):
    db.add(ReviewComment(paper_id=p.id, user_id=user.id, comment=text, action=action))


@router.post("/{paper_id}/submit")
def submit_for_review(paper_id: int, data: SubmitIn, request: Request, db: Session = Depends(get_db),
                      user: User = Depends(editors)):
    p = _paper(db, paper_id, user)
    paper_service.assert_editable(p, user)
    result = paper_service.validate(db, p)
    if not result["passed"]:
        if not (data.override_reason and len(data.override_reason.strip()) >= 10):
            raise HTTPException(422, "Validation has failed checks. Fix them, or give an override "
                                     "justification (at least 10 characters).")
        p.validation_override = data.override_reason.strip()
        log_action(db, user.id, "validation_override", "paper", p.id,
                   {"reason": p.validation_override,
                    "failed": [c["label"] for c in result["checks"] if c["status"] == "fail"]}, request,
                   commit=False)
    p.status = "under_review"
    from ..services.notify import notify, staff_ids
    notify(db, staff_ids(db, ("reviewer", "admin"), p.subject.department_id), "review",
           f"Paper to review: {p.exam_name} (Set {p.set_label})",
           f"{p.subject.code} - {p.subject.name}, submitted by {user.name}.", f"/papers/{p.id}", exclude=user.id)
    _comment(db, p, user, "Submitted for review" + (f" (override: {p.validation_override})"
                                                    if not result["passed"] else ""), "submit")
    paper_service.save_version(db, p, user, "Submitted for review")
    db.commit()
    log_action(db, user.id, "submit_paper", "paper", p.id, None, request)
    return _detail(db, p)


@router.post("/{paper_id}/comment")
def add_comment(paper_id: int, data: CommentIn, db: Session = Depends(get_db), user: User = Depends(staff)):
    p = _paper(db, paper_id, user)
    _comment(db, p, user, data.comment, "comment")
    db.commit()
    return _detail(db, p)


@router.post("/{paper_id}/approve")
def approve(paper_id: int, request: Request, data: CommentIn | None = None, db: Session = Depends(get_db),
            user: User = Depends(reviewers)):
    p = _paper(db, paper_id, user)
    if p.status != "under_review":
        raise HTTPException(409, "Only papers under review can be approved")
    if p.created_by == user.id:
        raise HTTPException(403, "You cannot approve a paper you created")
    drafts = [it.question_no for it in p.items if it.question.status != "approved"]
    if drafts:
        raise HTTPException(422, f"Questions {drafts} are still drafts. The setter must approve them first.")
    p.status = "approved"
    p.approved_by, p.approved_at = user.id, utcnow()
    p.qr_token = qr_service.new_token()
    snapshot = paper_service.paper_snapshot(p)
    p.content_hash = qr_service.content_hash(snapshot)
    _comment(db, p, user, (data.comment if data else None) or "Approved", "approve")
    from ..services.notify import notify
    notify(db, [p.created_by], "approved", f"Approved: {p.exam_name} (Set {p.set_label})",
           f"{user.name} approved the paper. You can now export it and schedule tests.", f"/papers/{p.id}")
    paper_service.save_version(db, p, user, "Approved")
    db.commit()
    log_action(db, user.id, "approve_paper", "paper", p.id, {"hash": p.content_hash}, request)
    return _detail(db, p)


@router.post("/{paper_id}/reject")
def reject(paper_id: int, data: CommentIn, request: Request, db: Session = Depends(get_db),
           user: User = Depends(reviewers)):
    p = _paper(db, paper_id, user)
    if p.status != "under_review":
        raise HTTPException(409, "Only papers under review can be rejected")
    p.status = "rejected"
    _comment(db, p, user, data.comment, "reject")
    from ..services.notify import notify
    notify(db, [p.created_by], "rejected", f"Changes requested: {p.exam_name} (Set {p.set_label})",
           f"{user.name}: {data.comment[:300]}", f"/papers/{p.id}")
    paper_service.save_version(db, p, user, "Rejected: " + data.comment[:200])
    db.commit()
    log_action(db, user.id, "reject_paper", "paper", p.id, {"reason": data.comment}, request)
    return _detail(db, p)


@router.post("/{paper_id}/withdraw")
def withdraw(paper_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(editors)):
    """The setter pulls a paper back from review (before the HOD decides) to correct it."""
    p = _paper(db, paper_id, user)
    if p.status != "under_review":
        raise HTTPException(409, "Only papers under review can be withdrawn")
    if user.role == "faculty" and p.created_by != user.id:
        raise HTTPException(403, "Only the setter can withdraw this paper")
    p.status = "draft"
    p.validation_override = None
    _comment(db, p, user, "Withdrawn from review by the setter for corrections", "reopen")
    paper_service.save_version(db, p, user, "Withdrawn from review")
    db.commit()
    log_action(db, user.id, "withdraw_paper", "paper", p.id, None, request)
    return _detail(db, p)


@router.post("/{paper_id}/reopen")
def reopen(paper_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(editors)):
    p = _paper(db, paper_id, user)
    if p.status != "rejected":
        raise HTTPException(409, "Only rejected papers can be reopened")
    if user.role == "faculty" and p.created_by != user.id:
        raise HTTPException(403, "Only the setter can reopen this paper")
    p.status = "draft"
    p.validation_override = None
    _comment(db, p, user, "Reopened for corrections", "reopen")
    db.commit()
    log_action(db, user.id, "reopen_paper", "paper", p.id, None, request)
    return _detail(db, p)


@router.post("/{paper_id}/release")
def toggle_release(paper_id: int, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(require_role("admin", "reviewer", "faculty"))):
    """Release an approved paper to students as a 'previous paper' (after the exam is over)."""
    p = _paper(db, paper_id, user)
    if p.status != "approved":
        raise HTTPException(409, "Only approved papers can be released")
    p.released = not p.released
    db.commit()
    log_action(db, user.id, "release_paper" if p.released else "unrelease_paper", "paper", p.id, None, request)
    return {"released": p.released}


# ---------------------------------------------------------------- versions & diff
@router.get("/{paper_id}/versions")
def versions(paper_id: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    _paper(db, paper_id, user)
    rows = (db.query(PaperVersion).filter(PaperVersion.paper_id == paper_id)
            .order_by(PaperVersion.id.desc()).all())
    return [{"id": v.id, "version": v.version, "note": v.note, "changed_by": v.user.name if v.user else None,
             "changed_at": iso(v.changed_at), "question_count": len(v.snapshot.get("questions", []))}
            for v in rows]


@router.get("/{paper_id}/versions/diff")
def diff_versions(paper_id: int, a: int, b: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    """Compare two version snapshots (by PaperVersion id) slot by slot."""
    _paper(db, paper_id, user)
    va, vb = db.get(PaperVersion, a), db.get(PaperVersion, b)
    if not va or not vb or va.paper_id != paper_id or vb.paper_id != paper_id:
        raise HTTPException(404, "Version not found")

    def key(q):
        return (q["section"], q["question_no"])

    qa = {key(q): q for q in va.snapshot["questions"]}
    qb = {key(q): q for q in vb.snapshot["questions"]}
    rows = []
    for k in sorted(set(qa) | set(qb), key=lambda x: (x[0], x[1])):
        x, y = qa.get(k), qb.get(k)
        if x and y:
            change = "same" if (x["question_id"] == y["question_id"] and x["text"] == y["text"]
                                and x["marks"] == y["marks"]) else "changed"
        else:
            change = "added" if y else "removed"
        rows.append({"section": k[0], "question_no": k[1], "change": change,
                     "old": x["text"] if x else None, "new": y["text"] if y else None})
    return {"a": {"version": va.version, "note": va.note}, "b": {"version": vb.version, "note": vb.note},
            "rows": rows, "changed": sum(1 for r in rows if r["change"] != "same")}


# ---------------------------------------------------------------- M6 CO-PO mapping report
def copo_mapping(db: Session, p: QuestionPaper) -> dict:
    from ..services.attainment_service import paper_copo_mapping
    cos = [c.co_code for c in p.subject.course_outcomes]
    pos = [po.po_code for po in db.query(ProgrammeOutcome)
           .filter(ProgrammeOutcome.programme_id == p.subject.programme_id).all()]
    pos.sort(key=lambda c: (c.startswith("PSO"), int(re.sub(r"\D", "", c) or 0)))
    co_ids = {c.id: c.co_code for c in p.subject.course_outcomes}
    po_ids = {po.id: po.po_code for po in db.query(ProgrammeOutcome)
              .filter(ProgrammeOutcome.programme_id == p.subject.programme_id)}
    matrix = [{"co_code": co_ids[m.co_id], "po_code": po_ids[m.po_id], "strength": m.strength}
              for m in db.query(CoPoMatrix).filter(CoPoMatrix.co_id.in_(list(co_ids) or [0]))
              if m.po_id in po_ids]
    items = [{"question_no": it.question_no, "section": it.section, "marks": it.marks, "text": it.question.text,
              "co_code": it.question.co.co_code if it.question.co else None} for it in p.items]
    result = paper_copo_mapping(items, cos, matrix, pos)
    result["questions"] = [{**i, "difficulty": it.question.difficulty, "bloom_level": it.question.bloom_level,
                            "unit_no": it.question.unit.unit_no if it.question.unit else None}
                           for i, it in zip(items, p.items)]
    result["matrix"] = matrix
    result["cos"] = [{"co_code": c.co_code, "description": c.description} for c in p.subject.course_outcomes]
    result["pos"] = pos
    return result


@router.get("/{paper_id}/co-po")
def copo_report(paper_id: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    return copo_mapping(db, _paper(db, paper_id, user))


@router.get("/{paper_id}/compare-sets")
def compare_sets(paper_id: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    """Module 17: side-by-side comparison of Sets A-D generated from the same blueprint."""
    p = _paper(db, paper_id, user)
    sets = ([s for s in db.query(QuestionPaper).filter(QuestionPaper.group_code == p.group_code)
             .order_by(QuestionPaper.set_label)] if p.group_code else [p])
    rows = []
    all_ids: list[set] = []
    for s in sets:
        qs = [it.question for it in s.items]
        all_ids.append({q.id for q in qs})
        total = sum(it.marks for it in s.items) or 1
        diff = Counter()
        co = Counter()
        units = Counter()
        for it in s.items:
            diff[it.question.difficulty] += it.marks
            co[it.question.co.co_code if it.question.co else "None"] += it.marks
            units[it.question.unit.unit_no if it.question.unit else 0] += 1
        v = paper_service.validate(db, s)
        rows.append({"id": s.id, "set_label": s.set_label, "status": s.status,
                     "questions": len(s.items), "marks_listed": sum(it.marks for it in s.items),
                     "difficulty_percent": {k: round(x * 100 / total) for k, x in diff.items()},
                     "co_marks": dict(sorted(co.items())), "unit_counts": {str(k): n for k, n in sorted(units.items())},
                     "validation": v["summary"]})
    shared = 0
    for i in range(len(all_ids)):
        for j in range(i + 1, len(all_ids)):
            shared += len(all_ids[i] & all_ids[j])
    return {"sets": rows, "shared_questions": shared}


# ---------------------------------------------------------------- M18 export / M9 storage
def _store(db: Session, p: QuestionPaper | None, user: User, kind: str, fmt: str, content: bytes,
           name: str) -> ExportedFile:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", name)[:150]
    path = settings.EXPORT_DIR / f"{utcnow():%Y%m%d%H%M%S}_{safe}"
    blobstore.save(db, path, content)
    f = ExportedFile(paper_id=p.id if p else None, kind=kind, fmt=fmt, file_name=safe, file_path=str(path),
                     created_by=user.id)
    db.add(f)
    db.commit()
    return f


@router.post("/{paper_id}/export")
def export(paper_id: int, request: Request, kind: str = "paper", fmt: str = "pdf",
           db: Session = Depends(get_db), user: User = Depends(staff)):
    p = _paper(db, paper_id, user)
    if kind not in ("paper", "answer_key", "copo_report") or fmt not in ("pdf", "docx"):
        raise HTTPException(422, "kind must be paper/answer_key/copo_report and fmt pdf/docx")
    if kind in ("paper", "answer_key") and p.status != "approved":
        raise HTTPException(409, "Only approved papers can be exported in the final format. "
                                 "Use the preview while drafting.")
    base = f"{p.subject.code}_{p.exam_name}_Set{p.set_label}_v{p.version}"
    if kind == "copo_report":
        if fmt != "pdf":
            raise HTTPException(422, "The CO-PO report is available as PDF")
        rep = copo_mapping(db, p)
        college = settings_service.get_all(db)
        content = export_service.build_report_pdf(
            "CO-PO Mapping Report", [f"{p.subject.code} - {p.subject.name}",
                                     f"{p.exam_name} (Set {p.set_label}), Version {p.version}"],
            [{"heading": "Question-wise mapping", "columns": ["Q", "Section", "CO", "Marks", "Unit", "Difficulty",
                                                              "Bloom"],
              "rows": [[q["question_no"], q["section"], q["co_code"] or "-", q["marks"], q["unit_no"] or "-",
                        q["difficulty"], q["bloom_level"]] for q in rep["questions"]]},
             {"heading": "CO-wise marks distribution", "columns": ["CO", "Questions", "Marks", "Weight %"],
              "rows": [[r["co_code"], ", ".join(r["questions"]) or "-", r["marks"], r["weight_percent"]]
                       for r in rep["co_rows"]]},
             {"heading": "PO coverage (via CO-PO matrix)", "columns": ["PO", "Linked COs", "Covered COs",
                                                                         "Coverage score"],
              "rows": [[r["po_code"], ", ".join(r["linked_cos"]) or "-", ", ".join(r["covered_cos"]) or "-",
                        r["coverage_score"]] for r in rep["po_rows"]]}],
            college,
            chart_png=export_service.bar_chart_png([r["co_code"] for r in rep["co_rows"]],
                                                   [r["weight_percent"] for r in rep["co_rows"]],
                                                   "Marks weight per CO", "% of marks"))
        f = _store(db, p, user, kind, "pdf", content, base + "_COPO.pdf")
    else:
        data = paper_service.export_data(db, p, with_keys=(kind == "answer_key"))
        builder = {("paper", "pdf"): export_service.build_paper_pdf,
                   ("paper", "docx"): export_service.build_paper_docx,
                   ("answer_key", "pdf"): export_service.build_answer_key_pdf,
                   ("answer_key", "docx"): export_service.build_answer_key_docx}[(kind, fmt)]
        content = builder(data)
        suffix = "_AnswerKey" if kind == "answer_key" else ""
        f = _store(db, p, user, kind, fmt, content, f"{base}{suffix}.{fmt}")
    log_action(db, user.id, "export", "document", f.id, {"paper": p.id, "kind": kind, "fmt": fmt}, request)
    return {"document_id": f.id, "file_name": f.file_name}


@router.get("/{paper_id}/preview")
def preview(paper_id: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    """Draft preview (works for any status) returned as a PDF stream, not stored."""
    from fastapi.responses import Response
    p = _paper(db, paper_id, user)
    data = paper_service.export_data(db, p)
    data["exam_name"] = f"{data['exam_name']} [DRAFT PREVIEW]" if p.status != "approved" else data["exam_name"]
    return Response(export_service.build_paper_pdf(data), media_type="application/pdf")
