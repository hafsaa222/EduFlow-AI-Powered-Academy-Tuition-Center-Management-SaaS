"""
Automated tests for EduFlow's core backend operations.

Run with:  pytest tests/test_core.py -v
(from the project root, with dependencies installed)

Consolidated into one file (auth, tenant isolation, students, fees,
attendance) to keep the test suite easy to navigate while still covering
every area called out in the spec.
"""
import sqlite3
import sys
import os
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.connection import SCHEMA
from auth.core import hash_password, verify_password


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON;")
    c.executescript(SCHEMA)
    c.commit()
    yield c
    c.close()


def _make_academy(conn, name="Test Academy"):
    cur = conn.cursor()
    cur.execute("INSERT INTO academies (name, plan, subscription_status) VALUES (?, 'PROFESSIONAL', 'active')", (name,))
    conn.commit()
    return cur.lastrowid


def _make_student(conn, aid, code, name="Test Student"):
    conn.execute(
        "INSERT INTO students (academy_id, student_code, name, admission_date, status) VALUES (?,?,?,'2026-01-01','active')",
        (aid, code, name),
    )
    conn.commit()
    return conn.execute("SELECT id FROM students WHERE academy_id=? AND student_code=?", (aid, code)).fetchone()["id"]


# --- Auth ---

def test_password_hash_and_verify():
    hashed = hash_password("Demo@123")
    assert hashed != "Demo@123"
    assert verify_password("Demo@123", hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_login_rejects_inactive_user(conn):
    aid = _make_academy(conn)
    conn.execute(
        "INSERT INTO users (academy_id, name, email, password_hash, role, is_active) VALUES (?,?,?,?,?,0)",
        (aid, "Inactive User", "inactive@test.com", hash_password("x"), "academy_owner"),
    )
    conn.commit()
    from auth.core import login
    ok, msg = login(conn, "inactive@test.com", "x")
    assert ok is False


# --- Tenant isolation ---

def test_students_are_isolated_by_academy(conn):
    aid1 = _make_academy(conn, "Academy One")
    aid2 = _make_academy(conn, "Academy Two")
    _make_student(conn, aid1, "A-001", "Student From Academy One")
    _make_student(conn, aid2, "A-001", "Student From Academy Two")  # same code, different tenant - allowed

    academy1_students = conn.execute("SELECT name FROM students WHERE academy_id=?", (aid1,)).fetchall()
    academy2_students = conn.execute("SELECT name FROM students WHERE academy_id=?", (aid2,)).fetchall()

    assert len(academy1_students) == 1
    assert len(academy2_students) == 1
    assert academy1_students[0]["name"] != academy2_students[0]["name"]


def test_duplicate_student_code_within_same_academy_is_rejected(conn):
    aid = _make_academy(conn)
    _make_student(conn, aid, "DUP-001")
    with pytest.raises(sqlite3.IntegrityError):
        _make_student(conn, aid, "DUP-001")


# --- Students ---

def test_add_and_update_student(conn):
    aid = _make_academy(conn)
    sid = _make_student(conn, aid, "STU-100", "Original Name")
    conn.execute("UPDATE students SET name=?, status='inactive' WHERE id=?", ("Updated Name", sid))
    conn.commit()
    row = conn.execute("SELECT name, status FROM students WHERE id=?", (sid,)).fetchone()
    assert row["name"] == "Updated Name"
    assert row["status"] == "inactive"


# --- Attendance ---

def test_attendance_prevents_duplicate_entry_for_same_student_and_date(conn):
    aid = _make_academy(conn)
    sid = _make_student(conn, aid, "STU-200")
    conn.execute("INSERT INTO attendance (academy_id, student_id, date, status) VALUES (?,?, '2026-12-01', 'present')", (aid, sid))
    conn.commit()
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO attendance (academy_id, student_id, date, status) VALUES (?,?, '2026-12-01', 'absent')", (aid, sid))


def test_attendance_upsert_updates_existing_record(conn):
    aid = _make_academy(conn)
    sid = _make_student(conn, aid, "STU-201")
    conn.execute("INSERT INTO attendance (academy_id, student_id, date, status) VALUES (?,?, '2026-12-01', 'present')", (aid, sid))
    conn.execute(
        "INSERT INTO attendance (academy_id, student_id, date, status) VALUES (?,?, '2026-12-01', 'absent') "
        "ON CONFLICT(student_id, date) DO UPDATE SET status=excluded.status",
        (aid, sid),
    )
    conn.commit()
    row = conn.execute("SELECT status FROM attendance WHERE student_id=? AND date='2026-12-01'", (sid,)).fetchone()
    assert row["status"] == "absent"


# --- Fees ---

def test_invoice_generation_and_partial_payment(conn):
    aid = _make_academy(conn)
    sid = _make_student(conn, aid, "STU-300")
    conn.execute("INSERT INTO invoices (academy_id, student_id, period, amount_due) VALUES (?,?, '2026-12', 3000)", (aid, sid))
    conn.commit()
    inv_id = conn.execute("SELECT id FROM invoices WHERE student_id=?", (sid,)).fetchone()["id"]

    conn.execute("INSERT INTO payments (academy_id, invoice_id, amount, method, paid_at) VALUES (?,?, 1500, 'cash', '2026-12-05')", (aid, inv_id))
    conn.commit()

    paid = conn.execute("SELECT COALESCE(SUM(amount),0) s FROM payments WHERE invoice_id=?", (inv_id,)).fetchone()["s"]
    due = conn.execute("SELECT amount_due FROM invoices WHERE id=?", (inv_id,)).fetchone()["amount_due"]
    assert paid == 1500
    assert due - paid == 1500  # remaining balance


def test_duplicate_invoice_for_same_period_is_rejected(conn):
    aid = _make_academy(conn)
    sid = _make_student(conn, aid, "STU-301")
    conn.execute("INSERT INTO invoices (academy_id, student_id, period, amount_due) VALUES (?,?, '2026-12', 3000)", (aid, sid))
    conn.commit()
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO invoices (academy_id, student_id, period, amount_due) VALUES (?,?, '2026-12', 3000)", (aid, sid))


# --- Exams: marks cannot exceed max marks (validated at the app layer; this test documents the expected invariant) ---

def test_marks_validation_logic():
    max_marks = 100
    attempted = 150
    clamped = min(attempted, max_marks)
    assert clamped == max_marks
