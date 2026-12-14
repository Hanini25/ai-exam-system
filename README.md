# AI-Based Question Paper Generation and CO–PO Mapping System

**P.T. Lee Chengalvaraya Naicker Polytechnic College, Department of Computer Engineering (Batch 2024–2027)**

A web application that helps faculty prepare, validate, approve and conduct examinations with AI assistance,
and then measure Course Outcome (CO) and Programme Outcome (PO) attainment.
**AI only suggests; faculty review, edit and approve every question, tag and mark.**

| Layer | Technology |
|---|---|
| Frontend | React 18 (Vite), React Router, Axios, Recharts, plain CSS |
| Backend | Python FastAPI, Pydantic 2, a small ODM (`app/odm.py`) on PyMongo |
| Database | MongoDB 8+ (local on the Mac, or free MongoDB Atlas in the cloud) |
| AI | Ollama (free local model, `llama3.2:3b`) **or** Google Gemini API, plus an offline *mock* mode |
| UI | Light & dark mode (☾ button, follows the system setting), installable on phones |
| Documents | python-docx (DOCX), ReportLab (PDF), qrcode |

---

## 1. Install the software

1. **Python 3.11 or newer**: https://www.python.org/downloads/
2. **Node.js 20 LTS or newer**: https://nodejs.org/
3. **MongoDB Community Server**: https://www.mongodb.com/try/download/community
   On this Mac it is already installed in `~/mongodb`; `./start_services.sh` starts it (data in `~/mongodb/data`).
   Instead of a local server you can use a free **MongoDB Atlas** cluster (set `MONGODB_URI`).
4. **Ollama** (free local AI, optional): https://ollama.com/download, then
   `ollama pull llama3.2:3b` and `ollama pull nomic-embed-text`. Already installed on this Mac.
5. **Gemini API key** (optional, faster and reads handwriting): https://aistudio.google.com/app/apikey

## 2. Set up the backend

Open a terminal (PowerShell or the VS Code terminal) in the project folder:

```powershell
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Open `backend\.env` and set:

* `MONGODB_URI=mongodb://127.0.0.1:27017` (or your Atlas `mongodb+srv://…` link) and `MONGODB_DB=ai_exam_system`
* `AI_MODE=ollama` (free, local), `gemini` (needs `GEMINI_API_KEY`) or `mock` (offline demo)
* `JWT_SECRET=` any long random text

> The admin can also switch the AI engine in **Settings → AI engine**. With `OLLAMA_FALLBACK=true`
> the app uses Ollama automatically when Gemini is busy or out of quota.
> On a CPU-only Mac the local model needs about 30–90 seconds per request.
> To read photos (old papers, handwritten answer sheets) locally, also run `ollama pull qwen2.5vl:3b`
> and set `OLLAMA_VISION_MODEL=qwen2.5vl:3b`; otherwise photos need Gemini.

Create the demo data (⚠ this **deletes** everything in the database first):

```powershell
python seed.py --yes
```

Start the API server:

```powershell
uvicorn app.main:app --reload --port 8010
```

* API: http://localhost:8010
* Interactive API documentation (good for the viva): **http://localhost:8010/docs**

On the Mac, `Start Exam App.command` (Desktop) starts MongoDB, Ollama, the API and the website in one go.

**Moving old SQL data:** `python migrate_sql_to_mongo.py migration_dump --replace` imports a JSON dump
of the old MySQL/PostgreSQL tables (already done once on 12 Dec 2026: 2,228 records).

## 3. Set up the frontend

Open a **second** terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** in Chrome.

## 4. Demo logins (from `seed.py`)

| Role | Email | Password |
|---|---|---|
| Admin | admin@ptlee.edu.in | Admin@123 |
| Faculty | faculty1@ptlee.edu.in (also faculty2) | Faculty@123 |
| Reviewer / HOD | hod@ptlee.edu.in | Reviewer@123 |
| Student | student1@ptlee.edu.in … student10@ptlee.edu.in | Student@123 |

