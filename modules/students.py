import datetime as dt
import pandas as pd
import streamlit as st
from components.ui import searchable_table, status_badge, empty_state
from database.connection import log_action

ALLOWED_DOC_TYPES = ["pdf", "jpg", "jpeg", "png"]
MAX_DOC_MB = 5


def _next_student_code(conn, aid):
    row = conn.execute("SELECT COUNT(*) c FROM students WHERE academy_id=?", (aid,)).fetchone()
    return f"STU-{row['c'] + 1001}"


def render(conn, user):
    aid = user["academy_id"]
    st.title("🎓 Student Management")

    tabs = st.tabs(["All Students", "Add Student", "Online Admissions", "Export"])

    # --- Tab 1: list / filter / view ---
    with tabs[0]:
        classes = conn.execute("SELECT id, name FROM classes WHERE academy_id=?", (aid,)).fetchall()
        class_map = {c["name"]: c["id"] for c in classes}
        f1, f2, f3 = st.columns(3)
        with f1:
            class_choice = st.selectbox("Filter by class", ["All"] + list(class_map.keys()))
        with f2:
            status_choice = st.selectbox("Filter by status", ["All", "active", "inactive", "graduated"])
        with f3:
            st.write("")

        q = "SELECT s.id, s.student_code, s.name, s.phone, s.guardian_name, s.guardian_phone, c.name as class_name, s.admission_date, s.status FROM students s LEFT JOIN classes c ON s.class_id=c.id WHERE s.academy_id=?"
        params = [aid]
        if class_choice != "All":
            q += " AND s.class_id=?"
            params.append(class_map[class_choice])
        if status_choice != "All":
            q += " AND s.status=?"
            params.append(status_choice)
        q += " ORDER BY s.created_at DESC"
        rows = conn.execute(q, params).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])

        if df.empty:
            empty_state("No students match these filters yet.")
        else:
            df_display = df.copy()
            df_display["status"] = df_display["status"].apply(lambda s: status_badge(s))
            st.markdown(f"**{len(df)} student(s) found**")
            searchable_table(df[["student_code", "name", "phone", "class_name", "status", "admission_date"]],
                              search_cols=["student_code", "name", "phone"], key="students")

            st.markdown("#### View / Edit Student")
            pick = st.selectbox("Select a student", ["—"] + df["name"].tolist() + [], key="pick_student")
            if pick != "—":
                srow = df[df["name"] == pick].iloc[0]
                sid = int(srow["id"])
                _render_detail(conn, aid, sid, class_map)

    # --- Tab 2: Add student ---
    with tabs[1]:
        st.markdown("#### Add New Student")
        classes = conn.execute("SELECT id, name FROM classes WHERE academy_id=?", (aid,)).fetchall()
        class_map = {c["name"]: c["id"] for c in classes}
        with st.form("add_student_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                name = st.text_input("Student name *")
                phone = st.text_input("Student phone")
                guardian_name = st.text_input("Guardian / parent name")
                guardian_phone = st.text_input("Guardian phone")
            with c2:
                class_choice = st.selectbox("Assign class", ["— Unassigned —"] + list(class_map.keys()))
                admission_date = st.date_input("Admission date", value=dt.date.today())
                photo = st.file_uploader("Profile picture (optional)", type=["jpg", "jpeg", "png"])
            submitted = st.form_submit_button("Add Student", use_container_width=True)
            if submitted:
                if not name.strip():
                    st.error("Student name is required.")
                else:
                    code = _next_student_code(conn, aid)
                    class_id = class_map.get(class_choice)
                    try:
                        conn.execute(
                            """INSERT INTO students (academy_id, student_code, name, phone, guardian_name,
                               guardian_phone, class_id, admission_date, status) VALUES (?,?,?,?,?,?,?,?, 'active')""",
                            (aid, code, name.strip(), phone, guardian_name, guardian_phone, class_id, str(admission_date)),
                        )
                        conn.commit()
                        log_action(conn, aid, user["id"], "add_student", name)
                        st.success(f"Student '{name}' added with code {code}.")
                    except Exception as e:
                        st.error(f"Could not add student: {e}")

    # --- Tab 3: Online admissions ---
    with tabs[2]:
        st.markdown("#### New Application")
        courses = conn.execute("SELECT id, name FROM courses WHERE academy_id=?", (aid,)).fetchall()
        course_map = {c["name"]: c["id"] for c in courses}
        with st.form("admission_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                app_name = st.text_input("Applicant name *")
                g_name = st.text_input("Parent/guardian name")
            with c2:
                g_phone = st.text_input("Parent/guardian phone")
                course_choice = st.selectbox("Course applying for", list(course_map.keys()) if course_map else ["No courses yet"])
            doc = st.file_uploader(f"Upload document (optional, {', '.join(ALLOWED_DOC_TYPES)} — max {MAX_DOC_MB}MB)",
                                    type=ALLOWED_DOC_TYPES)
            submitted = st.form_submit_button("Submit Application", use_container_width=True)
            if submitted:
                if not app_name.strip():
                    st.error("Applicant name is required.")
                elif doc and doc.size > MAX_DOC_MB * 1024 * 1024:
                    st.error(f"File too large. Max {MAX_DOC_MB}MB allowed.")
                else:
                    conn.execute(
                        """INSERT INTO admissions (academy_id, student_name, guardian_name, guardian_phone, course_id, document_name, status)
                           VALUES (?,?,?,?,?,?, 'pending')""",
                        (aid, app_name.strip(), g_name, g_phone, course_map.get(course_choice), doc.name if doc else None),
                    )
                    conn.commit()
                    st.success("Application submitted and pending review.")

        st.markdown("#### Pending Applications")
        apps = conn.execute(
            "SELECT a.*, c.name as course_name FROM admissions a LEFT JOIN courses c ON a.course_id=c.id WHERE a.academy_id=? AND a.status='pending'",
            (aid,)
        ).fetchall()
        if not apps:
            empty_state("No pending applications.")
        for app in apps:
            with st.container(border=True):
                st.markdown(f"**{app['student_name']}** — applying for *{app['course_name'] or 'N/A'}*")
                st.caption(f"Guardian: {app['guardian_name'] or '—'} | {app['guardian_phone'] or '—'} | Submitted {app['submitted_at']}")
                if app["document_name"]:
                    st.caption(f"📎 Document on file: {app['document_name']}")
                ac1, ac2 = st.columns(2)
                with ac1:
                    if st.button("✅ Approve & Convert to Student", key=f"approve_{app['id']}"):
                        code = _next_student_code(conn, aid)
                        conn.execute(
                            """INSERT INTO students (academy_id, student_code, name, guardian_name, guardian_phone,
                               admission_date, status) VALUES (?,?,?,?,?,?, 'active')""",
                            (aid, code, app["student_name"], app["guardian_name"], app["guardian_phone"], str(dt.date.today())),
                        )
                        conn.execute("UPDATE admissions SET status='approved' WHERE id=?", (app["id"],))
                        conn.commit()
                        log_action(conn, aid, user["id"], "approve_admission", app["student_name"])
                        st.success(f"Approved. Student created with code {code}.")
                        st.rerun()
                with ac2:
                    if st.button("❌ Reject", key=f"reject_{app['id']}"):
                        conn.execute("UPDATE admissions SET status='rejected' WHERE id=?", (app["id"],))
                        conn.commit()
                        st.warning("Application rejected.")
                        st.rerun()

    # --- Tab 4: export ---
    with tabs[3]:
        rows = conn.execute(
            "SELECT student_code, name, phone, guardian_name, guardian_phone, admission_date, status FROM students WHERE academy_id=?",
            (aid,)
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if df.empty:
            empty_state("No students to export yet.")
        else:
            st.dataframe(df, use_container_width=True, hide_index=True)
            st.download_button("⬇️ Export all students to CSV", df.to_csv(index=False).encode(), "students_export.csv", "text/csv")


def _render_detail(conn, aid, sid, class_map):
    srow = conn.execute("SELECT * FROM students WHERE id=? AND academy_id=?", (sid, aid)).fetchone()
    if not srow:
        return
    with st.form(f"edit_student_{sid}"):
        c1, c2 = st.columns(2)
        with c1:
            name = st.text_input("Name", value=srow["name"])
            phone = st.text_input("Phone", value=srow["phone"] or "")
            guardian_name = st.text_input("Guardian", value=srow["guardian_name"] or "")
            guardian_phone = st.text_input("Guardian phone", value=srow["guardian_phone"] or "")
        with c2:
            current_class = conn.execute("SELECT name FROM classes WHERE id=?", (srow["class_id"],)).fetchone()
            class_names = ["— Unassigned —"] + list(class_map.keys())
            default_idx = class_names.index(current_class["name"]) if current_class and current_class["name"] in class_names else 0
            class_choice = st.selectbox("Class", class_names, index=default_idx)
            status = st.selectbox("Status", ["active", "inactive", "graduated"],
                                   index=["active", "inactive", "graduated"].index(srow["status"]))
        if st.form_submit_button("💾 Save Changes"):
            conn.execute(
                "UPDATE students SET name=?, phone=?, guardian_name=?, guardian_phone=?, class_id=?, status=? WHERE id=? AND academy_id=?",
                (name, phone, guardian_name, guardian_phone, class_map.get(class_choice), status, sid, aid),
            )
            conn.commit()
            st.success("Student updated.")
            st.rerun()

    st.markdown("##### Attendance History")
    att = conn.execute("SELECT date, status FROM attendance WHERE student_id=? ORDER BY date DESC LIMIT 10", (sid,)).fetchall()
    if att:
        st.dataframe(pd.DataFrame([dict(r) for r in att]), use_container_width=True, hide_index=True)
    else:
        empty_state("No attendance records yet.")

    st.markdown("##### Fee History")
    fees = conn.execute(
        """SELECT i.period, i.amount_due, i.status, COALESCE(SUM(p.amount),0) paid
           FROM invoices i LEFT JOIN payments p ON p.invoice_id=i.id WHERE i.student_id=? GROUP BY i.id ORDER BY i.period DESC""",
        (sid,)
    ).fetchall()
    if fees:
        st.dataframe(pd.DataFrame([dict(r) for r in fees]), use_container_width=True, hide_index=True)
    else:
        empty_state("No fee records yet.")

    st.markdown("##### Exam Results")
    marks = conn.execute(
        """SELECT e.name exam, sub.name subject, m.marks_obtained, sub.max_marks
           FROM marks m JOIN subjects sub ON m.subject_id=sub.id JOIN examinations e ON sub.exam_id=e.id
           WHERE m.student_id=?""", (sid,)
    ).fetchall()
    if marks:
        st.dataframe(pd.DataFrame([dict(r) for r in marks]), use_container_width=True, hide_index=True)
    else:
        empty_state("No exam results yet.")
