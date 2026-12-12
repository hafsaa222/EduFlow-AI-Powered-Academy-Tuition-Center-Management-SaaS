import datetime as dt
import pandas as pd
import streamlit as st
from components.ui import searchable_table, empty_state
from database.connection import log_action


def render(conn, user):
    aid = user["academy_id"]
    st.title("👩‍🏫 Teacher Management")

    tabs = st.tabs(["All Teachers", "Add Teacher", "Teacher Attendance", "Salary Payments"])

    with tabs[0]:
        rows = conn.execute("SELECT * FROM teachers WHERE academy_id=? ORDER BY name", (aid,)).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if df.empty:
            empty_state("No teachers added yet.")
        else:
            searchable_table(df[["name", "subject", "phone", "email", "monthly_salary", "is_active"]],
                              search_cols=["name", "subject", "phone"], key="teachers")
            pick = st.selectbox("Select a teacher to edit", ["—"] + df["name"].tolist())
            if pick != "—":
                trow = df[df["name"] == pick].iloc[0]
                tid = int(trow["id"])
                with st.form(f"edit_teacher_{tid}"):
                    c1, c2 = st.columns(2)
                    with c1:
                        name = st.text_input("Name", value=trow["name"])
                        phone = st.text_input("Phone", value=trow["phone"] or "")
                        subject = st.text_input("Subject", value=trow["subject"] or "")
                    with c2:
                        email = st.text_input("Email", value=trow["email"] or "")
                        salary = st.number_input("Monthly salary", value=float(trow["monthly_salary"]), step=500.0)
                        active = st.checkbox("Active", value=bool(trow["is_active"]))
                    if st.form_submit_button("💾 Save Changes"):
                        conn.execute(
                            "UPDATE teachers SET name=?, phone=?, subject=?, email=?, monthly_salary=?, is_active=? WHERE id=? AND academy_id=?",
                            (name, phone, subject, email, salary, int(active), tid, aid),
                        )
                        conn.commit()
                        st.success("Teacher updated.")
                        st.rerun()

                st.markdown("##### Assigned Classes & Students")
                classes = conn.execute("SELECT id, name FROM classes WHERE academy_id=? AND teacher_id=?", (aid, tid)).fetchall()
                if not classes:
                    empty_state("No classes assigned.")
                for c in classes:
                    cnt = conn.execute("SELECT COUNT(*) c FROM students WHERE class_id=? AND status='active'", (c["id"],)).fetchone()["c"]
                    st.markdown(f"- **{c['name']}** — {cnt} active student(s)")

    with tabs[1]:
        with st.form("add_teacher_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                name = st.text_input("Teacher name *")
                phone = st.text_input("Phone")
                subject = st.text_input("Subject")
            with c2:
                email = st.text_input("Email")
                salary = st.number_input("Monthly salary", min_value=0.0, step=500.0)
            if st.form_submit_button("Add Teacher", use_container_width=True):
                if not name.strip():
                    st.error("Teacher name is required.")
                else:
                    conn.execute(
                        "INSERT INTO teachers (academy_id, name, phone, email, subject, monthly_salary) VALUES (?,?,?,?,?,?)",
                        (aid, name.strip(), phone, email, subject, salary),
                    )
                    conn.commit()
                    log_action(conn, aid, user["id"], "add_teacher", name)
                    st.success(f"Teacher '{name}' added.")

    with tabs[2]:
        teachers = conn.execute("SELECT id, name FROM teachers WHERE academy_id=? AND is_active=1", (aid,)).fetchall()
        if not teachers:
            empty_state("Add teachers first.")
        else:
            date_ = st.date_input("Date", value=dt.date.today(), key="teacher_att_date")
            with st.form("teacher_att_form"):
                statuses = {}
                for t in teachers:
                    existing = conn.execute("SELECT status FROM teacher_attendance WHERE teacher_id=? AND date=?", (t["id"], str(date_))).fetchone()
                    default = existing["status"] if existing else "present"
                    statuses[t["id"]] = st.selectbox(t["name"], ["present", "absent", "late"],
                                                       index=["present", "absent", "late"].index(default), key=f"tatt_{t['id']}")
                if st.form_submit_button("Save Attendance", use_container_width=True):
                    for tid, status in statuses.items():
                        conn.execute(
                            "INSERT INTO teacher_attendance (academy_id, teacher_id, date, status) VALUES (?,?,?,?) "
                            "ON CONFLICT(teacher_id, date) DO UPDATE SET status=excluded.status",
                            (aid, tid, str(date_), status),
                        )
                    conn.commit()
                    st.success("Teacher attendance saved.")

    with tabs[3]:
        teachers = conn.execute("SELECT id, name, monthly_salary FROM teachers WHERE academy_id=? AND is_active=1", (aid,)).fetchall()
        period = st.text_input("Salary period (YYYY-MM)", value=dt.date.today().strftime("%Y-%m"))
        if st.button("Generate salary records for this period"):
            created = 0
            for t in teachers:
                exists = conn.execute("SELECT 1 FROM salary_records WHERE teacher_id=? AND period=?", (t["id"], period)).fetchone()
                if not exists:
                    conn.execute(
                        "INSERT INTO salary_records (academy_id, teacher_id, period, amount, status) VALUES (?,?,?,?, 'unpaid')",
                        (aid, t["id"], period, t["monthly_salary"]),
                    )
                    created += 1
            conn.commit()
            st.success(f"Generated {created} new salary record(s) for {period}.")

        rows = conn.execute(
            """SELECT sr.id, t.name, sr.period, sr.amount, sr.status, sr.paid_at FROM salary_records sr
               JOIN teachers t ON sr.teacher_id=t.id WHERE sr.academy_id=? ORDER BY sr.period DESC""", (aid,)
        ).fetchall()
        if rows:
            df = pd.DataFrame([dict(r) for r in rows])
            st.dataframe(df, use_container_width=True, hide_index=True)
            unpaid_ids = df[df["status"] == "unpaid"]["id"].tolist()
            if unpaid_ids:
                pick = st.selectbox("Mark salary as paid", ["—"] + [f"#{i}" for i in unpaid_ids])
                if pick != "—" and st.button("Confirm Payment"):
                    rec_id = int(pick[1:])
                    conn.execute("UPDATE salary_records SET status='paid', paid_at=? WHERE id=?", (str(dt.date.today()), rec_id))
                    conn.execute(
                        "INSERT INTO expenses (academy_id, category, description, amount, expense_date) "
                        "SELECT academy_id, 'salary', 'Teacher salary payment #'||id, amount, ? FROM salary_records WHERE id=?",
                        (str(dt.date.today()), rec_id),
                    )
                    conn.commit()
                    st.success("Salary marked as paid and recorded as an expense.")
                    st.rerun()
        else:
            empty_state("No salary records yet.")