The demo data contains the subject **1052234440 Python Programming** with 5 units, 5 COs, 7 POs, a CO–PO
matrix, two exam blueprints, 40 approved questions with answer keys, one approved and released paper,
one paper waiting for review, and one completed online test with evaluated scripts from 10 students
(so attainment and analytics show results immediately).

## 5. Suggested demo flow (about 10 minutes)

1. **Faculty** → *Generate paper*: choose the 50-mark blueprint, AI share 50%, 2 sets → Generate.
2. Open the draft: review the new AI questions (marked ✦ AI), use *Suggest Bloom & difficulty*,
   *Draft answer key with AI*, then approve them. Try *Replace* and *Regenerate* on a question.
3. **Validation & quality** tab: blueprint checklist plus semantic duplicate detection.
   **Compare sets** tab: Sets A/B are equivalent and share no questions.
4. *Submit for review*. Log in as the **Reviewer/HOD** → *Pending reviews* → *Approve*.
5. **Export & QR** tab: download the paper and answer key (PDF/DOCX) and open the QR verify page.
6. **Faculty** → *Online tests* → schedule a test from the approved paper.
   **Student** → *My tests* → take it (timer, autosave, auto-submit).
7. **Faculty** → *Evaluation* → *AI suggest all*, then verify or adjust the marks.
8. *Attainment & analytics*: CO/PO attainment, weak topics, students who need support → *PDF report*.
   On the approved paper → **Export & QR** → *Release* publishes it to students.
   **Student** → *Question papers*: view the PDF or *Write as practice* (AI marks it, model answers shown).
   **Student** → *Practice* → *AI practice paper*: choose any subject, total marks (10–100), units and
   difficulty → AI makes a full paper (MCQ + short + long). Submit → marks, feedback per answer,
   unit-wise strengths and model answers. If Google's free AI is busy, the paper is built from the
   question bank / syllabus topics and marked with a quick offline check, so practice always works.
9. **Answer sheets (AI)** – the innovation feature: choose an approved paper, take photos of a
   handwritten answer booklet (or press *📎 Sample sheet*), press *Check with AI*. The AI reads the
   handwriting, writes out every answer and suggests marks point by point from the answer key
   ("answer any N" parts count only the best N). The teacher corrects any word or mark and presses
   *Confirm marks* – nothing is final until the teacher confirms.
10. Click the **✦ chat button**: "hard long questions from unit 3", or press 🎤 and speak.
11. **Admin** → *Audit logs*: every action above is recorded.

### New features

12. **🔔 Notifications centre** (bell in the top bar): reviewers are told when a paper is submitted,
    setters when it is approved or sent back, students when a test is scheduled, results are released,
    a timetable is published or they earn a badge.
13. **📥 Import old papers** (Faculty): upload last year's paper (PDF / Word / text / photos, or paste
    the text). AI splits it into questions and tags unit, CO, Bloom level, difficulty and marks; each
    question is checked against the bank ("already in bank" ones are unticked). Fix anything, then
    *Add to question bank*: they are saved as **drafts** for review. Without AI an offline splitter is used.
14. **🗓 Timetable & seating** (HOD / Admin): choose semesters, first date, FN/AN sessions, study
    holidays, holidays and halls → a clash-free timetable (one paper per semester per day, no Sundays)
    and seating plans where neighbouring columns write different papers. Edit a slot (clashes are
    checked), *Publish* (everyone is notified) and download the PDF. **Students** see *Exam timetable
    & seat* with their hall and seat number. Set each student's **semester** on the Users page.
15. **🏆 Progress & badges** (Student): score trend, unit strengths, topics to revise, practice streak
    and 11 badges (First Step, Week Warrior, Perfect Paper, CO Master…). Staff see every student
    under *Student progress*.
