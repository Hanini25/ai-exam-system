-- =====================================================================
-- AI-Based Question Paper Generation and CO-PO Mapping System
-- MySQL 8 schema
-- P.T. Lee Chengalvaraya Naicker Polytechnic College
--
-- You can run this file in MySQL Workbench, OR simply run `python seed.py`
-- which creates the same tables automatically through SQLAlchemy.
-- =====================================================================

CREATE DATABASE IF NOT EXISTS ai_exam_system CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE ai_exam_system;

-- ---------- Academic configuration (Module 2) ----------
CREATE TABLE departments (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL UNIQUE,
  code VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE programmes (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(160) NOT NULL,
  code VARCHAR(30) NOT NULL UNIQUE,
  department_id INT NOT NULL,
  FOREIGN KEY (department_id) REFERENCES departments(id)
);

CREATE TABLE semesters (
  id INT AUTO_INCREMENT PRIMARY KEY,
  number INT NOT NULL UNIQUE,
  name VARCHAR(40) NOT NULL
);

CREATE TABLE subjects (
  id INT AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(30) NOT NULL UNIQUE,
  name VARCHAR(160) NOT NULL,
  semester_id INT NOT NULL,
  department_id INT NOT NULL,
  programme_id INT NOT NULL,
  credits INT NOT NULL DEFAULT 3,
  FOREIGN KEY (semester_id) REFERENCES semesters(id),
  FOREIGN KEY (department_id) REFERENCES departments(id),
  FOREIGN KEY (programme_id) REFERENCES programmes(id)
);

-- ---------- Users & security (Module 1, 9) ----------
CREATE TABLE users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  email VARCHAR(160) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role VARCHAR(20) NOT NULL,             -- admin / faculty / reviewer / student
  department_id INT NULL,
  register_no VARCHAR(40) NULL,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at DATETIME NOT NULL,
  INDEX ix_users_role (role),
  FOREIGN KEY (department_id) REFERENCES departments(id)
);

CREATE TABLE audit_logs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NULL,
  action VARCHAR(60) NOT NULL,
  entity VARCHAR(60) NULL,
  entity_id INT NULL,
  details TEXT NULL,
  ip VARCHAR(64) NULL,
  timestamp DATETIME NOT NULL,
  INDEX ix_audit_action (action),
  INDEX ix_audit_time (timestamp),
  FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE settings (
  `key` VARCHAR(80) PRIMARY KEY,
  value TEXT NOT NULL
);

-- ---------- Syllabus, units, topics (Module 3) ----------
CREATE TABLE syllabus_versions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  subject_id INT NOT NULL,
  version VARCHAR(30) NOT NULL,
  regulation VARCHAR(60) NULL,
  file_path VARCHAR(400) NULL,
  original_name VARCHAR(255) NULL,
  extracted_text TEXT NULL,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  uploaded_by INT NULL,
  uploaded_at DATETIME NOT NULL,
  FOREIGN KEY (subject_id) REFERENCES subjects(id),
  FOREIGN KEY (uploaded_by) REFERENCES users(id)
);

CREATE TABLE units (
  id INT AUTO_INCREMENT PRIMARY KEY,
  subject_id INT NOT NULL,
  unit_no INT NOT NULL,
  title VARCHAR(200) NOT NULL,
  UNIQUE KEY uq_unit (subject_id, unit_no),
  FOREIGN KEY (subject_id) REFERENCES subjects(id)
);

CREATE TABLE topics (
  id INT AUTO_INCREMENT PRIMARY KEY,
  unit_id INT NOT NULL,
  title VARCHAR(255) NOT NULL,
  FOREIGN KEY (unit_id) REFERENCES units(id)
);

-- ---------- Outcomes (Module 6, 12) ----------
CREATE TABLE course_outcomes (
  id INT AUTO_INCREMENT PRIMARY KEY,
  subject_id INT NOT NULL,
  co_code VARCHAR(10) NOT NULL,
  description TEXT NOT NULL,
  UNIQUE KEY uq_co (subject_id, co_code),
  FOREIGN KEY (subject_id) REFERENCES subjects(id)
);

CREATE TABLE programme_outcomes (
  id INT AUTO_INCREMENT PRIMARY KEY,
  programme_id INT NOT NULL,
  po_code VARCHAR(10) NOT NULL,
  description TEXT NOT NULL,
  UNIQUE KEY uq_po (programme_id, po_code),
  FOREIGN KEY (programme_id) REFERENCES programmes(id)
);

