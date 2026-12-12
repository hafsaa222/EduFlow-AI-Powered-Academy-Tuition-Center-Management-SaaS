import datetime as dt
import pandas as pd
import streamlit as st
from components.ui import empty_state, bar_chart
from database.connection import log_action


def render(conn, user):
    aid = user["academy_id"]
    st.title("🗓️ Attendance Management")

    tabs = st.tabs(["Mark Attendance", "Daily / Monthly View", "Reports & Alerts"])

    classes = conn.execute("SELECT id, name FROM classes WHERE academy_id=? AND is_active=1", (aid,)).fetchall()
    class_map = {c["name"]: c["id"] for c in classes}

    with tabs[0]:
        if not class_map:
            empty_state("Create a class first.")
        else:
            c1, c2 = st.columns(2)
            with c1:
                class_choice = st.selectbox("Class", list(class_map.keys()))
            with c2:
                date_ = st.date_input("Date", value=dt.date.today())
            class_id = class_map[class_choice]

            students = conn.execute(
                "SELECT id, name FROM students WHERE class_id=? AND academy_id=? AND status='active' ORDER BY name",
                (class_id, aid)
            ).fetchall()
            if not students:
                empty_state("No active students in this class.")
            else:
                with st.form("mark_attendance_form"):
                    bulk = st.radio("Bulk action", ["None", "Mark all present", "Mark all absent"], horizontal=True)
                    choices = {}
                    for s in students:
                        existing = conn.execute("SELECT status FROM attendance WHERE student_id=? AND date=?", (s["id"], str(date_))).fetchone()
                        default = existing["status"] if existing else ("absent" if bulk == "Mark all absent" else "present")
                        choices[s["id"]] = st.selectbox(s["name"], ["present", "absent", "late"],
                                                          index=["present", "absent", "late"].index(default), key=f"att_{s['id']}_{date_}")
                    if st.form_submit_button("💾 Save Attendance", use_container_width=True):
                        for sid, status in choices.items():
                            conn.execute(
                                "INSERT INTO attendance (academy_id, student_id, class_id, date, status) VALUES (?,?,?,?,?) "
                                "ON CONFLICT(student_id, date) DO UPDATE SET status=excluded.status, class_id=excluded.class_id",
                                (aid, sid, class_id, str(date_), status),
                            )
                        conn.commit()
                        log_action(conn, aid, user["id"], "mark_attendance", f"{class_choice} {date_}")
                        st.success(f"Attendance saved for {class_choice} on {date_}. Duplicate entries are prevented automatically.")

    with tabs[1]:
        c1, c2 = st.columns(2)
        with c1:
            view_class = st.selectbox("Class filter", ["All"] + list(class_map.keys()), key="view_class")
        with c2:
            view_date = st.date_input("Date", value=dt.date.today(), key="view_date")
        q = """SELECT s.name, a.status FROM attendance a JOIN students s ON s.id=a.student_id WHERE a.academy_id=? AND a.date=?"""
        params = [aid, str(view_date)]
        if view_class != "All":
            q += " AND a.class_id=?"
            params.append(class_map[view_class])
        rows = conn.execute(q, params).fetchall()
        if rows:
            st.dataframe(pd.DataFrame([dict(r) for r in rows]), use_container_width=True, hide_index=True)
        else:
            empty_state("No attendance recorded for this date yet.")

        st.markdown("##### Monthly Attendance % by Student")
        month = view_date.strftime("%Y-%m")
        rows = conn.execute(
            """SELECT s.name,
               SUM(CASE WHEN a.status IN ('present','late') THEN 1 ELSE 0 END) present_days,
               COUNT(a.id) total_days
               FROM students s LEFT JOIN attendance a ON a.student_id=s.id AND strftime('%Y-%m', a.date)=?
               WHERE s.academy_id=? AND s.status='active' GROUP BY s.id""",
            (month, aid)
        ).fetchall()
        if rows:
            dfm = pd.DataFrame([dict(r) for r in rows])
            dfm["attendance_pct"] = (dfm["present_days"] / dfm["total_days"].replace(0, pd.NA) * 100).round(1)
            st.dataframe(dfm[["name", "present_days", "total_days", "attendance_pct"]], use_container_width=True, hide_index=True)
        else:
            empty_state("No data for this month yet.")

    with tabs[2]:
        st.markdown("##### Students with Frequent Absences (last 30 days)")
        cutoff = str(dt.date.today() - dt.timedelta(days=30))
        rows = conn.execute(
            """SELECT s.name,
               SUM(CASE WHEN a.status='absent' THEN 1 ELSE 0 END) absences,
               COUNT(a.id) total
               FROM students s JOIN attendance a ON a.student_id=s.id
               WHERE s.academy_id=? AND a.date >= ? GROUP BY s.id HAVING absences >= 3 ORDER BY absences DESC""",
            (aid, cutoff)
        ).fetchall()
        if rows:
            df = pd.DataFrame([dict(r) for r in rows])
            st.warning(f"⚠️ {len(df)} student(s) have 3+ absences in the last 30 days — automatic alerts are generated for these.")
            bar_chart(df, "name", "absences", "Frequently Absent Students")
        else:
            empty_state("No students with repeated absences. 🎉")

        csv_rows = conn.execute(
            "SELECT s.name, a.date, a.status FROM attendance a JOIN students s ON s.id=a.student_id WHERE a.academy_id=? ORDER BY a.date DESC",
            (aid,)
        ).fetchall()
        if csv_rows:
            df_csv = pd.DataFrame([dict(r) for r in csv_rows])
            st.download_button("⬇️ Export full attendance history to CSV", df_csv.to_csv(index=False).encode(), "attendance_export.csv", "text/csv")