16. **☾ Dark mode**: button in the top bar; it follows the Mac/phone setting until you choose.

## 6. Run the tests

```powershell
cd backend
venv\Scripts\activate
pytest -q
```

The tests cover blueprint validation, CO/PO attainment, performance analytics, similarity, the
AI safety rules (mark clamping, answer-key totals) and, when MongoDB is running, a full end-to-end API
run for every role and every feature (in a separate `ai_exam_system_test` database that is deleted after).

## 7. Project structure

```
backend/
  app/
    main.py              FastAPI app, routers, CORS, AI error handler
    config.py            .env settings
    odm.py               small MongoDB object mapper (sessions, queries, relations, FK rules, ids)
    database.py          MongoDB session helpers
    models/              collections (academic, questions, papers, assessment, system, extras)
    schemas/requests.py  Pydantic input validation
    auth/                PBKDF2 password hashing, JWT, role checks
    routers/             one file per functional area (see docs/MODULES.md)
    services/
      gemini_service.py  ALL AI calls (+ offline mock mode)
      prompts.py         every prompt sent to Gemini (copy into your report)
      paper_service.py   paper building, multi-set, versions
      validation_service.py  blueprint & quality checks
      similarity_service.py  semantic duplicate detection
      attainment_service.py  CO/PO attainment & analytics formulas
      export_service.py  college-format DOCX/PDF
      qr_service.py      QR code + tamper-evident content hash
      test_service.py    online test timing / auto-submit / grading
      notify.py          notifications centre
      timetable_service.py   clash-free timetable + seating
      badge_service.py   student progress and badges
  storage/               uploaded syllabi and exported papers (private)
  seed.py, seed_data.py  demo data
  migrate_sql_to_mongo.py  one-time import of the old SQL data
  tests/                 pytest unit tests
frontend/
  src/pages/admin|faculty|student|common   screens by role
  src/components/        layout, chatbot, question editor, shared UI
database/schema.sql      old MySQL schema (kept for the project report; no longer used)
start_services.sh        starts MongoDB and Ollama on the Mac
docs/                    module map, API overview, sample syllabus
```

## 8. Troubleshooting

* **"Google's free AI is busy or the quota is used up"** – the free Gemini tier has daily limits and
  is sometimes overloaded. The app automatically tries backup models (and every other flash model
  your key can use). Wait a few minutes and press the button again; limits reset after 24 hours.


| Problem | Fix |
|---|---|
| `Cannot reach MongoDB` in the log | Run `./start_services.sh` (or check `MONGODB_URI` / Atlas Network Access) |
| "The local model is not ready" | Open the Ollama app, then `ollama pull llama3.2:3b` |
| Local AI is slow | Normal on a CPU-only Mac (30–90 s); use Gemini for speed |
| Frontend shows "Cannot reach the server" | The backend is not running on port 8010 |
| "Gemini rejected the API key" | Check `GEMINI_API_KEY`, or use `AI_MODE=mock` |
| "Gemini usage limit reached" | Free-tier rate limit: wait a minute, or use `AI_MODE=mock` |
| `pip install` fails on `cryptography` | Upgrade pip: `python -m pip install --upgrade pip` |
| Port 5173 or 8010 already in use | Close the old terminal, or use another port and update `vite.config.js` |

## 9. Security notes

* Passwords are hashed with PBKDF2-SHA256; sessions use signed JWT tokens with expiry.
* Every API endpoint checks the user's role on the **server** (not only in the menus).
* Faculty and reviewers only see subjects of their own department.
* Exported papers are stored outside any public folder and downloaded only through an authorised,
  logged endpoint.
* Students can never see the question bank, unreleased papers or answer keys (also enforced in the chatbot).
* Only the minimum data is sent to the AI (no passwords and no student names).
* **Change all demo passwords** before any real use.

## 10. Future scope

Legally valid digital signatures, a native mobile app,
integration with the State Board (DOTE) portal, and webcam proctoring.