CREATE TABLE co_po_matrix (
  id INT AUTO_INCREMENT PRIMARY KEY,
  co_id INT NOT NULL,
  po_id INT NOT NULL,
  strength INT NOT NULL,                 -- 1 low, 2 medium, 3 high
  UNIQUE KEY uq_copo (co_id, po_id),
  FOREIGN KEY (co_id) REFERENCES course_outcomes(id) ON DELETE CASCADE,
  FOREIGN KEY (po_id) REFERENCES programme_outcomes(id) ON DELETE CASCADE
);

-- ---------- Exam blueprint (Module 2, 5) ----------
CREATE TABLE exam_templates (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(160) NOT NULL,
  subject_id INT NULL,
  total_marks INT NOT NULL,
  duration_minutes INT NOT NULL,
  instructions TEXT NULL,
  sections JSON NOT NULL,
  rules JSON NOT NULL,
  created_at DATETIME NOT NULL,
  FOREIGN KEY (subject_id) REFERENCES subjects(id)
);

-- ---------- Question bank (Module 3, 4, 7, 15, 16) ----------
CREATE TABLE questions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  subject_id INT NOT NULL,
  unit_id INT NULL,
  topic_id INT NULL,
  text TEXT NOT NULL,
  type VARCHAR(10) NOT NULL,             -- mcq / short / long / fill
  options JSON NULL,
  correct_option INT NULL,
  marks INT NOT NULL,
  difficulty VARCHAR(10) NOT NULL,
  bloom_level VARCHAR(12) NOT NULL,
  co_id INT NULL,
  source VARCHAR(10) NOT NULL,           -- AI / manual / import
  status VARCHAR(10) NOT NULL,           -- draft / approved
  embedding JSON NULL,
  created_by INT NULL,
  created_at DATETIME NOT NULL,
  updated_at DATETIME NOT NULL,
  INDEX ix_q_subject (subject_id),
  INDEX ix_q_unit (unit_id),
  FOREIGN KEY (subject_id) REFERENCES subjects(id),
  FOREIGN KEY (unit_id) REFERENCES units(id),
  FOREIGN KEY (topic_id) REFERENCES topics(id),
  FOREIGN KEY (co_id) REFERENCES course_outcomes(id),
  FOREIGN KEY (created_by) REFERENCES users(id)
);

CREATE TABLE answer_keys (
  id INT AUTO_INCREMENT PRIMARY KEY,
  question_id INT NOT NULL UNIQUE,
  model_answer TEXT NOT NULL,
  marking_points JSON NOT NULL,
  status VARCHAR(10) NOT NULL,
  source VARCHAR(10) NOT NULL,
  updated_by INT NULL,
  updated_at DATETIME NOT NULL,
  FOREIGN KEY (question_id) REFERENCES questions(id) ON DELETE CASCADE,
  FOREIGN KEY (updated_by) REFERENCES users(id)
);

-- ---------- Question papers & workflow (Module 4, 8, 9, 17, 18, 19) ----------
CREATE TABLE question_papers (
  id INT AUTO_INCREMENT PRIMARY KEY,
  subject_id INT NOT NULL,
  template_id INT NOT NULL,
  exam_name VARCHAR(160) NOT NULL,
  exam_date VARCHAR(20) NULL,
  set_label VARCHAR(2) NOT NULL DEFAULT 'A',
  group_code VARCHAR(40) NULL,
  status VARCHAR(15) NOT NULL,           -- draft / under_review / approved / rejected
  version INT NOT NULL DEFAULT 1,
  validation_override TEXT NULL,
  released BOOLEAN NOT NULL DEFAULT FALSE,
  qr_token VARCHAR(64) NULL UNIQUE,
  content_hash VARCHAR(64) NULL,
  created_by INT NULL,
  approved_by INT NULL,
  approved_at DATETIME NULL,
  created_at DATETIME NOT NULL,
  INDEX ix_paper_status (status),
  INDEX ix_paper_group (group_code),
  FOREIGN KEY (subject_id) REFERENCES subjects(id),
  FOREIGN KEY (template_id) REFERENCES exam_templates(id),
  FOREIGN KEY (created_by) REFERENCES users(id),
  FOREIGN KEY (approved_by) REFERENCES users(id)
);

