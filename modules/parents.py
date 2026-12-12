import pandas as pd
import streamlit as st
from components.ui import metric_card, status_badge, empty_state


def render(conn, user):
    st.title("👨‍👩‍👧 Parent Portal")
    st.caption("Read-only view. Parents cannot modify academic or financial records.")

    parent_id = user.get("linked_parent_id")
    if not parent_id:
        st.warning("Your account isn't linked to a parent profile yet. Contact your academy administrator.")
        st.stop()

    children = conn.execute(
        """SELECT s.* FROM students s JOIN parent_student_links l ON l.student_id=s.id WHERE l.parent_id=?""",
        (parent_id,)
    ).fetchall()
    if not children:
        empty_state("No children linked to your account yet.")
        st.stop()

    names = [c["name"] for c in children]
    pick = st.selectbox("Select child", names)
    child = next(c for c in children if c["name"] == pick)
    sid = child["id"]

    class_row = conn.execute("SELECT name FROM classes WHERE id=?", (child["class_id"],)).fetchone()

    c1, c2, c3 = st.columns(3)
    with c1: metric_card("Class", class_row["name"] if class_row else "Unassigned")
    with c2: metric_card("Status", child["status"].title())
    with c3: metric_card("Admission Date", child["admission_date"] or "—")

    tabs = st.tabs(["Attendance", "Fee Status", "Exam Results", "Timetable", "Announcements"])

    with tabs[0]:
        rows = conn.execute("SELECT date, status FROM attendance WHERE student_id=? ORDER BY date DESC LIMIT 30", (sid,)).fetchall()
        if rows:
            df = pd.DataFrame([dict(r) for r in rows])
            pct = (df["status"].isin(["present", "late"]).sum() / len(df) * 100)
            st.metric("Attendance (last 30 records)", f"{pct:.0f}%")
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            empty_state("No attendance records yet.")

    with tabs[1]:
        rows = conn.execute(
            """SELECT i.period, (i.amount_due - i.discount) due, COALESCE(SUM(p.amount),0) paid, i.status
               FROM invoices i LEFT JOIN payments p ON p.invoice_id=i.id WHERE i.student_id=? GROUP BY i.id ORDER BY i.period DESC""",
            (sid,)
        ).fetchall()
        if rows:
            df = pd.DataFrame([dict(r) for r in rows])
            st.dataframe(df, use_container_width=True, hide_index=True)
            payments = conn.execute(
                """SELECT p.amount, p.method, p.paid_at, p.receipt_no FROM payments p JOIN invoices i ON p.invoice_id=i.id
                   WHERE i.student_id=? ORDER BY p.paid_at DESC""", (sid,)
            ).fetchall()
            st.markdown("##### Payment History")
            if payments:
                st.dataframe(pd.DataFrame([dict(r) for r in payments]), use_container_width=True, hide_index=True)
        else:
            empty_state("No fee records yet.")

    with tabs[2]:
        rows = conn.execute(
            """SELECT e.name exam, sub.name subject, m.marks_obtained, sub.max_marks
               FROM marks m JOIN subjects sub ON m.subject_id=sub.id JOIN examinations e ON sub.exam_id=e.id
               WHERE m.student_id=?""", (sid,)
        ).fetchall()
        if rows:
            df = pd.DataFrame([dict(r) for r in rows])
            df["percentage"] = (df["marks_obtained"] / df["max_marks"] * 100).round(1)
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            empty_state("No exam results yet.")

    with tabs[3]:
        if class_row:
            crow = conn.execute("SELECT days, start_time, end_time, name as cname FROM classes WHERE id=?", (child["class_id"],)).fetchone()
            st.markdown(f"**{crow['cname']}** — {crow['days']} — {crow['start_time']} to {crow['end_time']}")
        else:
            empty_state("No class assigned yet.")

    with tabs[4]:
        rows = conn.execute("SELECT title, body, created_at FROM notifications WHERE academy_id=? ORDER BY created_at DESC LIMIT 10", (user["academy_id"],)).fetchall()
        if rows:
            for r in rows:
                st.info(f"**{r['title']}**  \n{r['body']}  \n_{r['created_at']}_")
        else:
            empty_state("No announcements yet.")
