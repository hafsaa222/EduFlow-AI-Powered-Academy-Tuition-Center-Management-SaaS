"""
SQLite connection + schema definition for EduFlow.

SQLite is used for both local dev and the default deployment because it
needs zero external setup. To move to PostgreSQL for a multi-instance
production deployment, swap get_connection() for a psycopg2/SQLAlchemy
connection and keep the same table/column names - the SQL in the modules
uses plain parameterized queries (`?` placeholders) and standard types so
the migration is mostly mechanical.
"""
import sqlite3
import streamlit as st
import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS academies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    plan TEXT NOT NULL DEFAULT 'STARTER',
    subscription_status TEXT NOT NULL DEFAULT 'trial',   -- trial, active, expired, cancelled
    trial_ends_at TEXT,
    subscription_ends_at TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS branches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    name TEXT NOT NULL,
    address TEXT,
    is_main INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER REFERENCES academies(id),     -- NULL for super_admin
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,                               -- super_admin, academy_owner, administrator, teacher, accountant, parent
    linked_teacher_id INTEGER,
    linked_parent_id INTEGER,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    name TEXT NOT NULL,
    duration TEXT,
    fee REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS classes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    branch_id INTEGER REFERENCES branches(id),
    course_id INTEGER REFERENCES courses(id),
    name TEXT NOT NULL,                 -- e.g. "Class 9 - Batch A"
    teacher_id INTEGER,
    capacity INTEGER NOT NULL DEFAULT 30,
    start_time TEXT,
    end_time TEXT,
    days TEXT,                          -- e.g. "Mon,Wed,Fri"
    monthly_fee REAL NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS teachers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    name TEXT NOT NULL,
    phone TEXT,
    email TEXT,
    subject TEXT,
    monthly_salary REAL NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    student_code TEXT NOT NULL,
    name TEXT NOT NULL,
    phone TEXT,
    guardian_name TEXT,
    guardian_phone TEXT,
    class_id INTEGER REFERENCES classes(id),
    admission_date TEXT,
    status TEXT NOT NULL DEFAULT 'active',    -- active, inactive, graduated
    photo_path TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(academy_id, student_code)
);

CREATE TABLE IF NOT EXISTS parents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    name TEXT NOT NULL,
    phone TEXT,
    email TEXT
);

CREATE TABLE IF NOT EXISTS parent_student_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id INTEGER NOT NULL REFERENCES parents(id),
    student_id INTEGER NOT NULL REFERENCES students(id)
);

CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    student_id INTEGER NOT NULL REFERENCES students(id),
    class_id INTEGER REFERENCES classes(id),
    date TEXT NOT NULL,
    status TEXT NOT NULL,          -- present, absent, late
    UNIQUE(student_id, date)
);

CREATE TABLE IF NOT EXISTS teacher_attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    teacher_id INTEGER NOT NULL REFERENCES teachers(id),
    date TEXT NOT NULL,
    status TEXT NOT NULL,
    UNIQUE(teacher_id, date)
);

CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    student_id INTEGER NOT NULL REFERENCES students(id),
    period TEXT NOT NULL,            -- "2026-12"
    amount_due REAL NOT NULL,
    discount REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'unpaid',   -- unpaid, partial, paid, overdue
    due_date TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(student_id, period)
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    amount REAL NOT NULL,
    method TEXT NOT NULL,           -- cash, bank_transfer, online, other
    paid_at TEXT NOT NULL,
    recorded_by INTEGER,
    receipt_no TEXT
);

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    category TEXT NOT NULL,          -- salary, rent, utilities, maintenance, other
    description TEXT,
    amount REAL NOT NULL,
    expense_date TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS salary_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    teacher_id INTEGER NOT NULL REFERENCES teachers(id),
    period TEXT NOT NULL,
    amount REAL NOT NULL,
    paid_at TEXT,
    status TEXT NOT NULL DEFAULT 'unpaid',
    UNIQUE(teacher_id, period)
);

CREATE TABLE IF NOT EXISTS examinations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    name TEXT NOT NULL,
    class_id INTEGER REFERENCES classes(id),
    exam_date TEXT
);

CREATE TABLE IF NOT EXISTS subjects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    exam_id INTEGER NOT NULL REFERENCES examinations(id),
    name TEXT NOT NULL,
    max_marks REAL NOT NULL DEFAULT 100
);

CREATE TABLE IF NOT EXISTS marks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    subject_id INTEGER NOT NULL REFERENCES subjects(id),
    student_id INTEGER NOT NULL REFERENCES students(id),
    marks_obtained REAL NOT NULL,
    UNIQUE(subject_id, student_id)
);

CREATE TABLE IF NOT EXISTS admissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    student_name TEXT NOT NULL,
    guardian_name TEXT,
    guardian_phone TEXT,
    course_id INTEGER REFERENCES courses(id),
    document_name TEXT,
    status TEXT NOT NULL DEFAULT 'pending',  -- pending, approved, rejected
    submitted_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS automation_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    rule_key TEXT NOT NULL,
    is_enabled INTEGER NOT NULL DEFAULT 1,
    UNIQUE(academy_id, rule_key)
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER NOT NULL REFERENCES academies(id),
    title TEXT NOT NULL,
    body TEXT,
    audience TEXT NOT NULL DEFAULT 'owner',   -- owner, parent, teacher
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academy_id INTEGER,
    user_id INTEGER,
    action TEXT NOT NULL,
    details TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_students_academy ON students(academy_id);
CREATE INDEX IF NOT EXISTS idx_teachers_academy ON teachers(academy_id);
CREATE INDEX IF NOT EXISTS idx_attendance_academy ON attendance(academy_id, date);
CREATE INDEX IF NOT EXISTS idx_invoices_academy ON invoices(academy_id, period);
CREATE INDEX IF NOT EXISTS idx_expenses_academy ON expenses(academy_id, expense_date);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
"""


@st.cache_resource
def _shared_connection():
    conn = sqlite3.connect(config.DATABASE_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def get_connection():
    """Returns a cached, shared SQLite connection with schema already applied."""
    return _shared_connection()


def log_action(conn, academy_id, user_id, action, details=""):
    conn.execute(
        "INSERT INTO audit_logs (academy_id, user_id, action, details) VALUES (?,?,?,?)",
        (academy_id, user_id, action, details),
    )
    conn.commit()
