# AI-Based Question Paper Generation and CO–PO Mapping System

**P.T. Lee Chengalvaraya Naicker Polytechnic College, Department of Computer Engineering (Batch 2024–2027)**

A web application that helps faculty prepare, validate, approve and conduct examinations with AI assistance,
and then measure Course Outcome (CO) and Programme Outcome (PO) attainment.
**AI only suggests; faculty review, edit and approve every question, tag and mark.**

| Layer | Technology |
|---|---|
| Frontend | React 18 (Vite), React Router, Axios, Recharts, plain CSS |
| Backend | Python FastAPI, SQLAlchemy 2, Pydantic 2 |
| Database | MySQL 8 |
| AI | Google Gemini API (`google-genai`), with an offline *mock* mode for demos |
| Documents | python-docx (DOCX), ReportLab (PDF), qrcode |

---

## 1. Install the software (Windows 10/11)

1. **Python 3.11 or newer**: https://www.python.org/downloads/ (tick *"Add python.exe to PATH"* during setup)
2. **Node.js 20 LTS or newer**: https://nodejs.org/
3. **MySQL 8 Community Server + MySQL Workbench**: https://dev.mysql.com/downloads/installer/
   (remember the *root* password you set)
4. **VS Code** (recommended): https://code.visualstudio.com/
5. **Gemini API key** (free tier is enough for a demo): https://aistudio.google.com/app/apikey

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

* `DATABASE_URL=mysql+pymysql://root:YOUR_MYSQL_PASSWORD@localhost:3306/ai_exam_system`
* `GEMINI_API_KEY=` your key
* `JWT_SECRET=` any long random text

> No internet or no API key on demo day? Set `AI_MODE=mock`. Every AI feature keeps working with
> simple built-in logic, and its output is labelled "[Mock AI]".

Create the database, tables and demo data (the database is created automatically):

```powershell
python seed.py --yes
```

Start the API server:

```powershell
uvicorn app.main:app --reload
```

* API: http://localhost:8000
* Interactive API documentation (good for the viva): **http://localhost:8000/docs**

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

## 6. Run the tests

```powershell
cd backend
venv\Scripts\activate
pytest -q
```

The tests cover blueprint validation, CO/PO attainment, performance analytics, similarity, and the
AI safety rules (mark clamping, answer-key totals).

## 7. Project structure

```
backend/
  app/
    main.py              FastAPI app, routers, CORS, AI error handler
    config.py            .env settings
    database.py          SQLAlchemy engine/session
    models/              tables (academic, questions, papers, assessment, system)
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
  storage/               uploaded syllabi and exported papers (private)
  seed.py, seed_data.py  demo data
  tests/                 pytest unit tests
frontend/
  src/pages/admin|faculty|student|common   screens by role
  src/components/        layout, chatbot, question editor, shared UI
database/schema.sql      MySQL schema (same as the SQLAlchemy models)
docs/                    module map, API overview, sample syllabus
```

## 8. Troubleshooting

* **"Google's free AI is busy or the quota is used up"** – the free Gemini tier has daily limits and
  is sometimes overloaded. The app automatically tries backup models (and every other flash model
  your key can use). Wait a few minutes and press the button again; limits reset after 24 hours.


| Problem | Fix |
|---|---|
| `Access denied for user 'root'` | Wrong password in `DATABASE_URL` |
| `Can't connect to MySQL server` | Start the *MySQL80* service (Windows Services) |
| Frontend shows "Cannot reach the server" | The backend is not running on port 8000 |
| "Gemini rejected the API key" | Check `GEMINI_API_KEY`, or use `AI_MODE=mock` |
| "Gemini usage limit reached" | Free-tier rate limit: wait a minute, or use `AI_MODE=mock` |
| `pip install` fails on `cryptography` | Upgrade pip: `python -m pip install --upgrade pip` |
| Port 5173 or 8000 already in use | Close the old terminal, or `uvicorn app.main:app --port 8001` and update `vite.config.js` |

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

Handwritten answer-sheet evaluation (OCR), legally valid digital signatures, a mobile app,
integration with the State Board (DOTE) portal, and webcam proctoring.
