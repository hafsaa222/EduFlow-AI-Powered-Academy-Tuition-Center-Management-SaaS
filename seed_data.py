"""
Creates one clearly-labelled demo academy with realistic sample data so the
app isn't empty on first launch. Safe to re-run (checks before inserting).
Call reset_demo_data(conn) to wipe and regenerate it.
"""
import datetime as dt
import random
from auth.core import hash_password

DEMO_ACADEMY_NAME = "Bright Future Academy (DEMO)"


def _academy_id(conn):
    row = conn.execute("SELECT id FROM academies WHERE name = ?", (DEMO_ACADEMY_NAME,)).fetchone()
    return row["id"] if row else None


def demo_data_exists(conn) -> bool:
    return _academy_id(conn) is not None


def reset_demo_data(conn):
    aid = _academy_id(conn)
    if aid:
        for table in ["marks", "subjects", "examinations", "payments", "invoices", "attendance",
                      "teacher_attendance", "salary_records", "expenses", "admissions",
                      "automation_rules", "notifications", "parent_student_links", "parents",
                      "students", "classes", "courses", "teachers", "branches", "audit_logs"]:
            conn.execute(f"DELETE FROM {table} WHERE academy_id = ?", (aid,))
        conn.execute("DELETE FROM users WHERE academy_id = ?", (aid,))
        conn.execute("DELETE FROM academies WHERE id = ?", (aid,))
        conn.commit()
    seed_demo_data(conn)


