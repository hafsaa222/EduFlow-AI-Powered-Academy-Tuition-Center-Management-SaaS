import pandas as pd
import streamlit as st
from components.ui import empty_state
from database.connection import log_action

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _times_overlap(s1, e1, s2, e2):
    return s1 < e2 and s2 < e1


def render(conn, user):
    aid = user["academy_id"]
    st.title("🏫 Classes & Courses")

    tabs = st.tabs(["Courses", "Classes & Batches", "Weekly Timetable"])

    with tabs[0]:
        rows = conn.execute("SELECT * FROM courses WHERE academy_id=?", (aid,)).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if df.empty:
            empty_state("No courses yet.")
        else:
            st.dataframe(df[["name", "duration", "fee"]], use_container_width=True, hide_index=True)

        with st.form("add_course_form", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            with c1: name = st.text_input("Course name *")
            with c2: duration = st.text_input("Duration (e.g. 6 months)")
            with c3: fee = st.number_input("Course fee", min_value=0.0, step=500.0)
            if st.form_submit_button("Add Course"):
                if not name.strip():
                    st.error("Course name is required.")
                else:
                    conn.execute("INSERT INTO courses (academy_id, name, duration, fee) VALUES (?,?,?,?)", (aid, name.strip(), duration, fee))
                    conn.commit()
                    st.success(f"Course '{name}' added.")
                    st.rerun()

    with tabs[1]:
        courses = conn.execute("SELECT id, name FROM courses WHERE academy_id=?", (aid,)).fetchall()
        teachers = conn.execute("SELECT id, name FROM teachers WHERE academy_id=? AND is_active=1", (aid,)).fetchall()
        course_map = {c["name"]: c["id"] for c in courses}
        teacher_map = {t["name"]: t["id"] for t in teachers}

        rows = conn.execute(
            """SELECT cl.*, c.name as course_name, t.name as teacher_name,
               (SELECT COUNT(*) FROM students s WHERE s.class_id=cl.id AND s.status='active') as enrolled
               FROM classes cl LEFT JOIN courses c ON cl.course_id=c.id LEFT JOIN teachers t ON cl.teacher_id=t.id
               WHERE cl.academy_id=?""", (aid,)
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if df.empty:
            empty_state("No classes yet.")
        else:
            show = df[["name", "course_name", "teacher_name", "days", "start_time", "end_time", "enrolled", "capacity", "monthly_fee"]].copy()
            show["availability"] = df["capacity"] - df["enrolled"]
            st.dataframe(show, use_container_width=True, hide_index=True)

        st.markdown("#### Create Class / Batch")
        if not courses or not teachers:
            st.info("Add at least one course and one teacher before creating a class.")
        else:
            with st.form("add_class_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                with c1:
                    name = st.text_input("Class / batch name *")
                    course_choice = st.selectbox("Course", list(course_map.keys()))
                    teacher_choice = st.selectbox("Teacher", list(teacher_map.keys()))
                    capacity = st.number_input("Max capacity", min_value=1, value=30)
                with c2:
                    days = st.multiselect("Days", DAYS, default=["Mon", "Wed", "Fri"])
                    start_time = st.time_input("Start time")
                    end_time = st.time_input("End time")
                    fee = st.number_input("Monthly fee", min_value=0.0, step=100.0)
                if st.form_submit_button("Create Class", use_container_width=True):
                    if not name.strip():
                        st.error("Class name is required.")
                    elif end_time <= start_time:
                        st.error("End time must be after start time.")
                    else:
                        teacher_id = teacher_map[teacher_choice]
                        conflict = _check_conflict(conn, aid, teacher_id, None, days, start_time, end_time)
                        if conflict:
                            st.error(f"Scheduling conflict: teacher is already assigned to '{conflict}' at an overlapping time.")
                        else:
                            conn.execute(
                                """INSERT INTO classes (academy_id, course_id, name, teacher_id, capacity, start_time, end_time, days, monthly_fee)
                                   VALUES (?,?,?,?,?,?,?,?,?)""",
                                (aid, course_map[course_choice], name.strip(), teacher_id, capacity,
                                 start_time.strftime("%H:%M"), end_time.strftime("%H:%M"), ",".join(days), fee),
                            )
                            conn.commit()
                            log_action(conn, aid, user["id"], "add_class", name)
                            st.success(f"Class '{name}' created.")
                            st.rerun()

    with tabs[2]:
        rows = conn.execute(
            "SELECT cl.name, cl.days, cl.start_time, cl.end_time, t.name as teacher_name FROM classes cl LEFT JOIN teachers t ON cl.teacher_id=t.id WHERE cl.academy_id=? AND cl.is_active=1",
            (aid,)
        ).fetchall()
        if not rows:
            empty_state("No scheduled classes yet.")
        else:
            grid = {d: [] for d in DAYS}
            for r in rows:
                for d in (r["days"] or "").split(","):
                    d = d.strip()
                    if d in grid:
                        grid[d].append(f"{r['start_time']}–{r['end_time']}: {r['name']} ({r['teacher_name']})")
            cols = st.columns(7)
            for i, d in enumerate(DAYS):
                with cols[i]:
                    st.markdown(f"**{d}**")
                    if grid[d]:
                        for item in sorted(grid[d]):
                            st.markdown(f"<div style='font-size:0.82rem;background:#EFF6FF;padding:6px 8px;border-radius:6px;margin-bottom:4px'>{item}</div>", unsafe_allow_html=True)
                    else:
                        st.caption("—")


def _check_conflict(conn, aid, teacher_id, exclude_class_id, days, start_time, end_time):
    """Returns the name of a conflicting class if the teacher has an overlapping session on a shared day."""
    rows = conn.execute(
        "SELECT id, name, days, start_time, end_time FROM classes WHERE academy_id=? AND teacher_id=? AND is_active=1",
        (aid, teacher_id)
    ).fetchall()
    new_days = set(days)
    for r in rows:
        if exclude_class_id and r["id"] == exclude_class_id:
            continue
        existing_days = set((r["days"] or "").split(","))
        if new_days & existing_days:
            if _times_overlap(start_time.strftime("%H:%M"), end_time.strftime("%H:%M"), r["start_time"], r["end_time"]):
                return r["name"]
    return None
