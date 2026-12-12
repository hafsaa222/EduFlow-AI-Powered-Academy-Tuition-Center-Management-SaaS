import datetime as dt
import pandas as pd
import streamlit as st
from components.ui import metric_card, bar_chart, line_chart, donut_chart, empty_state, status_badge


def render(conn, user):
    aid = user["academy_id"]
    st.title("📊 Academy Dashboard")

    today = dt.date.today()
    this_period = today.strftime("%Y-%m")

    col_f1, col_f2 = st.columns([1, 3])
    with col_f1:
        class_filter = conn.execute("SELECT id, name FROM classes WHERE academy_id=?", (aid,)).fetchall()
        class_opts = {"All Classes": None}
        class_opts.update({c["name"]: c["id"] for c in class_filter})
        chosen_class = st.selectbox("Class filter", list(class_opts.keys()))
        class_id = class_opts[chosen_class]

    # --- KPIs ---
    total_students = conn.execute("SELECT COUNT(*) c FROM students WHERE academy_id=?", (aid,)).fetchone()["c"]
    active_students = conn.execute("SELECT COUNT(*) c FROM students WHERE academy_id=? AND status='active'", (aid,)).fetchone()["c"]
    total_teachers = conn.execute("SELECT COUNT(*) c FROM teachers WHERE academy_id=? AND is_active=1", (aid,)).fetchone()["c"]

    att_q = "SELECT status, COUNT(*) c FROM attendance WHERE academy_id=? AND date=?"
    params = [aid, str(today)]
    if class_id:
        att_q += " AND class_id=?"
        params.append(class_id)
    att_q += " GROUP BY status"
    att_today = {r["status"]: r["c"] for r in conn.execute(att_q, params).fetchall()}
    present_today = att_today.get("present", 0) + att_today.get("late", 0)
    total_marked_today = sum(att_today.values())
    att_pct = f"{(present_today/total_marked_today*100):.0f}%" if total_marked_today else "—"

    collected = conn.execute(
        """SELECT COALESCE(SUM(p.amount),0) s FROM payments p JOIN invoices i ON p.invoice_id=i.id
           WHERE p.academy_id=? AND i.period=?""", (aid, this_period)
    ).fetchone()["s"]
    expected = conn.execute(
        "SELECT COALESCE(SUM(amount_due - discount),0) s FROM invoices WHERE academy_id=? AND period=?", (aid, this_period)
    ).fetchone()["s"]
    pending_fees = max(expected - collected, 0)
    monthly_expenses = conn.execute(
        "SELECT COALESCE(SUM(amount),0) s FROM expenses WHERE academy_id=? AND strftime('%Y-%m', expense_date)=?",
        (aid, this_period)
    ).fetchone()["s"]
    net_income = collected - monthly_expenses

    r1 = st.columns(4)
    with r1[0]: metric_card("Total Students", f"{total_students:,}")
    with r1[1]: metric_card("Active Students", f"{active_students:,}")
    with r1[2]: metric_card("Total Teachers", f"{total_teachers:,}")
    with r1[3]: metric_card("Today's Attendance", att_pct)

    r2 = st.columns(4)
    with r2[0]: metric_card("Monthly Fee Collection", f"Rs {collected:,.0f}")
    with r2[1]: metric_card("Pending Fees", f"Rs {pending_fees:,.0f}")
    with r2[2]: metric_card("Monthly Expenses", f"Rs {monthly_expenses:,.0f}")
    with r2[3]: metric_card("Net Income", f"Rs {net_income:,.0f}", delta_positive=net_income >= 0)

    st.markdown("### Trends & Insights")
    c1, c2 = st.columns(2)

    with c1:
        rows = conn.execute(
            """SELECT i.period, COALESCE(SUM(p.amount),0) collected
               FROM invoices i LEFT JOIN payments p ON p.invoice_id = i.id
               WHERE i.academy_id=? GROUP BY i.period ORDER BY i.period""", (aid,)
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        bar_chart(df, "period", "collected", "Monthly Fee Collection")

    with c2:
        rows = conn.execute(
            """SELECT admission_date FROM students WHERE academy_id=? ORDER BY admission_date""", (aid,)
        ).fetchall()
        if rows:
            dfe = pd.DataFrame([dict(r) for r in rows])
            dfe["month"] = pd.to_datetime(dfe["admission_date"]).dt.strftime("%Y-%m")
            growth = dfe.groupby("month").size().cumsum().reset_index(name="students")
            line_chart(growth, "month", "students", "Student Enrollment Growth (Cumulative)")
        else:
            empty_state("No enrollment data yet.")

    c3, c4 = st.columns(2)
    with c3:
        rows = conn.execute(
            """SELECT date, status, COUNT(*) c FROM attendance WHERE academy_id=? GROUP BY date, status ORDER BY date DESC LIMIT 60""",
            (aid,)
        ).fetchall()
        if rows:
            dfa = pd.DataFrame([dict(r) for r in rows])
            pivot = dfa.pivot_table(index="date", columns="status", values="c", fill_value=0).reset_index()
            pivot["total"] = pivot.sum(axis=1, numeric_only=True)
            pivot["pct_present"] = ((pivot.get("present", 0) + pivot.get("late", 0)) / pivot["total"] * 100).round(1)
            pivot = pivot.sort_values("date").tail(14)
            line_chart(pivot, "date", "pct_present", "Attendance Trend (last 14 marked days, %)")
        else:
            empty_state("No attendance data yet.")

    with c4:
        rows = conn.execute(
            """SELECT i.period, COALESCE(SUM(p.amount),0) income FROM invoices i
               LEFT JOIN payments p ON p.invoice_id=i.id WHERE i.academy_id=? GROUP BY i.period""", (aid,)
        ).fetchall()
        income_df = pd.DataFrame([dict(r) for r in rows]).set_index("period") if rows else pd.DataFrame()
        exp_rows = conn.execute(
            """SELECT strftime('%Y-%m', expense_date) period, SUM(amount) expense FROM expenses
               WHERE academy_id=? GROUP BY period""", (aid,)
        ).fetchall()
        exp_df = pd.DataFrame([dict(r) for r in exp_rows]).set_index("period") if exp_rows else pd.DataFrame()
        combined = income_df.join(exp_df, how="outer").fillna(0).reset_index()
        if not combined.empty:
            import plotly.graph_objects as go
            fig = go.Figure()
            fig.add_trace(go.Bar(x=combined["period"], y=combined.get("income", 0), name="Income", marker_color="#2563EB"))
            fig.add_trace(go.Bar(x=combined["period"], y=combined.get("expense", 0), name="Expenses", marker_color="#D97706"))
            fig.update_layout(barmode="group", template="plotly_white", title="Income vs Expenses", height=320, margin=dict(t=40, b=10, l=10, r=10))
            st.plotly_chart(fig, use_container_width=True)
        else:
            empty_state("No financial data yet.")

    c5, c6 = st.columns(2)
    with c5:
        rows = conn.execute(
            """SELECT c.name, COUNT(s.id) cnt FROM classes c LEFT JOIN students s ON s.class_id=c.id AND s.status='active'
               WHERE c.academy_id=? GROUP BY c.id""", (aid,)
        ).fetchall()
        if rows:
            donut_chart([r["name"] for r in rows], [r["cnt"] for r in rows], "Class-wise Student Distribution")
        else:
            empty_state("No classes yet.")
    with c6:
        rows = conn.execute(
            "SELECT status, COUNT(*) c FROM invoices WHERE academy_id=? AND period=? GROUP BY status", (aid, this_period)
        ).fetchall()
        if rows:
            donut_chart([r["status"].title() for r in rows], [r["c"] for r in rows], "Fee Payment Status (This Month)")
        else:
            empty_state("No invoices generated yet.")

    st.markdown("### Activity")
    a1, a2 = st.columns(2)
    with a1:
        st.markdown("**Recent Admissions**")
        rows = conn.execute("SELECT name, admission_date, status FROM students WHERE academy_id=? ORDER BY created_at DESC LIMIT 5", (aid,)).fetchall()
        if rows:
            for r in rows:
                st.markdown(f"- {r['name']} — {r['admission_date']} {status_badge(r['status'])}", unsafe_allow_html=True)
        else:
            empty_state("No admissions yet.")

        st.markdown("**Today's Absent Students**")
        rows = conn.execute(
            """SELECT s.name FROM attendance a JOIN students s ON s.id=a.student_id
               WHERE a.academy_id=? AND a.date=? AND a.status='absent'""", (aid, str(today))
        ).fetchall()
        if rows:
            for r in rows:
                st.markdown(f"- 🔴 {r['name']}")
        else:
            empty_state("No absences recorded today.")

    with a2:
        st.markdown("**Recent Fee Payments**")
        rows = conn.execute(
            """SELECT s.name, p.amount, p.paid_at FROM payments p
               JOIN invoices i ON p.invoice_id=i.id JOIN students s ON s.id=i.student_id
               WHERE p.academy_id=? ORDER BY p.paid_at DESC LIMIT 5""", (aid,)
        ).fetchall()
        if rows:
            for r in rows:
                st.markdown(f"- {r['name']} paid Rs {r['amount']:,.0f} on {r['paid_at']}")
        else:
            empty_state("No payments recorded yet.")

        st.markdown("**Upcoming Exams**")
        rows = conn.execute(
            "SELECT name, exam_date FROM examinations WHERE academy_id=? AND exam_date >= ? ORDER BY exam_date LIMIT 5",
            (aid, str(today))
        ).fetchall()
        if rows:
            for r in rows:
                st.markdown(f"- 📝 {r['name']} — {r['exam_date']}")
        else:
            empty_state("No upcoming exams.")

    st.markdown("**Recent Notifications**")
    rows = conn.execute("SELECT title, body, created_at FROM notifications WHERE academy_id=? ORDER BY created_at DESC LIMIT 5", (aid,)).fetchall()
    if rows:
        for r in rows:
            st.info(f"**{r['title']}** — {r['body']}  \n_{r['created_at']}_")
    else:
        empty_state("No notifications yet.")
