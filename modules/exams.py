import datetime as dt
import pandas as pd
import streamlit as st
from components.ui import empty_state
from database.connection import log_action


def _grade(pct):
    if pct >= 90: return "A+"
    if pct >= 80: return "A"
    if pct >= 70: return "B"
    if pct >= 60: return "C"
    if pct >= 50: return "D"
    return "F"


def render(conn, user):
    aid = user["academy_id"]
    st.title("📝 Examination & Results Management")

    tabs = st.tabs(["Create Exam", "Enter Marks", "Report Cards", "Class Performance", "Export"])
    classes = conn.execute("SELECT id, name FROM classes WHERE academy_id=?", (aid,)).fetchall()
    class_map = {c["name"]: c["id"] for c in classes}

    with tabs[0]:
        if not class_map:
            empty_state("Create a class first.")
        else:
            with st.form("create_exam_form", clear_on_submit=True):
                name = st.text_input("Exam name *", placeholder="e.g. Final Term Exam")
                class_choice = st.selectbox("Class", list(class_map.keys()))
                exam_date = st.date_input("Exam date", value=dt.date.today())
                subjects_raw = st.text_area("Subjects (one per line, format: Name,MaxMarks)", value="Mathematics,100\nEnglish,100")
                if st.form_submit_button("Create Exam", use_container_width=True):
                    if not name.strip():
                        st.error("Exam name is required.")
                    else:
                        conn.execute("INSERT INTO examinations (academy_id, name, class_id, exam_date) VALUES (?,?,?,?)",
                                     (aid, name.strip(), class_map[class_choice], str(exam_date)))
                        exam_id = conn.execute("SELECT last_insert_rowid() id").fetchone()["id"]
                        for line in subjects_raw.splitlines():
                            if not line.strip():
                                continue
                            parts = line.split(",")
                            subj_name = parts[0].strip()
                            try:
                                max_marks = float(parts[1].strip()) if len(parts) > 1 else 100
                            except ValueError:
                                max_marks = 100
                            conn.execute("INSERT INTO subjects (academy_id, exam_id, name, max_marks) VALUES (?,?,?,?)",
                                         (aid, exam_id, subj_name, max_marks))
                        conn.commit()
                        log_action(conn, aid, user["id"], "create_exam", name)
                        st.success(f"Exam '{name}' created with {len(subjects_raw.splitlines())} subject(s).")

        rows = conn.execute(
            "SELECT e.name, c.name as class_name, e.exam_date FROM examinations e LEFT JOIN classes c ON e.class_id=c.id WHERE e.academy_id=? ORDER BY e.exam_date DESC",
            (aid,)
        ).fetchall()
        if rows:
            st.dataframe(pd.DataFrame([dict(r) for r in rows]), use_container_width=True, hide_index=True)

    with tabs[1]:
        exams = conn.execute("SELECT id, name FROM examinations WHERE academy_id=?", (aid,)).fetchall()
        exam_map = {e["name"]: e["id"] for e in exams}
        if not exam_map:
            empty_state("Create an exam first.")
        else:
            exam_choice = st.selectbox("Exam", list(exam_map.keys()))
            exam_id = exam_map[exam_choice]
            exam_row = conn.execute("SELECT class_id FROM examinations WHERE id=?", (exam_id,)).fetchone()
            subjects = conn.execute("SELECT id, name, max_marks FROM subjects WHERE exam_id=?", (exam_id,)).fetchall()
            students = conn.execute("SELECT id, name FROM students WHERE class_id=? AND status='active'", (exam_row["class_id"],)).fetchall()
            if not subjects or not students:
                empty_state("No subjects or students found for this exam's class.")
            else:
                subj_choice = st.selectbox("Subject", [s["name"] for s in subjects])
                subj_row = next(s for s in subjects if s["name"] == subj_choice)
                with st.form(f"marks_form_{subj_row['id']}"):
                    st.caption(f"Max marks: {subj_row['max_marks']}")
                    entries = {}
                    for s in students:
                        existing = conn.execute("SELECT marks_obtained FROM marks WHERE subject_id=? AND student_id=?", (subj_row["id"], s["id"])).fetchone()
                        default = float(existing["marks_obtained"]) if existing else 0.0
                        entries[s["id"]] = st.number_input(s["name"], min_value=0.0, max_value=float(subj_row["max_marks"]), value=default, key=f"mark_{subj_row['id']}_{s['id']}")
                    if st.form_submit_button("💾 Save Marks", use_container_width=True):
                        for sid, marks in entries.items():
                            conn.execute(
                                "INSERT INTO marks (academy_id, subject_id, student_id, marks_obtained) VALUES (?,?,?,?) "
                                "ON CONFLICT(subject_id, student_id) DO UPDATE SET marks_obtained=excluded.marks_obtained",
                                (aid, subj_row["id"], sid, marks),
                            )
                        conn.commit()
                        st.success("Marks saved. Values cannot exceed the subject's maximum marks.")

    with tabs[2]:
        students = conn.execute("SELECT id, name FROM students WHERE academy_id=?", (aid,)).fetchall()
        student_map = {s["name"]: s["id"] for s in students}
        if not student_map:
            empty_state("No students yet.")
        else:
            pick = st.selectbox("Select student", list(student_map.keys()))
            sid = student_map[pick]
            rows = conn.execute(
                """SELECT e.name as exam, sub.name as subject, m.marks_obtained, sub.max_marks
                   FROM marks m JOIN subjects sub ON m.subject_id=sub.id JOIN examinations e ON sub.exam_id=e.id
                   WHERE m.student_id=? ORDER BY e.exam_date DESC""", (sid,)
            ).fetchall()
            if not rows:
                empty_state("No results recorded for this student yet.")
            else:
                df = pd.DataFrame([dict(r) for r in rows])
                df["percentage"] = (df["marks_obtained"] / df["max_marks"] * 100).round(1)
                df["grade"] = df["percentage"].apply(_grade)
                st.dataframe(df, use_container_width=True, hide_index=True)
                overall = df["percentage"].mean()
                st.metric("Overall Average", f"{overall:.1f}%", _grade(overall))

    with tabs[3]:
        exams = conn.execute("SELECT id, name FROM examinations WHERE academy_id=?", (aid,)).fetchall()
        exam_map = {e["name"]: e["id"] for e in exams}
        if not exam_map:
            empty_state("No exams yet.")
        else:
            exam_choice = st.selectbox("Exam", list(exam_map.keys()), key="perf_exam")
            exam_id = exam_map[exam_choice]
            rows = conn.execute(
                """SELECT s.name, AVG(m.marks_obtained/sub.max_marks*100) pct
                   FROM marks m JOIN subjects sub ON m.subject_id=sub.id JOIN students s ON m.student_id=s.id
                   WHERE sub.exam_id=? GROUP BY s.id ORDER BY pct DESC""", (exam_id,)
            ).fetchall()
            if not rows:
                empty_state("No marks entered for this exam yet.")
            else:
                df = pd.DataFrame([dict(r) for r in rows])
                df["pct"] = df["pct"].round(1)
                st.dataframe(df.rename(columns={"pct": "average_%"}), use_container_width=True, hide_index=True)
                needs_support = df[df["pct"] < 50]
                if not needs_support.empty:
                    st.warning("⚠️ Students who may need academic support: " + ", ".join(needs_support["name"]))

    with tabs[4]:
        rows = conn.execute(
            """SELECT s.name student, e.name exam, sub.name subject, m.marks_obtained, sub.max_marks
               FROM marks m JOIN subjects sub ON m.subject_id=sub.id JOIN examinations e ON sub.exam_id=e.id
               JOIN students s ON m.student_id=s.id WHERE m.academy_id=?""", (aid,)
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if df.empty:
            empty_state("Nothing to export yet.")
        else:
            st.download_button("⬇️ Export exam results to CSV", df.to_csv(index=False).encode(), "exam_results.csv", "text/csv")
