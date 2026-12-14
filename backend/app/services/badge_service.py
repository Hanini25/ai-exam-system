"""New feature: student progress (scores over time, unit strengths, practice streak) and achievement badges.

Badges are awarded automatically from the student's own data (released test results and practice papers);
a notification is sent when a new badge is earned.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from ..models import Badge, PracticePaper, Test, TestAttempt, User
from ..odm import IntegrityError, Session
from ..utils.time import iso

BADGES = [
    # code, icon, title, description, target (for the progress bar)
    ("first_test", "🎯", "First Step", "Submit your first online test", 1),
    ("practice_1", "✏️", "Warm Up", "Finish your first AI practice paper", 1),
    ("practice_5", "📚", "Practice Makes Perfect", "Finish 5 practice papers", 5),
    ("practice_20", "🏋️", "Practice Pro", "Finish 20 practice papers", 20),
    ("streak_3", "🔥", "On a Roll", "Practise on 3 days in a row", 3),
    ("streak_7", "⚡", "Week Warrior", "Practise on 7 days in a row", 7),
    ("score_80", "⭐", "High Achiever", "Score 80% or more in a test or practice paper", 80),
    ("perfect", "💯", "Perfect Paper", "Score 100% in a practice paper of 10+ marks", 100),
    ("explorer", "🧭", "Syllabus Explorer", "Practise every unit of a subject", 1),
    ("co_master", "🎓", "CO Master", "Reach 70% or more in every CO of a subject (released results)", 1),
    ("rising_star", "🚀", "Rising Star", "Improve by 20 points from your first to your latest practice in a subject", 20),
]
BADGE_INFO = {b[0]: b for b in BADGES}


def _pct(score, total) -> float | None:
    return round(100 * float(score) / float(total), 1) if total else None


def _practice_rows(db: Session, user: User) -> list[PracticePaper]:
    return (db.query(PracticePaper).filter(PracticePaper.student_id == user.id, PracticePaper.status == "submitted")
            .order_by(PracticePaper.submitted_at).all())


def _test_rows(db: Session, user: User) -> list[dict]:
    released = {t.id: t for t in db.query(Test).filter(Test.results_released.is_(True))}
    out = []
    for a in db.query(TestAttempt).filter(TestAttempt.student_id == user.id, TestAttempt.submitted_at.isnot(None)) \
            .order_by(TestAttempt.submitted_at):
        t = released.get(a.test_id)
        if not t or a.total_marks is None:
            continue
        maximum = sum(x.question.marks for x in a.answers if x.question) or None
        out.append({"title": t.title, "subject_id": t.subject_id, "date": a.submitted_at, "score": a.total_marks,
                    "max": maximum, "percent": _pct(a.total_marks, maximum)})
    return out


def _streaks(days: set[date]) -> tuple[int, int]:
    """(current streak ending today or yesterday, best streak)."""
    if not days:
        return 0, 0
    best = run = 0
    prev = None
    for d in sorted(days):
        run = run + 1 if prev and (d - prev).days == 1 else 1
        best = max(best, run)
        prev = d
    today = date.today()
    cur = 0
    d = today if today in days else today - timedelta(days=1)
    while d in days:
        cur += 1
        d -= timedelta(days=1)
    return cur, best


def progress(db: Session, user: User) -> dict:
    from ..routers.analytics import my_performance
    practice = _practice_rows(db, user)
    tests = _test_rows(db, user)
    perf = my_performance(db, user) if user.role == "student" else {"unit_wise": [], "co_wise": []}

    timeline = [{"date": iso(t["date"]), "label": t["title"], "kind": "test", "percent": t["percent"]}
                for t in tests if t["percent"] is not None]
    unit_scores: dict[tuple[int, int], list[float]] = defaultdict(list)  # (subject, unit) -> % per question
    units_practised: dict[int, set[int]] = defaultdict(set)
    per_subject: dict[int, list[float]] = defaultdict(list)
    for p in practice:
        pct = _pct(p.score or 0, p.total_marks)
        timeline.append({"date": iso(p.submitted_at), "label": f"Practice · {p.subject.code if p.subject else ''}",
                         "kind": "practice", "percent": pct, "subject_id": p.subject_id})
        per_subject[p.subject_id].append(pct or 0)
        for q in p.questions or []:
            res = (p.results or {}).get(str(q.get("no")), {})
            if q.get("unit_no"):
                units_practised[p.subject_id].add(q["unit_no"])
                if q.get("marks"):
                    unit_scores[(p.subject_id, q["unit_no"])].append(100 * float(res.get("awarded", 0)) / q["marks"])
    timeline.sort(key=lambda x: x["date"] or "")

    days = {p.submitted_at.date() for p in practice if p.submitted_at}
    days |= {t["date"].date() for t in tests}
    streak, best_streak = _streaks(days)

    from ..models import Subject
    subjects = {s.id: s for s in db.query(Subject).filter(Subject.id.in_(list({k[0] for k in unit_scores})))}
    practice_units = [{"subject": subjects[s].code if s in subjects else s, "unit_no": u,
                       "percent": round(sum(v) / len(v), 1), "questions": len(v)}
                      for (s, u), v in sorted(unit_scores.items())]
    percents = [x["percent"] for x in timeline if x["percent"] is not None]
    stats = {"tests_taken": len(tests), "practice_done": len(practice),
             "average_percent": round(sum(percents) / len(percents), 1) if percents else None,
             "best_percent": max(percents) if percents else None,
             "current_streak": streak, "best_streak": best_streak, "active_days": len(days)}

    # ---- badge rules
    earned_now: dict[str, str] = {}
    values = {
        "first_test": len(tests), "practice_1": len(practice), "practice_5": len(practice),
        "practice_20": len(practice), "streak_3": best_streak, "streak_7": best_streak,
        "score_80": max(percents) if percents else 0,
        "perfect": max([_pct(p.score or 0, p.total_marks) or 0 for p in practice if (p.total_marks or 0) >= 10],
                       default=0),
    }
    explorer = 0
    for sid, done in units_practised.items():
        s = subjects.get(sid) or db.get(Subject, sid)
        if s and s.units and {u.unit_no for u in s.units} <= done:
            explorer = 1
    values["explorer"] = explorer
    cos = perf.get("co_wise") or []
    values["co_master"] = 1 if cos and all((c.get("average_percent") or 0) >= 70 for c in cos) else 0
    values["rising_star"] = max([v[-1] - v[0] for v in per_subject.values() if len(v) >= 2], default=0)
    for code, _icon, _title, _desc, target in BADGES:
        if values.get(code, 0) >= target:
            earned_now[code] = code

    have = {b.code: b for b in db.query(Badge).filter(Badge.student_id == user.id)}
    new = []
    if user.role == "student":
        for code in earned_now:
            if code in have:
                continue
            _c, icon, title, desc, _t = BADGE_INFO[code]
            b = Badge(student_id=user.id, code=code, title=title, description=desc, icon=icon)
            db.add(b)
            try:
                db.flush()
            except IntegrityError:
                db.rollback()
                continue
            have[code] = b
            new.append(code)
        if new:
            from .notify import notify
            for code in new:
                notify(db, [user.id], "badge", f"New badge: {BADGE_INFO[code][1]} {BADGE_INFO[code][2]}",
                       BADGE_INFO[code][3], "/progress")
            db.commit()

    badges = []
    for code, icon, title, desc, target in BADGES:
        b = have.get(code)
        badges.append({"code": code, "icon": icon, "title": title, "description": desc, "earned": bool(b),
                       "earned_at": iso(b.earned_at) if b else None,
                       "progress": min(1.0, round(float(values.get(code, 0)) / target, 2)) if target else 0})
    return {"student": {"id": user.id, "name": user.name, "register_no": user.register_no},
            "stats": stats, "timeline": timeline[-40:], "unit_wise": perf.get("unit_wise", []),
            "co_wise": cos, "practice_units": practice_units, "weak_topics": perf.get("weak_topics", []),
            "badges": badges, "new_badges": new, "earned_count": sum(1 for b in badges if b["earned"])}