CREATE TABLE paper_questions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  paper_id INT NOT NULL,
  question_id INT NOT NULL,
  section VARCHAR(40) NOT NULL,
  question_no INT NOT NULL,
  position INT NOT NULL,
  marks INT NOT NULL,
  FOREIGN KEY (paper_id) REFERENCES question_papers(id) ON DELETE CASCADE,
  FOREIGN KEY (question_id) REFERENCES questions(id)
);

CREATE TABLE paper_versions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  paper_id INT NOT NULL,
  version INT NOT NULL,
  snapshot JSON NOT NULL,
  note VARCHAR(255) NULL,
  changed_by INT NULL,
  changed_at DATETIME NOT NULL,
  FOREIGN KEY (paper_id) REFERENCES question_papers(id) ON DELETE CASCADE,
  FOREIGN KEY (changed_by) REFERENCES users(id)
);

CREATE TABLE review_comments (
  id INT AUTO_INCREMENT PRIMARY KEY,
  paper_id INT NOT NULL,
  user_id INT NOT NULL,
  comment TEXT NOT NULL,
  action VARCHAR(20) NULL,
  created_at DATETIME NOT NULL,
  FOREIGN KEY (paper_id) REFERENCES question_papers(id) ON DELETE CASCADE,
  FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE exported_files (
  id INT AUTO_INCREMENT PRIMARY KEY,
  paper_id INT NULL,
  kind VARCHAR(20) NOT NULL,
  fmt VARCHAR(5) NOT NULL,
  file_name VARCHAR(255) NOT NULL,
  file_path VARCHAR(400) NOT NULL,
  created_by INT NULL,
  created_at DATETIME NOT NULL,
  FOREIGN KEY (paper_id) REFERENCES question_papers(id) ON DELETE SET NULL,
  FOREIGN KEY (created_by) REFERENCES users(id)
);

-- ---------- Online tests & evaluation (Module 11, 12, 13, 14) ----------
CREATE TABLE tests (
  id INT AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(160) NOT NULL,
  subject_id INT NOT NULL,
  paper_id INT NULL,
  question_ids JSON NULL,
  start_time DATETIME NULL,
  end_time DATETIME NULL,
  duration_minutes INT NOT NULL DEFAULT 60,
  is_practice BOOLEAN NOT NULL DEFAULT FALSE,
  randomise BOOLEAN NOT NULL DEFAULT TRUE,
  published BOOLEAN NOT NULL DEFAULT TRUE,
  results_released BOOLEAN NOT NULL DEFAULT FALSE,
  created_by INT NULL,
  created_at DATETIME NOT NULL,
  FOREIGN KEY (subject_id) REFERENCES subjects(id),
  FOREIGN KEY (paper_id) REFERENCES question_papers(id),
  FOREIGN KEY (created_by) REFERENCES users(id)
);

CREATE TABLE test_attempts (
  id INT AUTO_INCREMENT PRIMARY KEY,
  test_id INT NOT NULL,
  student_id INT NOT NULL,
  started_at DATETIME NOT NULL,
  deadline DATETIME NULL,
  submitted_at DATETIME NULL,
  auto_submitted BOOLEAN NOT NULL DEFAULT FALSE,
  question_order JSON NOT NULL,
  option_orders JSON NULL,
  status VARCHAR(15) NOT NULL,           -- in_progress / submitted / evaluated
  total_marks FLOAT NULL,
  UNIQUE KEY uq_attempt (test_id, student_id),
  FOREIGN KEY (test_id) REFERENCES tests(id) ON DELETE CASCADE,
  FOREIGN KEY (student_id) REFERENCES users(id)
);

CREATE TABLE student_answers (
  id INT AUTO_INCREMENT PRIMARY KEY,
  attempt_id INT NOT NULL,
  question_id INT NOT NULL,
  answer_text TEXT NULL,
  selected_option INT NULL,
  ai_suggested_marks FLOAT NULL,
  ai_justification JSON NULL,
  final_marks FLOAT NULL,                -- set ONLY after faculty verification (or MCQ auto-grade)
  verified_by INT NULL,
  verified_at DATETIME NULL,
  faculty_remark TEXT NULL,
  UNIQUE KEY uq_answer (attempt_id, question_id),
  FOREIGN KEY (attempt_id) REFERENCES test_attempts(id) ON DELETE CASCADE,
  FOREIGN KEY (question_id) REFERENCES questions(id),
  FOREIGN KEY (verified_by) REFERENCES users(id)
);
