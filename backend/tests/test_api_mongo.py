"""End-to-end API test on MongoDB: loads the demo data into a separate test database
(`<MONGODB_DB>_test`), then walks through every module as admin, faculty, reviewer and student.

Needs a running MongoDB (skipped otherwise). AI runs in offline mock mode, so no internet is used.
Run from the backend folder:  pytest -q tests/test_api_mongo.py
"""
import io
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import settings  # noqa: E402

settings.AI_MODE = "mock"
settings.OLLAMA_FALLBACK = False
# Always test on the MongoDB of this computer (never the cloud database in .env).
settings.MONGODB_URI = os.getenv("TEST_MONGODB_URI", "mongodb://127.0.0.1:27017")
settings.MONGODB_DB = settings.MONGODB_DB + "_test"

from app import odm  # noqa: E402

try:
    odm.client().admin.command("ping")
except Exception:  # noqa: BLE001
    pytest.skip("MongoDB is not running", allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402

import seed  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def c():
    seed.main(force=True)
    with TestClient(app) as client:
        yield client
    odm.client().drop_database(settings.MONGODB_DB)


def login(c, email, password):
    r = c.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def ok(r, code=200):
    assert r.status_code == code, f"{r.request.method} {r.request.url} -> {r.status_code}: {r.text[:500]}"
    return r.json() if r.headers.get("content-type", "").startswith("application/json") else r.content


def test_full_workflow(c):
    admin = login(c, "admin@ptlee.edu.in", "Admin@123")
    fac = login(c, "faculty1@ptlee.edu.in", "Faculty@123")
    hod = login(c, "hod@ptlee.edu.in", "Reviewer@123")
    stu = login(c, "student1@ptlee.edu.in", "Student@123")
    assert c.post("/api/auth/login", json={"email": "admin@ptlee.edu.in", "password": "bad"}).status_code == 401

    # ---- health, dashboards, lists
    assert ok(c.get("/api/health"))["database_ok"] is True
    for h in (admin, fac, hod, stu):
        ok(c.get("/api/dashboard", headers=h))
        ok(c.get("/api/auth/me", headers=h))
    for path in ("/api/departments", "/api/programmes", "/api/semesters", "/api/subjects", "/api/templates",
                 "/api/settings", "/api/users", "/api/users/students", "/api/audit-logs", "/api/audit-logs/actions",
                 "/api/documents", "/api/papers", "/api/tests", "/api/scripts/papers", "/api/admin/database"):
        ok(c.get(path, headers=admin))
    subjects = ok(c.get("/api/subjects", headers=fac))
    py = next(s for s in subjects if s["name"] == "Python Programming")
    sid = py["id"]
    detail = ok(c.get(f"/api/subjects/{sid}", headers=fac))
    assert len(detail["units"]) == 5 and len(detail["course_outcomes"]) == 5
    ok(c.get(f"/api/subjects/{sid}/matrix", headers=fac))
    ok(c.get(f"/api/subjects/{sid}/cos", headers=fac))
    ok(c.get(f"/api/subjects/{sid}/syllabus", headers=fac))
    ok(c.get(f"/api/subjects/{sid}/duplicates", headers=fac))
    ok(c.get(f"/api/programmes/{py['programme_id']}/pos", headers=fac))

    # ---- academic CRUD + delete protection (MongoDB "foreign keys")
    dep = ok(c.post("/api/departments", json={"name": "Mechanical", "code": "ME"}, headers=admin), 201)
    assert c.post("/api/departments", json={"name": "Mechanical", "code": "ME"}, headers=admin).status_code == 409
    ok(c.put(f"/api/departments/{dep['id']}", json={"name": "Mechanical Engg", "code": "ME"}, headers=admin))
    ce = next(d for d in ok(c.get("/api/departments", headers=admin)) if d["code"] == "CE")
    assert c.delete(f"/api/departments/{ce['id']}", headers=admin).status_code == 409  # still used
    ok(c.delete(f"/api/departments/{dep['id']}", headers=admin))
    unit = ok(c.post(f"/api/subjects/{sid}/units", json={"unit_no": 9, "title": "Extra"}, headers=fac), 201)
    topic = ok(c.post(f"/api/units/{unit['id']}/topics", json={"title": "Extra topic"}, headers=fac), 201)
    ok(c.put(f"/api/topics/{topic['id']}", json={"title": "Extra topic 2"}, headers=fac))
    ok(c.delete(f"/api/units/{unit['id']}", headers=fac))
    assert ok(c.get(f"/api/subjects/{sid}", headers=fac))["units"][-1]["unit_no"] == 5  # topics cascaded

    # ---- question bank
    qs = ok(c.get(f"/api/questions?subject_id={sid}&size=100", headers=fac))
    assert qs["total"] >= 40
    q1 = qs["items"][0]
    ok(c.get(f"/api/questions/{q1['id']}", headers=fac))
    unit1 = detail["units"][0]
    co1 = detail["course_outcomes"][0]
    newq = ok(c.post("/api/questions", json={"subject_id": sid, "unit_id": unit1["id"], "text": "Explain list slicing.",
                                             "type": "short", "marks": 2, "co_id": co1["id"]}, headers=fac), 201)
    ok(c.put(f"/api/questions/{newq['id']}/answer-key",
             json={"model_answer": "a[i:j]", "marking_points": [{"point": "syntax", "marks": 2}]}, headers=fac))
    ok(c.post(f"/api/questions/{newq['id']}/duplicate", headers=fac), 201)
    ok(c.post("/api/questions/approve", json={"ids": [newq["id"]]}, headers=fac))
    ok(c.get(f"/api/questions/{newq['id']}/similar", headers=fac))
    ok(c.post("/api/similarity/check", json={"subject_id": sid, "text": "What is a list?"}, headers=fac))
    ok(c.post(f"/api/questions/{newq['id']}/suggest-tags", headers=fac))
    ok(c.post(f"/api/questions/{newq['id']}/answer-key/generate", headers=fac))
    ok(c.get(f"/api/questions-search?subject_id={sid}&text=list", headers=fac))
    ok(c.get(f"/api/questions?subject_id={sid}&search=list&difficulty=Easy", headers=fac))
    csv = "unit_no,topic,text,type,marks,difficulty,bloom_level,co_code\n1,,Define a variable.,short,2,Easy,Remember,CO1\n"
    res = ok(c.post("/api/questions/import", data={"subject_id": str(sid)},
                    files={"file": ("q.csv", csv.encode(), "text/csv")}, headers=fac))
    assert res["created"] == 1

    # ---- paper generation (mock AI), editing, validation, workflow, export, QR
    tpl = ok(c.get(f"/api/templates?subject_id={sid}", headers=fac))[0]
    gen = ok(c.post("/api/papers/generate", json={"subject_id": sid, "template_id": tpl["id"], "exam_name": "Test Exam",
                                                  "ai_percent": 30, "sets": 2}, headers=fac), 201)
    pid = gen["papers"][0]["id"]
    paper = ok(c.get(f"/api/papers/{pid}", headers=fac))
    assert paper["items"] and len(paper["sets"]) == 2
    item = paper["items"][0]
    alts = ok(c.get(f"/api/papers/{pid}/items/{item['item_id']}/alternatives", headers=fac))
    if alts:
        ok(c.put(f"/api/papers/{pid}/items/{item['item_id']}", json={"question_id": alts[0]["id"]}, headers=fac))
    ok(c.post(f"/api/papers/{pid}/items/{item['item_id']}/regenerate", headers=fac))
    ids = [i["item_id"] for i in ok(c.get(f"/api/papers/{pid}", headers=fac))["items"]]
    ok(c.put(f"/api/papers/{pid}/reorder", json={"item_ids": list(reversed(ids))}, headers=fac))
    ok(c.post(f"/api/papers/{pid}/versions", json={"note": "checkpoint"}, headers=fac))
    for sub in ("validate", "similarity", "co-po", "compare-sets", "versions"):
        ok(c.get(f"/api/papers/{pid}/{sub}", headers=fac))
    vers = ok(c.get(f"/api/papers/{pid}/versions", headers=fac))
    ok(c.get(f"/api/papers/{pid}/versions/diff?a={vers[-1]['id']}&b={vers[0]['id']}", headers=fac))
    assert ok(c.get(f"/api/papers/{pid}/preview", headers=fac))[:4] == b"%PDF"
    ok(c.post(f"/api/papers/{pid}/auto-fix", headers=fac))
    ok(c.post(f"/api/papers/{pid}/approve-reviewed", headers=fac))
    ok(c.post(f"/api/papers/{pid}/submit", json={"override_reason": "Demo override for the test run"}, headers=fac))
    ok(c.post(f"/api/papers/{pid}/comment", json={"comment": "Looks fine"}, headers=hod))
    approved = ok(c.post(f"/api/papers/{pid}/approve", json={"comment": "OK"}, headers=hod))
    assert approved["status"] == "approved" and approved["qr_token"]
    assert ok(c.get(f"/api/verify/{approved['qr_token']}"))["valid"] is True
    for kind, fmt in (("paper", "pdf"), ("paper", "docx"), ("answer_key", "pdf"), ("copo_report", "pdf")):
        doc = ok(c.post(f"/api/papers/{pid}/export?kind={kind}&fmt={fmt}", headers=fac))
        assert len(ok(c.get(f"/api/documents/{doc['document_id']}/download", headers=fac))) > 500
    ok(c.post(f"/api/papers/{pid}/release", headers=fac))
    other = gen["papers"][1]["id"]
    ok(c.delete(f"/api/papers/{other}", headers=fac))

    # ---- online test: schedule, take, evaluate
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    t = ok(c.post("/api/tests", json={"title": "Mongo test", "subject_id": sid, "paper_id": pid,
                                      "start_time": (now - timedelta(minutes=5)).isoformat(),
                                      "end_time": (now + timedelta(hours=2)).isoformat(),
                                      "duration_minutes": 30}, headers=fac), 201)
    mine = ok(c.get("/api/student/tests", headers=stu))
    assert any(x["id"] == t["id"] for x in mine)
    att = ok(c.post(f"/api/student/tests/{t['id']}/start", headers=stu))
    aid = att.get("attempt_id") or att.get("id")
    answers = [{"question_id": q["question_id"], "answer_text": "Some answer", "selected_option": 0}
               for q in att["questions"]]
    ok(c.put(f"/api/student/attempts/{aid}/answers", json={"answers": answers}, headers=stu))
    ok(c.post(f"/api/student/attempts/{aid}/submit", json={"answers": answers}, headers=stu))
    ok(c.get(f"/api/tests/{t['id']}/attempts", headers=fac))
    ok(c.get(f"/api/tests/attempts/{aid}", headers=fac))
    ok(c.post(f"/api/tests/attempts/{aid}/ai-suggest-all", headers=fac))
    ok(c.post(f"/api/tests/attempts/{aid}/accept-ai", headers=fac))
    ok(c.put(f"/api/tests/{t['id']}", json={"results_released": True}, headers=fac))
    ok(c.get(f"/api/student/attempts/{aid}/result", headers=stu))

    # ---- analytics / attainment
    ok(c.get(f"/api/analytics/attainment?subject_id={sid}", headers=fac))
    ok(c.get(f"/api/analytics/performance?subject_id={sid}", headers=fac))
    ok(c.get("/api/analytics/my-performance", headers=stu))
    ok(c.post(f"/api/analytics/attainment/export?subject_id={sid}", headers=fac))

    # ---- students: papers, practice, AI practice
    ok(c.get("/api/student/subjects", headers=stu))
    assert ok(c.get("/api/student/papers", headers=stu))
    ok(c.get(f"/api/student/papers/{pid}/pdf", headers=stu))
    ok(c.post("/api/student/practice", json={"subject_id": sid, "count": 5}, headers=stu))
    pp = ok(c.post("/api/student/ai-practice", json={"subject_id": sid, "total_marks": 20}, headers=stu), 201)
    ok(c.get(f"/api/student/ai-practice/{pp['id']}", headers=stu))
    ok(c.post(f"/api/student/ai-practice/{pp['id']}/submit", json={"answers": {}}, headers=stu))
    ok(c.get("/api/student/ai-practice", headers=stu))
    ok(c.get("/api/student/results", headers=stu))
    assert c.get(f"/api/questions?subject_id={sid}", headers=stu).status_code == 403

    # ---- chatbot, users, settings
    ok(c.post("/api/chat", json={"message": "hard questions from unit 2"}, headers=fac))
    ok(c.post("/api/chat", json={"message": "syllabus unit 1 topics"}, headers=stu))
    hi = ok(c.post("/api/chat", json={"message": "hi"}, headers=stu))
    assert hi["intent"] == "chat" and hi["results"] == [] and hi["reply"]
    follow = ok(c.post("/api/chat", json={"message": "and what is a CO?", "history": [
        {"role": "user", "text": "hi"}, {"role": "assistant", "text": hi["reply"]}]}, headers=fac))
    assert follow["reply"]
    import json as _json
    r = c.post("/api/chat/stream", json={"message": "hi"}, headers=stu)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson")
    events = [_json.loads(line) for line in r.text.splitlines() if line.strip()]
    assert events[0]["type"] == "meta" and events[0]["intent"] == "chat" and events[-1]["type"] == "done"
    assert "".join(e["t"] for e in events if e["type"] == "text")
    r = c.post("/api/chat/stream", json={"message": "show questions from unit 2"}, headers=fac)
    meta = _json.loads(r.text.splitlines()[0])
    assert meta["intent"] == "questions" and meta["results"]
    u = ok(c.post("/api/users", json={"name": "New Faculty", "email": "nf@ptlee.edu.in", "password": "Password@1",
                                      "role": "faculty", "department_id": ce["id"]}, headers=admin), 201)
    ok(c.put(f"/api/users/{u['id']}", json={"is_active": False}, headers=admin))
    ok(c.put("/api/settings", json={"values": {"co_target_percent": "55"}}, headers=admin))
    ok(c.post("/api/auth/change-password", json={"old_password": "Student@123", "new_password": "Student@1234"},
              headers=stu))
    login(c, "student1@ptlee.edu.in", "Student@1234")


def test_new_features(c):
    admin = login(c, "admin@ptlee.edu.in", "Admin@123")
    fac = login(c, "faculty1@ptlee.edu.in", "Faculty@123")
    hod = login(c, "hod@ptlee.edu.in", "Reviewer@123")
    stu = login(c, "student2@ptlee.edu.in", "Student@123")
    sid = next(s["id"] for s in ok(c.get("/api/subjects", headers=fac)) if s["name"] == "Python Programming")

    # ---- notifications (created by the workflow in test_full_workflow)
    hod_notes = ok(c.get("/api/notifications", headers=hod))
    assert any(n["kind"] == "review" for n in hod_notes["items"])
    fac_notes = ok(c.get("/api/notifications", headers=fac))
    assert any(n["kind"] == "approved" for n in fac_notes["items"])
    stu_notes = ok(c.get("/api/notifications", headers=stu))
    assert any(n["kind"] == "test" for n in stu_notes["items"])
    nid = stu_notes["items"][0]["id"]
    ok(c.post(f"/api/notifications/{nid}/read", headers=stu))
    ok(c.post("/api/notifications/read-all", headers=stu))
    assert ok(c.get("/api/notifications/count", headers=stu))["unread"] == 0
    ok(c.delete(f"/api/notifications/{nid}", headers=stu))
    assert c.post(f"/api/notifications/{fac_notes['items'][0]['id']}/read", headers=stu).status_code == 404

    # ---- AI engine
    st = ok(c.get("/api/ai/status", headers=fac))
    assert st["mode"] == "mock" and "ollama" in st
    assert c.put("/api/ai/engine", json={"mode": "mock"}, headers=fac).status_code == 403

    # ---- previous-year paper import (offline splitter in mock mode)
    paper_text = """PART A (3 x 1 = 3)
1. Which keyword is used to define a function in Python? (a) func (b) def (c) define (d) lambda
2. Python lists are ______ (mutable / immutable).
3. Which operator is used for floor division? (a) / (b) // (c) % (d) **
PART B
4. Define a variable in Python with an example. (2 marks)
5. Write a Python program to read a file and count the number of lines. [10]"""
    imp = ok(c.post("/api/imports", data={"subject_id": str(sid), "title": "April 2025", "text": paper_text},
                    headers=fac), 201)
    assert imp["question_count"] == 5 and imp["method"] == "Offline splitter"
    qs = imp["questions"]
    assert qs[0]["type"] == "mcq" and len(qs[0]["options"]) == 4 and qs[4]["marks"] == 10
    qs[0]["correct_option"] = 1
    qs[2]["correct_option"] = 1
    for q in qs:
        q["selected"] = True
    ok(c.put(f"/api/imports/{imp['id']}", json={"questions": qs}, headers=fac))
    saved = ok(c.post(f"/api/imports/{imp['id']}/save", headers=fac))
    assert len(saved["created"]) == 5, saved
    assert ok(c.post(f"/api/imports/{imp['id']}/save", headers=fac))["created"] == []  # no double save
    q0 = ok(c.get(f"/api/questions/{saved['created'][0]}", headers=fac))
    assert q0["source"] == "import" and q0["status"] == "draft"
    assert ok(c.get(f"/api/imports?subject_id={sid}", headers=fac))
    again = ok(c.post("/api/imports", data={"subject_id": str(sid), "text": paper_text}, headers=fac), 201)
    assert again["duplicates"] >= 4  # now they are already in the bank
    ok(c.delete(f"/api/imports/{again['id']}", headers=fac))

    # ---- exam timetable & seating
    sems = ok(c.get("/api/semesters", headers=admin))
    sem_ids = [s["id"] for s in sems if s["number"] in (3, 4)]
    assert c.post("/api/timetables/generate", json={"title": "x", "semester_ids": sem_ids,
                                                    "start_date": "2027-04-05"}, headers=fac).status_code == 403
    tt = ok(c.post("/api/timetables/generate", json={
        "title": "April 2027 End Semester", "semester_ids": sem_ids, "start_date": "2027-04-05",
        "sessions": ["FN", "AN"], "gap_days": 1, "holidays": ["2027-04-14"],
        "halls": [{"name": "Hall 101", "rows": 4, "cols": 4}, {"name": "Hall 102", "rows": 4, "cols": 4}]},
        headers=hod), 201)
    assert tt["exam_count"] > 5 and not tt["problems"]
    dates = [s["date"] for s in tt["slots"]]
    assert "2027-04-14" not in dates and "2027-04-11" not in dates  # holiday and Sunday skipped
    per = {}
    for s in tt["slots"]:
        per.setdefault((s["date"], s["semester"]), 0)
        per[(s["date"], s["semester"])] += 1
    assert max(per.values()) == 1  # no clashes
    filled = [sess for sess in tt["seating"].values() if sess["plans"][0]["filled"]]
    assert filled
    grid = filled[0]["plans"][0]["seats"]  # one paper and spare seats: every other column stays empty
    assert all(row[1] is None for row in grid) and grid[0][0] and grid[0][2]
    keys = list(tt["seating"])
    assert keys.index(f"{keys[0][:10]}|FN") < keys.index(f"{keys[0][:10]}|AN")  # forenoon first
    slots = tt["slots"]
    sem4 = [s for s in slots if s["semester"] == 4]
    slots[slots.index(sem4[1])] = {**sem4[1], "date": sem4[0]["date"]}  # create a clash by hand
    edited = ok(c.put(f"/api/timetables/{tt['id']}", json={"slots": slots}, headers=hod))
    assert edited["problems"]
    assert c.post(f"/api/timetables/{tt['id']}/publish", headers=hod).status_code == 422
    ok(c.put(f"/api/timetables/{tt['id']}", json={"slots": tt["slots"]}, headers=hod))
    tt2 = ok(c.get(f"/api/timetables/{tt['id']}", headers=hod))
    sem4 = [s for s in tt2["slots"] if s["semester"] == 4]
    fixed = [s if s is not sem4[1] else {**s, "date": "2027-05-03"} for s in tt2["slots"]]
    assert not ok(c.put(f"/api/timetables/{tt['id']}", json={"slots": fixed}, headers=hod))["problems"]
    assert ok(c.post(f"/api/timetables/{tt['id']}/publish", headers=hod))["status"] == "published"
    assert ok(c.get(f"/api/timetables/{tt['id']}/pdf", headers=fac))[:4] == b"%PDF"
    assert ok(c.get("/api/timetables", headers=fac))
    mine = ok(c.get("/api/student/exams", headers=stu))
    assert mine and mine[0]["exams"] and all(e["seat"] for e in mine[0]["exams"])
    assert all(e["semester"] == 4 for e in mine[0]["exams"])
    assert any(n["kind"] == "timetable" for n in ok(c.get("/api/notifications", headers=stu))["items"])

    # ---- progress & badges
    pp = ok(c.post("/api/student/ai-practice", json={"subject_id": sid, "total_marks": 10}, headers=stu), 201)
    res = ok(c.post(f"/api/student/ai-practice/{pp['id']}/submit", json={"answers": {}}, headers=stu))
    assert "practice_1" in res["new_badges"]
    prog = ok(c.get("/api/progress/me", headers=stu))
    assert prog["stats"]["practice_done"] >= 1 and prog["earned_count"] >= 1
    assert any(b["code"] == "practice_1" and b["earned"] for b in prog["badges"])
    assert any(n["kind"] == "badge" for n in ok(c.get("/api/notifications", headers=stu))["items"])
    me = ok(c.get("/api/auth/me", headers=stu))
    ok(c.get(f"/api/progress/students/{me['id']}", headers=fac))
    cls = ok(c.get("/api/progress/class", headers=fac))
    assert any(r["badge_count"] for r in cls)
    assert c.get("/api/progress/me", headers=fac).status_code == 403


def test_delete_rules(c):
    """Delete options: who may delete what, bulk delete, and refused deletes change nothing."""
    from app.odm import database
    d = database()
    admin = login(c, "admin@ptlee.edu.in", "Admin@123")
    fac = login(c, "faculty1@ptlee.edu.in", "Faculty@123")
    fac2 = login(c, "faculty2@ptlee.edu.in", "Faculty@123")
    hod = login(c, "hod@ptlee.edu.in", "Reviewer@123")

    papers = ok(c.get("/api/papers", headers=admin))
    used_by_test = {t["paper_id"] for t in ok(c.get("/api/tests", headers=admin)) if t.get("paper_id")}
    approved = next(p for p in papers if p["status"] == "approved")
    # make three throwaway draft papers by copying a paper document (test database only)
    src = d.question_papers.find_one({"_id": approved["id"]})
    items = list(d.paper_questions.find({"paper_id": approved["id"]}))
    new_ids = []
    for n in range(3):
        nid = d.question_papers.find_one(sort=[("_id", -1)])["_id"] + 1
        copy = {k: v for k, v in src.items() if k not in ("qr_token", "content_hash", "approved_by", "approved_at")}
        d.question_papers.insert_one({**copy, "_id": nid, "status": "draft", "exam_name": f"Extra {n}", "released": False})
        base = (d.paper_questions.find_one(sort=[("_id", -1)]) or {"_id": 0})["_id"]
        d.paper_questions.insert_many([{**it, "_id": base + i + 1, "paper_id": nid} for i, it in enumerate(items)])
        new_ids.append(nid)
    from app.odm import sync_counters
    sync_counters()

    # another faculty member cannot delete the setter's draft
    assert c.delete(f"/api/papers/{new_ids[0]}", headers=fac2).status_code == 403
    # the HOD can delete drafts, but not approved papers; a paper used by a test is never deleted
    r = ok(c.post("/api/papers/bulk-delete", json={"ids": new_ids[:2] + [approved["id"]]}, headers=hod))
    assert sorted(r["deleted"]) == sorted(new_ids[:2]) and r["skipped"][0]["id"] == approved["id"]
    assert d.paper_questions.count_documents({"paper_id": {"$in": new_ids[:2]}}) == 0  # items went with them
    for pid in used_by_test:
        assert c.delete(f"/api/papers/{pid}", headers=admin).status_code == 409

    # refused delete changes NOTHING: a checked answer sheet still points at the last draft
    sc_id = (d.script_checks.find_one(sort=[("_id", -1)]) or {"_id": 0})["_id"] + 1
    d.script_checks.insert_one({"_id": sc_id, "paper_id": new_ids[2], "student_name": "X", "images": []})
    before = d.paper_questions.count_documents({"paper_id": new_ids[2]})
    assert c.delete(f"/api/papers/{new_ids[2]}", headers=admin).status_code == 409
    assert d.question_papers.count_documents({"_id": new_ids[2]}) == 1
    assert d.paper_questions.count_documents({"paper_id": new_ids[2]}) == before > 0
    d.script_checks.delete_one({"_id": sc_id})
    ok(c.delete(f"/api/papers/{new_ids[2]}", headers=fac))  # the setter may delete own draft

    # users: own account / accounts with exam records are refused and untouched; a new account can be deleted
    me = ok(c.get("/api/auth/me", headers=admin))
    assert c.delete(f"/api/users/{me['id']}", headers=admin).status_code == 400
    student_with_attempt = d.test_attempts.find_one()["student_id"]
    created = d.question_papers.count_documents({"created_by": {"$ne": None}})
    assert c.delete(f"/api/users/{student_with_attempt}", headers=admin).status_code == 409
    assert d.users.count_documents({"_id": student_with_attempt}) == 1
    assert d.question_papers.count_documents({"created_by": {"$ne": None}}) == created  # nothing was nulled
    u = ok(c.post("/api/users", json={"name": "Temp User", "email": "temp@ptlee.edu.in", "password": "Password@1",
                                      "role": "faculty"}, headers=admin), 201)
    ok(c.delete(f"/api/users/{u['id']}", headers=admin))
    assert c.delete(f"/api/users/{u['id']}", headers=hod).status_code in (403, 404)

    # question bank: bulk delete keeps questions that are used in papers
    used_q = d.paper_questions.find_one()["question_id"]
    q = ok(c.post("/api/questions", json={"subject_id": src["subject_id"], "text": "Temporary question to delete?",
                                          "type": "short", "marks": 2}, headers=fac), 201)
    r = ok(c.post("/api/questions/bulk-delete", json={"ids": [q["id"], used_q]}, headers=fac))
    assert r["deleted"] == [q["id"]] and r["skipped"][0]["id"] == used_q


def test_college_internal_assessment_format(c):
    """The 60-mark Internal Assessment blueprint (college format) generates a correct paper and exports."""
    fac = login(c, "faculty1@ptlee.edu.in", "Faculty@123")
    tpl = next(t for t in ok(c.get("/api/templates", headers=fac)) if t["name"] == "Internal Assessment Test (60 marks)")
    sid = next(s for s in ok(c.get("/api/subjects", headers=fac)) if s["name"] == "Python Programming")["id"]
    gen = ok(c.post("/api/papers/generate", json={"subject_id": sid, "template_id": tpl["id"], "exam_name": "Model Question Paper",
                                                  "ai_percent": 100, "sets": 1}, headers=fac), 201)
    paper = ok(c.get(f"/api/papers/{gen['papers'][0]['id']}", headers=fac))
    by_part = {}
    for it in paper["items"]:
        by_part.setdefault(it["section"], []).append(it)
    assert [len(by_part[p]) for p in ("PART A", "PART B", "PART C")] == [20, 8, 5]
    assert [it["question_no"] for it in paper["items"]] == list(range(1, 34))  # numbered 1-33 straight through
    pdf = c.get(f"/api/papers/{paper['id']}/preview", headers=fac)  # the draft's PDF in the college format
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF" and len(pdf.content) > 2000
