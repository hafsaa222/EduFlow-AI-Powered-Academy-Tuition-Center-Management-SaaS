import datetime as dt
import pandas as pd
import streamlit as st
from components.ui import metric_card, bar_chart, empty_state
from database.connection import log_action

CATEGORIES = ["salary", "rent", "utilities", "maintenance", "other"]


def render(conn, user):
    aid = user["academy_id"]
    st.title("💰 Expense & Financial Management")

    if user["role"] not in ("academy_owner", "administrator", "accountant"):
        st.error("You don't have permission to view financial records.")
        st.stop()

    tabs = st.tabs(["Financial Dashboard", "Add Expense", "All Expenses", "Export"])
    today = dt.date.today()
    period = today.strftime("%Y-%m")

    with tabs[0]:
        income = conn.execute(
            "SELECT COALESCE(SUM(p.amount),0) s FROM payments p JOIN invoices i ON p.invoice_id=i.id WHERE p.academy_id=? AND i.period=?",
            (aid, period)
        ).fetchone()["s"]
        expense = conn.execute(
            "SELECT COALESCE(SUM(amount),0) s FROM expenses WHERE academy_id=? AND strftime('%Y-%m', expense_date)=?", (aid, period)
        ).fetchone()["s"]
        net = income - expense

        r1 = st.columns(3)
        with r1[0]: metric_card("Monthly Income", f"Rs {income:,.0f}")
        with r1[1]: metric_card("Monthly Expenses", f"Rs {expense:,.0f}")
        with r1[2]: metric_card("Net Operating Income", f"Rs {net:,.0f}", delta_positive=net >= 0)

        rows = conn.execute(
            "SELECT category, SUM(amount) amount FROM expenses WHERE academy_id=? AND strftime('%Y-%m', expense_date)=? GROUP BY category",
            (aid, period)
        ).fetchall()
        if rows:
            bar_chart(pd.DataFrame([dict(r) for r in rows]), "category", "amount", "Expenses by Category (this month)")
        else:
            empty_state("No expenses recorded this month yet.")

    with tabs[1]:
        with st.form("add_expense_form", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            with c1: category = st.selectbox("Category", CATEGORIES)
            with c2: amount = st.number_input("Amount", min_value=0.0, step=100.0)
            with c3: expense_date = st.date_input("Date", value=today)
            description = st.text_input("Description")
            if st.form_submit_button("Save Expense", use_container_width=True):
                if amount <= 0:
                    st.error("Amount must be greater than zero.")
                else:
                    conn.execute(
                        "INSERT INTO expenses (academy_id, category, description, amount, expense_date) VALUES (?,?,?,?,?)",
                        (aid, category, description, amount, str(expense_date)),
                    )
                    conn.commit()
                    log_action(conn, aid, user["id"], "add_expense", f"{category} {amount}")
                    st.success("Expense recorded.")

    with tabs[2]:
        rows = conn.execute("SELECT category, description, amount, expense_date FROM expenses WHERE academy_id=? ORDER BY expense_date DESC", (aid,)).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if df.empty:
            empty_state("No expenses recorded yet.")
        else:
            st.dataframe(df, use_container_width=True, hide_index=True)

    with tabs[3]:
        rows = conn.execute("SELECT category, description, amount, expense_date FROM expenses WHERE academy_id=?", (aid,)).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if df.empty:
            empty_state("Nothing to export yet.")
        else:
            st.download_button("⬇️ Export expense report to CSV", df.to_csv(index=False).encode(), "expense_report.csv", "text/csv")
