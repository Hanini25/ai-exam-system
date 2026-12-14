# Module-to-code map (for the project report and viva)

| # | Module | Backend | Frontend screen |
|---|---|---|---|
| 1 | User authentication & role management | `routers/auth.py`, `auth/security.py`, `auth/deps.py` | Login, Admin → Users |
| 2 | Institutional academic configuration | `routers/academic.py` | Admin → Academic setup, Exam blueprints, Settings |
| 3 | Syllabus & question bank | `routers/syllabus.py`, `routers/questions.py` | Subjects & syllabus, Question bank |
| 4 | AI question paper generation | `services/paper_service.py` (`build_paper`), `services/gemini_service.py` (`generate_questions`), `routers/papers.py` (`/generate`) | Generate paper |
| 5 | Validation & quality audit | `services/validation_service.py`, `paper_service.validate` | Paper → Validation & quality |
| 6 | CO–PO mapping & academic reports | `attainment_service.paper_copo_mapping`, `papers.py` (`/co-po`, export `copo_report`) | Paper → CO–PO mapping |
| 7 | Answer key & assessment generation | `gemini_service.generate_answer_key`, `questions.py` (`/answer-key`) | Question editor → Answer key |
| 8 | Faculty review & approval workflow | `papers.py` (`submit`, `approve`, `reject`, `reopen`, `comment`, `versions`, `diff`) | Paper → Review, Versions |
| 9 | Secure document management | `routers/documents.py`, `services/audit.py`, `storage/` | Documents, Admin → Audit logs |
| 10 | Dashboard & analytics | `analytics.py` (`/dashboard`) | Dashboard (per role) |
| 11 | Online answer script evaluation | `gemini_service.evaluate_answer`, `routers/tests.py` (`ai-suggest`, `verify`) | Evaluation |
| 12 | CO–PO attainment analysis | `attainment_service.co_attainment / po_attainment`, `analytics.py` | Attainment & analytics |
| 13 | Online test & practice portal | `routers/student.py`, `routers/tests.py`, `services/test_service.py` | Online tests, My tests, Take test, Practice |
| 14 | Student performance analytics | `attainment_service.performance`, `analytics.py` (`/performance`, `/my-performance`) | Analytics → Student performance, Student dashboard |
| 15 | Bloom's taxonomy & difficulty classification | `gemini_service.classify_question`, `/ai/classify` | Question editor → Suggest Bloom & difficulty |
| 16 | Semantic similarity checker | `services/similarity_service.py`, `gemini_service.embed_texts` | Question editor → Check similar, Duplicate scan, Paper validation |
| 17 | Multi-set question paper generator | `paper_service.build_multi_set`, `papers.py` (`/compare-sets`) | Generate paper (sets), Paper → Compare sets |
| 18 | Formatting & export | `services/export_service.py`, `papers.py` (`/export`, `/preview`) | Paper → Export & QR |
| 19 | Paper authenticity (QR) | `services/qr_service.py`, `routers/verify.py` | Public page `/verify/:token` |
| 20 | Chatbot & voice search | `routers/chat.py`, `gemini_service.parse_search_query` | ✦ chat button (Web Speech API for voice) |
| 21 | Notifications centre | `services/notify.py`, `routers/notifications.py` (hooks in `papers.py`, `tests.py`, `timetable.py`, `badge_service.py`) | 🔔 bell in the top bar |
| 22 | Previous-year paper import | `routers/paper_import.py`, `gemini_service.extract_paper_questions` / `split_paper_text`, prompt `EXTRACT_PAPER_QUESTIONS` | Import old papers |
| 23 | Exam timetable & seating | `services/timetable_service.py` (`build_slots`, `check_clashes`, `seat_session`), `routers/timetable.py` | Timetable & seating, Student → Exam timetable & seat |
| 24 | Student progress & badges | `services/badge_service.py`, `routers/progress.py` | Student → Progress & badges, Staff → Student progress |
| 25 | AI engine (Ollama / Gemini / mock) | `gemini_service._call_json` / `_ollama_json`, `routers/ai_engine.py` | Admin → Settings → AI engine |
| 26 | MongoDB data layer | `app/odm.py`, `models/*`, `services/cloud_db.py` (Atlas move), `migrate_sql_to_mongo.py` | Admin → Database (MongoDB) |

## Key formulas

**CO attainment (per test or subject)**
1. Student CO score % = marks scored ÷ maximum marks of the questions mapped to that CO that the student attempted × 100
2. A student *attains* the CO if the CO score % ≥ target (default 60%, set in Settings)
3. CO attainment % = students attaining ÷ students attempted × 100
4. Level 3 if ≥ 70%, Level 2 if ≥ 60%, Level 1 if ≥ 50%, else 0 (bands set in Settings)

**PO attainment**: PO = Σ(CO level × CO–PO strength) ÷ Σ(CO–PO strength), over COs mapped to that PO.

**Similarity**: cosine similarity of text embeddings (Gemini `gemini-embedding-001`, 768 dimensions, or Ollama `nomic-embed-text`;
an offline hashed n-gram embedding is used in mock mode). ≥ 0.90 → likely duplicate, ≥ 0.80 → similar (configurable).

**Paper authenticity**: on approval a random token goes into the QR code, and a SHA-256 hash of the
paper's content (questions, marks, order) is stored. The verify page recomputes the hash, so any change
after approval shows "modified after approval".

## How "AI only suggests" is enforced in the code

* AI questions are saved with `status = "draft"`; a paper cannot be **approved** while any question is a draft.
* AI answer keys are returned to the editor and saved only when faculty press *Save*/*Approve*;
  marking points must add up to the question's marks.
* AI evaluation fills `ai_suggested_marks` only. `final_marks` is set only by
  `PUT /api/tests/answers/{id}` (faculty) or by the explicit, logged *Accept remaining AI marks* action.
  Analytics use `final_marks` only.
* AI marks are clamped so they can never exceed the marks of a point or question.
* Blueprint validation is rule-based (no AI). A failed check can only be overridden with a written
  justification, which is stored and logged.