def seed_demo_data(conn):
    if demo_data_exists(conn):
        return

    today = dt.date.today()
    cur = conn.cursor()

    cur.execute(
        "INSERT INTO academies (name, plan, subscription_status, trial_ends_at, subscription_ends_at) VALUES (?,?,?,?,?)",
        (DEMO_ACADEMY_NAME, "PROFESSIONAL", "active", None, str(today + dt.timedelta(days=300))),
    )
    aid = cur.lastrowid

    cur.execute("INSERT INTO branches (academy_id, name, is_main) VALUES (?,?,1)", (aid, "Main Campus"))
    branch_id = cur.lastrowid

    # Users
    demo_users = [
        ("Ayesha Khan", "owner@demo.eduflow", "academy_owner"),
        ("Bilal Ahmed", "admin@demo.eduflow", "administrator"),
        ("Sara Malik", "accountant@demo.eduflow", "accountant"),
    ]
    for name, email, role in demo_users:
        cur.execute(
            "INSERT INTO users (academy_id, name, email, password_hash, role) VALUES (?,?,?,?,?)",
            (aid, name, email, hash_password("Demo@123"), role),
        )

    # Super admin (platform-level, academy_id NULL)
    exists = conn.execute("SELECT 1 FROM users WHERE email = ?", ("superadmin@eduflow.app",)).fetchone()
    if not exists:
        cur.execute(
            "INSERT INTO users (academy_id, name, email, password_hash, role) VALUES (NULL,?,?,?,?)",
            ("Platform Super Admin", "superadmin@eduflow.app", hash_password("SuperAdmin@123"), "super_admin"),
        )

    # Courses
    courses = [("Matriculation Science", "2 years", 3000), ("O-Level Prep", "3 years", 4500), ("Spoken English", "6 months", 1500)]
    course_ids = []
    for name, duration, fee in courses:
        cur.execute("INSERT INTO courses (academy_id, name, duration, fee) VALUES (?,?,?,?)", (aid, name, duration, fee))
        course_ids.append(cur.lastrowid)

    # Teachers
    teacher_names = [("Dr. Imran Siddiqui", "Physics"), ("Ms. Hina Raza", "Mathematics"),
                      ("Mr. Usman Tariq", "English"), ("Ms. Zara Sheikh", "Chemistry")]
    teacher_ids = []
    for name, subject in teacher_names:
        cur.execute(
            "INSERT INTO teachers (academy_id, name, phone, email, subject, monthly_salary) VALUES (?,?,?,?,?,?)",
            (aid, name, f"0300-{random.randint(1000000,9999999)}", f"{name.split()[1].lower()}@demo.eduflow", subject, random.choice([45000, 55000, 60000])),
        )
        teacher_ids.append(cur.lastrowid)

    # Classes
    class_defs = [
        ("Class 9 - Batch A", course_ids[0], teacher_ids[0], "08:00", "10:00", "Mon,Wed,Fri", 3500),
        ("Class 10 - Batch A", course_ids[0], teacher_ids[1], "10:00", "12:00", "Mon,Wed,Fri", 3800),
        ("O-Level Batch 1", course_ids[1], teacher_ids[2], "14:00", "16:00", "Tue,Thu", 5000),
        ("Spoken English Evening", course_ids[2], teacher_ids[3], "17:00", "18:30", "Mon,Tue,Wed,Thu", 1800),
    ]
    class_ids = []
    for name, cid, tid, st_, et_, days, fee in class_defs:
        cur.execute(
            "INSERT INTO classes (academy_id, branch_id, course_id, name, teacher_id, capacity, start_time, end_time, days, monthly_fee) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (aid, branch_id, cid, name, tid, 30, st_, et_, days, fee),
        )
        class_ids.append(cur.lastrowid)

    # Students
    first_names = ["Ali", "Fatima", "Hamza", "Ayesha", "Bilal", "Zainab", "Omar", "Mahnoor", "Ahmed", "Sana",
                   "Noman", "Kiran", "Faizan", "Aliya", "Saad", "Rabia", "Talha", "Mehak", "Hassan", "Iqra"]
    last_names = ["Khan", "Ahmed", "Malik", "Raza", "Siddiqui", "Sheikh", "Baig", "Qureshi"]

    student_ids = []
    for i in range(1, 41):
        name = f"{random.choice(first_names)} {random.choice(last_names)}"
        class_id = random.choice(class_ids)
        status = "active" if i <= 37 else random.choice(["inactive", "graduated"])
        admission_date = str(today - dt.timedelta(days=random.randint(10, 500)))
        code = f"BFA-{1000+i}"
        cur.execute(
            """INSERT INTO students (academy_id, student_code, name, phone, guardian_name, guardian_phone,
               class_id, admission_date, status) VALUES (?,?,?,?,?,?,?,?,?)""",
            (aid, code, name, f"03{random.randint(10,99)}-{random.randint(1000000,9999999)}",
             f"Mr./Mrs. {random.choice(last_names)}", f"03{random.randint(10,99)}-{random.randint(1000000,9999999)}",
             class_id, admission_date, status),
        )
        student_ids.append(cur.lastrowid)

    # Parents linked to first 15 students
    for sid in student_ids[:15]:
        srow = conn.execute("SELECT guardian_name, guardian_phone FROM students WHERE id=?", (sid,)).fetchone()
        cur.execute("INSERT INTO parents (academy_id, name, phone) VALUES (?,?,?)", (aid, srow["guardian_name"], srow["guardian_phone"]))
        pid = cur.lastrowid
        cur.execute("INSERT INTO parent_student_links (parent_id, student_id) VALUES (?,?)", (pid, sid))
        email = f"parent{sid}@demo.eduflow"
        if not conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            cur.execute(
                "INSERT INTO users (academy_id, name, email, password_hash, role, linked_parent_id) VALUES (?,?,?,?,?,?)",
                (aid, srow["guardian_name"] or "Parent", email, hash_password("Demo@123"), "parent", pid),
            )

    # Teacher login for first teacher
    cur.execute(
        "INSERT INTO users (academy_id, name, email, password_hash, role, linked_teacher_id) VALUES (?,?,?,?,?,?)",
        (aid, teacher_names[0][0], "teacher@demo.eduflow", hash_password("Demo@123"), "teacher", teacher_ids[0]),
    )

    # Attendance for the last 20 days
    for d in range(20):
        date_ = str(today - dt.timedelta(days=d))
        for sid in student_ids:
            srow = conn.execute("SELECT class_id, status FROM students WHERE id=?", (sid,)).fetchone()
            if srow["status"] != "active":
                continue
            roll = random.random()
            att_status = "present" if roll > 0.12 else ("late" if roll > 0.06 else "absent")
            try:
                cur.execute(
                    "INSERT INTO attendance (academy_id, student_id, class_id, date, status) VALUES (?,?,?,?,?)",
                    (aid, sid, srow["class_id"], date_, att_status),
                )
            except Exception:
                pass

    # Invoices + payments for last 4 months
    for m_offset in range(4):
        period_date = (today.replace(day=1) - dt.timedelta(days=30 * m_offset))
        period = period_date.strftime("%Y-%m")
        for sid in student_ids:
            srow = conn.execute("SELECT class_id, status FROM students WHERE id=?", (sid,)).fetchone()
            if srow["status"] != "active":
                continue
            crow = conn.execute("SELECT monthly_fee FROM classes WHERE id=?", (srow["class_id"],)).fetchone()
            amount = crow["monthly_fee"] if crow else 3000
            try:
                cur.execute(
                    "INSERT INTO invoices (academy_id, student_id, period, amount_due, status, due_date) VALUES (?,?,?,?,?,?)",
                    (aid, sid, period, amount, "unpaid", str(period_date + dt.timedelta(days=10))),
                )
                inv_id = cur.lastrowid
                pay_roll = random.random()
                if pay_roll > 0.2:
                    paid_amount = amount if pay_roll > 0.35 else round(amount * 0.5, 2)
                    cur.execute(
                        "INSERT INTO payments (academy_id, invoice_id, amount, method, paid_at, receipt_no) VALUES (?,?,?,?,?,?)",
                        (aid, inv_id, paid_amount, random.choice(["cash", "bank_transfer", "online"]),
                         str(period_date + dt.timedelta(days=random.randint(1, 9))), f"RCPT-{inv_id:05d}"),
                    )
                    new_status = "paid" if paid_amount >= amount else "partial"
                    cur.execute("UPDATE invoices SET status=? WHERE id=?", (new_status, inv_id))
                elif period_date < today.replace(day=1):
                    cur.execute("UPDATE invoices SET status='overdue' WHERE id=?", (inv_id,))
            except Exception:
                pass

    # Expenses
    expense_rows = [
        ("salary", "Teacher salaries", 215000), ("rent", "Campus rent", 60000),
        ("utilities", "Electricity bill", 18000), ("maintenance", "AC servicing", 7000),
        ("other", "Stationery & supplies", 9000),
    ]
    for m_offset in range(4):
        period_date = (today.replace(day=5) - dt.timedelta(days=30 * m_offset))
        for category, desc, amount in expense_rows:
            cur.execute(
                "INSERT INTO expenses (academy_id, category, description, amount, expense_date) VALUES (?,?,?,?,?)",
                (aid, category, desc, amount * random.uniform(0.9, 1.1), str(period_date)),
            )

    # Examinations + marks
    cur.execute("INSERT INTO examinations (academy_id, name, class_id, exam_date) VALUES (?,?,?,?)",
                (aid, "Mid-Term Exam", class_ids[0], str(today - dt.timedelta(days=30))))
    exam_id = cur.lastrowid
    subj_ids = []
    for subj in ["Physics", "Mathematics", "English"]:
        cur.execute("INSERT INTO subjects (academy_id, exam_id, name, max_marks) VALUES (?,?,?,100)", (aid, exam_id, subj))
        subj_ids.append(cur.lastrowid)
    class0_students = [sid for sid in student_ids if conn.execute("SELECT class_id FROM students WHERE id=?", (sid,)).fetchone()["class_id"] == class_ids[0]]
    for sid in class0_students:
        for subj_id in subj_ids:
            cur.execute("INSERT INTO marks (academy_id, subject_id, student_id, marks_obtained) VALUES (?,?,?,?)",
                        (aid, subj_id, sid, round(random.uniform(35, 98), 1)))

    # Pending admissions
    for name in ["Hira Yousaf", "Danish Raza", "Komal Aslam"]:
        cur.execute(
            "INSERT INTO admissions (academy_id, student_name, guardian_name, guardian_phone, course_id, status) VALUES (?,?,?,?,?,'pending')",
            (aid, name, f"Guardian of {name}", f"0300-{random.randint(1000000,9999999)}", random.choice(course_ids)),
        )

    # Automation rules - all enabled by default
    rule_keys = [
        "monthly_fee_generation", "overdue_fee_detection", "fee_reminder_generation",
        "repeated_absence_alerts", "exam_reminders", "monthly_attendance_summary",
        "monthly_financial_summary", "pending_payment_alerts", "new_admission_notifications",
        "daily_activity_summary",
    ]
    for rk in rule_keys:
        cur.execute("INSERT INTO automation_rules (academy_id, rule_key, is_enabled) VALUES (?,?,1)", (aid, rk))

    # Notifications
    for title, body in [
        ("New admission received", "Hira Yousaf submitted an online application."),
        ("Overdue fees detected", "5 invoices are now overdue for this month."),
        ("Low attendance alert", "2 students have attendance below 75% this month."),
    ]:
        cur.execute("INSERT INTO notifications (academy_id, title, body, audience) VALUES (?,?,?,'owner')", (aid, title, body))

    conn.commit()
