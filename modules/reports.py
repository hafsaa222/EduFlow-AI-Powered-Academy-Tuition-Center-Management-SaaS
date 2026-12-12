import datetime as dt
import pandas as pd
import streamlit as st
from components.ui import bar_chart, empty_state

REPORTS = [
    "Student Enrollment Report",
    "Monthly Attendance Report",
    "Fee Collection Report",
    "Outstanding Fee Report",
    "Teacher Performance Report",
    "Student Examination Report",
    "Expense Report",
    "Income Report",
    "Class-wise Performance",
    "Academy Growth Report",
]


def render(conn, user):
    aid = user["academy_id"]
    st.title("📈 Advanced Analytics & Reports")

    report = st.selectbox("Choose a report", REPORTS)
    c1, c2 = st.columns(2)
    with c1:
        start = st.date_input("From", value=dt.date.today() - dt.timedelta(days=90))
    with c2:
        end = st.date_input("To", value=dt.date.today())

    df = pd.DataFrame()

    if report == "Student Enrollment Report":
        rows = conn.execute("SELECT student_code, name, admission_date, status FROM students WHERE academy_id=? AND admission_date BETWEEN ? AND ?",
                             (aid, str(start), str(end))).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])

    elif report == "Monthly Attendance Report":
        rows = conn.execute(
            "SELECT date, status, COUNT(*) c FROM attendance WHERE academy_id=? AND date BETWEEN ? AND ? GROUP BY date, status",
            (aid, str(start), str(end))
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if not df.empty:
            pivot = df.pivot_table(index="date", columns="status", values="c", fill_value=0).reset_index()
            df = pivot

    elif report == "Fee Collection Report":
        rows = conn.execute(
            """SELECT s.name, i.period, p.amount, p.method, p.paid_at FROM payments p
               JOIN invoices i ON p.invoice_id=i.id JOIN students s ON s.id=i.student_id
               WHERE p.academy_id=? AND p.paid_at BETWEEN ? AND ?""", (aid, str(start), str(end))
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])

    elif report == "Outstanding Fee Report":
        rows = conn.execute(
            """SELECT s.name, i.period, (i.amount_due-i.discount) due, COALESCE((SELECT SUM(amount) FROM payments WHERE invoice_id=i.id),0) paid, i.status
               FROM invoices i JOIN students s ON s.id=i.student_id WHERE i.academy_id=? AND i.status != 'paid'""", (aid,)
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if not df.empty:
            df["balance"] = df["due"] - df["paid"]

    elif report == "Teacher Performance Report":
        rows = conn.execute(
            """SELECT t.name teacher, c.name class_name,
               (SELECT COUNT(*) FROM students s WHERE s.class_id=c.id AND s.status='active') enrolled,
               (SELECT AVG(m.marks_obtained/sub.max_marks*100) FROM marks m JOIN subjects sub ON m.subject_id=sub.id
                JOIN examinations e ON sub.exam_id=e.id WHERE e.class_id=c.id) avg_result_pct
               FROM teachers t JOIN classes c ON c.teacher_id=t.id WHERE t.academy_id=?""", (aid,)
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if not df.empty:
            df["avg_result_pct"] = df["avg_result_pct"].round(1)

    elif report == "Student Examination Report":
        rows = conn.execute(
            """SELECT s.name student, e.name exam, sub.name subject, m.marks_obtained, sub.max_marks
               FROM marks m JOIN subjects sub ON m.subject_id=sub.id JOIN examinations e ON sub.exam_id=e.id
               JOIN students s ON m.student_id=s.id WHERE m.academy_id=?""", (aid,)
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])

    elif report == "Expense Report":
        rows = conn.execute("SELECT category, description, amount, expense_date FROM expenses WHERE academy_id=? AND expense_date BETWEEN ? AND ?",
                             (aid, str(start), str(end))).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])

    elif report == "Income Report":
        rows = conn.execute(
            """SELECT i.period, SUM(p.amount) income FROM payments p JOIN invoices i ON p.invoice_id=i.id
               WHERE p.academy_id=? AND p.paid_at BETWEEN ? AND ? GROUP BY i.period""", (aid, str(start), str(end))
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])

    elif report == "Class-wise Performance":
        rows = conn.execute(
            """SELECT c.name class_name, AVG(m.marks_obtained/sub.max_marks*100) avg_pct
               FROM classes c JOIN examinations e ON e.class_id=c.id JOIN subjects sub ON sub.exam_id=e.id
               JOIN marks m ON m.subject_id=sub.id WHERE c.academy_id=? GROUP BY c.id""", (aid,)
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if not df.empty:
            df["avg_pct"] = df["avg_pct"].round(1)
            bar_chart(df, "class_name", "avg_pct", "Average Result % by Class")

    elif report == "Academy Growth Report":
        rows = conn.execute("SELECT admission_date FROM students WHERE academy_id=?", (aid,)).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if not df.empty:
            df["month"] = pd.to_datetime(df["admission_date"]).dt.strftime("%Y-%m")
            growth = df.groupby("month").size().reset_index(name="new_students")
            bar_chart(growth, "month", "new_students", "New Admissions per Month")
            df = growth

    st.markdown(f"#### {report}")
    if df.empty:
        empty_state("No data available for this report yet.")
    else:
        st.dataframe(df, use_container_width=True, hide_index=True)
        st.download_button(f"⬇️ Export '{report}' to CSV", df.to_csv(index=False).encode(),
                            f"{report.lower().replace(' ', '_')}.csv", "text/csv")
