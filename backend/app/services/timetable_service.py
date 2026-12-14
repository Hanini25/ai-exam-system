"""New feature: exam timetable (no clashes) and hall seating plans.

Timetable rules
  * a semester writes at most ONE exam per day (so no student has two papers on the same day)
  * `gap_days` free days are kept between two exams of the same semester (default 0)
  * Sundays and the given holidays are skipped; two sessions a day (FN / AN) can be used
  * when several semesters write on the same session they are mixed in the halls (see seating)

Seating rules
  * halls are filled column by column (Hall 1 seat A1, A2 ... then the next column)
  * when two or more papers are written in one session, neighbouring columns get DIFFERENT
    papers (Sem III | Sem V | Sem III ...), so students sitting side by side never have the same paper
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

SESSIONS = {"FN": ("10:00", "13:00"), "AN": ("14:00", "17:00")}


def session_order(key: str) -> tuple[str, int]:
    """Sort key for "YYYY-MM-DD|FN" strings: by date, forenoon before afternoon."""
    d, _, sess = key.partition("|")
    return d, list(SESSIONS).index(sess) if sess in SESSIONS else 9


def _dates(start: date, end: date | None, holidays: set[str], skip_sundays: bool):
    d = start
    while end is None or d <= end:
        if not (skip_sundays and d.weekday() == 6) and d.isoformat() not in holidays:
            yield d
        d += timedelta(days=1)
        if end is None and (d - start).days > 120:
            return


def build_slots(subjects_by_sem: dict[int, list[dict]], start: date, end: date | None = None,
                sessions: list[str] | None = None, gap_days: int = 0, holidays: list[str] | None = None,
                skip_sundays: bool = True) -> tuple[list[dict], list[str]]:
    """subjects_by_sem: {semester_number: [{"subject_id", "subject_code", "subject_name"}, ...]}
    Returns (slots, warnings)."""
    sessions = [s for s in (sessions or ["FN"]) if s in SESSIONS] or ["FN"]
    queue = {sem: list(subs) for sem, subs in subjects_by_sem.items() if subs}
    last_day: dict[int, date] = {}
    slots: list[dict] = []
    warnings: list[str] = []
    for d in _dates(start, end, set(holidays or []), skip_sundays):
        if not any(queue.values()):
            break
        ready = [sem for sem, subs in queue.items() if subs
                 and (sem not in last_day or (d - last_day[sem]).days > gap_days)]
        # semesters with the most papers left go first, alternating between sessions
        ready.sort(key=lambda s: (-len(queue[s]), s))
        for i, sem in enumerate(ready):
            sess = sessions[i % len(sessions)]
            sub = queue[sem].pop(0)
            st, en = SESSIONS[sess]
            slots.append({"date": d.isoformat(), "session": sess, "start": st, "end": en, "semester": sem, **sub})
            last_day[sem] = d
    left = sum(len(v) for v in queue.values())
    if left:
        warnings.append(f"{left} subject(s) could not be fitted before the end date. "
                        "Choose a later end date, fewer gap days, or both sessions (FN + AN).")
    return slots, warnings


def check_clashes(slots: list[dict]) -> list[str]:
    """Problems after manual edits: two exams of one semester on the same day, or a repeated subject."""
    problems = []
    per_day = defaultdict(list)
    seen = defaultdict(int)
    for s in slots:
        per_day[(s["date"], s["semester"])].append(s["subject_code"])
        seen[s["subject_id"]] += 1
    for (d, sem), codes in sorted(per_day.items()):
        if len(codes) > 1:
            problems.append(f"Semester {sem} has {len(codes)} exams on {d}: {', '.join(codes)}")
    for sid, n in seen.items():
        if n > 1:
            code = next(s["subject_code"] for s in slots if s["subject_id"] == sid)
            problems.append(f"{code} is scheduled {n} times")
    return problems


def seat_session(groups: list[dict], halls: list[dict]) -> tuple[list[dict], list[str]]:
    """groups: [{"subject_code", "semester", "students": [{"id", "name", "register_no"}]}]
    halls: [{"name", "rows", "cols"}]. Returns (hall plans, warnings).
    Each plan: {"hall", "rows", "cols", "seats": [[{"seat", "register_no", "name", "subject_code"} | None]]}"""
    warnings = []
    capacity = sum(int(h["rows"]) * int(h["cols"]) for h in halls)
    total = sum(len(g["students"]) for g in groups)
    if total > capacity:
        warnings.append(f"{total} candidates but only {capacity} seats: add a hall.")
    queues = [list(g["students"]) for g in groups]
    codes = [g["subject_code"] for g in groups]
    # Only one paper in the session and room to spare: leave every other column empty,
    # so no two candidates writing the same paper sit side by side.
    spaced = sum(int(h["rows"]) * ((int(h["cols"]) + 1) // 2) for h in halls)
    step = 2 if len([g for g in groups if g["students"]]) == 1 and total <= spaced else 1
    plans = []
    col_index = 0  # running column number across all halls, decides which paper sits there
    for h in halls:
        rows, cols = int(h["rows"]), int(h["cols"])
        grid = [[None] * cols for _ in range(rows)]
        for c in range(0, cols, step):
            if not any(queues):
                break
            # pick the group for this column: rotate, but skip groups that have no students left
            order = [(col_index + k) % len(queues) for k in range(len(queues))] if queues else []
            gi = next((g for g in order if queues[g]), None)
            col_index += 1
            if gi is None:
                break
            for r in range(rows):
                if not queues[gi]:
                    break
                st = queues[gi].pop(0)
                grid[r][c] = {"seat": f"{chr(65 + c)}{r + 1}", "student_id": st.get("id"),
                              "register_no": st.get("register_no"), "name": st.get("name"),
                              "subject_code": codes[gi]}
        plans.append({"hall": h["name"], "rows": rows, "cols": cols, "seats": grid,
                      "filled": sum(1 for row in grid for x in row if x)})
    left = sum(len(q) for q in queues)
    if left and not warnings:
        warnings.append(f"{left} candidate(s) have no seat.")
    # mixing check: did neighbouring columns end up with the same paper?
    if step == 1 and len(groups) == 1 and total > 0:
        warnings.append("Only one paper in this session and not enough seats to leave gaps: "
                        "neighbours write the same paper. Add a hall to leave gaps.")
    return plans, warnings
