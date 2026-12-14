"""Module 16: Semantic Similarity Checker.

Finds reworded or repeated questions (not only exact duplicates) using embeddings
and cosine similarity, plus a normalised exact-text check.
"""
from __future__ import annotations

import re

from typing import TYPE_CHECKING

import numpy as np

from . import gemini_service as ai

if TYPE_CHECKING:  # imported only for type hints so the pure functions can be unit tested alone
    from .odm import Session


# ------------------------------------------------------------------ pure functions (unit tested)
def normalise_text(text: str) -> str:
    text = re.sub(r"\[mock ai\]", "", text.lower())
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def cosine(a: list[float], b: list[float]) -> float:
    va, vb = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if va.shape != vb.shape:
        return 0.0
    na, nb = np.linalg.norm(va), np.linalg.norm(vb)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(va, vb) / (na * nb))


def classify_score(score: float, exact: bool, dup_th: float, sim_th: float) -> str | None:
    if exact or score >= dup_th:
        return "duplicate"
    if score >= sim_th:
        return "similar"
    return None


def compare(text: str, vector: list[float], candidates: list[dict], dup_th: float, sim_th: float,
            limit: int = 5) -> list[dict]:
    """candidates: [{"id", "text", "vector", ...extra}] -> sorted matches above sim_th."""
    norm = normalise_text(text)
    matches = []
    for c in candidates:
        exact = normalise_text(c["text"]) == norm
        score = 1.0 if exact else cosine(vector, c["vector"])
        level = classify_score(score, exact, dup_th, sim_th)
        if level:
            extra = {k: v for k, v in c.items() if k != "vector"}
            matches.append({**extra, "score": round(score, 3), "level": level, "exact": exact})
    matches.sort(key=lambda m: m["score"], reverse=True)
    return matches[:limit]


# ------------------------------------------------------------------ database helpers
def ensure_embeddings(db: Session, questions: list) -> None:
    """Compute and store embeddings for questions that have none (or from another model)."""
    model = ai.embedding_model_name()
    missing = [q for q in questions if not q.embedding or q.embedding.get("m") != model]
    if not missing:
        return
    used_model, vectors = ai.embed_texts([normalise_text(q.text) or q.text for q in missing])
    for q, v in zip(missing, vectors):
        q.embedding = {"m": used_model, "v": v}
    db.commit()


def thresholds(db: Session) -> tuple[float, float]:
    from . import settings_service
    return (settings_service.get_float(db, "similarity_duplicate"),
            settings_service.get_float(db, "similarity_similar"))


def check_text(db: Session, subject_id: int, text: str, exclude_ids: set[int] | None = None,
               limit: int = 5) -> list[dict]:
    """Compare free text with the subject's question bank (incl. questions used in past papers)."""
    from ..models import PaperQuestion, Question, QuestionPaper

    exclude_ids = exclude_ids or set()
    bank = [q for q in db.query(Question).filter(Question.subject_id == subject_id).all()
            if q.id not in exclude_ids]
    if not bank:
        return []
    ensure_embeddings(db, bank)
    model = bank[0].embedding["m"] if bank[0].embedding else ai.embedding_model_name()
    _, vecs = ai.embed_texts([normalise_text(text) or text]) if model != ai.LOCAL_EMBED_MODEL \
        else (model, [ai.local_embedding(normalise_text(text) or text)])
    vector = vecs[0]

    used_in = {}
    approved = {p.id: p for p in db.query(QuestionPaper).filter(QuestionPaper.status == "approved",
                                                                  QuestionPaper.subject_id == subject_id)}
    if approved:
        for it in db.query(PaperQuestion).filter(PaperQuestion.paper_id.in_(list(approved))):
            p = approved[it.paper_id]
            used_in.setdefault(it.question_id, []).append(f"{p.exam_name} (Set {p.set_label})")

    candidates = [{"id": q.id, "text": q.text, "vector": q.embedding["v"], "status": q.status,
                   "used_in_papers": used_in.get(q.id, [])}
                  for q in bank if q.embedding and q.embedding.get("m") == model]
    dup, sim = thresholds(db)
    return compare(text, vector, candidates, dup, sim, limit)


def pairwise_within(questions: list, dup_th: float, sim_th: float) -> list[dict]:
    """Find similar pairs among questions (they must already have embeddings).
    Uses one numpy matrix multiplication, so it stays fast even for large banks."""
    pairs: dict[tuple[int, int], dict] = {}
    # exact (normalised) duplicates
    seen: dict[str, int] = {}
    for q in questions:
        key = normalise_text(q.text)
        if key in seen:
            a, b = sorted((seen[key], q.id))
            pairs[(a, b)] = {"a": a, "b": b, "score": 1.0, "level": "duplicate"}
        else:
            seen[key] = q.id
    # semantic near-duplicates, grouped by embedding model
    groups: dict[str, list] = {}
    for q in questions:
        if q.embedding and q.embedding.get("v"):
            groups.setdefault(q.embedding.get("m"), []).append(q)
    for qs in groups.values():
        if len(qs) < 2:
            continue
        m = np.asarray([q.embedding["v"] for q in qs], dtype=float)
        norms = np.linalg.norm(m, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        m = m / norms
        sims = m @ m.T
        idx_i, idx_j = np.where(np.triu(sims, k=1) >= sim_th)
        for i, j in zip(idx_i.tolist(), idx_j.tolist()):
            a, b = sorted((qs[i].id, qs[j].id))
            if (a, b) in pairs:
                continue
            score = float(sims[i, j])
            pairs[(a, b)] = {"a": a, "b": b, "score": round(score, 3),
                             "level": classify_score(score, False, dup_th, sim_th)}
    return list(pairs.values())
