import datetime as dt
import pandas as pd
import streamlit as st
from components.ui import metric_card, searchable_table, status_badge, empty_state
from database.connection import log_action

PAYMENT_METHODS = ["cash", "bank_transfer", "online", "other"]


def _refresh_invoice_status(conn, invoice_id):
    inv = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
    if not inv:
        return
    paid = conn.execute("SELECT COALESCE(SUM(amount),0) s FROM payments WHERE invoice_id=?", (invoice_id,)).fetchone()["s"]
    due = inv["amount_due"] - inv["discount"]
    if paid <= 0:
        status = "overdue" if inv["due_date"] and inv["due_date"] < str(dt.date.today()) else "unpaid"
    elif paid < due:
        status = "partial"
    else:
        status = "paid"
    conn.execute("UPDATE invoices SET status=? WHERE id=?", (status, invoice_id))
    conn.commit()


def render(conn, user):
    aid = user["academy_id"]
    st.title("💳 Fee & Payment Management")

    today = dt.date.today()
    this_period = today.strftime("%Y-%m")

    tabs = st.tabs(["Fee Collection Dashboard", "Generate Invoices", "Record Payment", "All Invoices", "Export"])

    with tabs[0]:
        period = st.text_input("Period (YYYY-MM)", value=this_period, key="fee_dash_period")
        expected = conn.execute("SELECT COALESCE(SUM(amount_due-discount),0) s FROM invoices WHERE academy_id=? AND period=?", (aid, period)).fetchone()["s"]
        collected = conn.execute(
            "SELECT COALESCE(SUM(p.amount),0) s FROM payments p JOIN invoices i ON p.invoice_id=i.id WHERE p.academy_id=? AND i.period=?",
            (aid, period)
        ).fetchone()["s"]
        overdue_amt = conn.execute(
            "SELECT COALESCE(SUM(amount_due-discount),0) s FROM invoices WHERE academy_id=? AND period=? AND status='overdue'",
            (aid, period)
        ).fetchone()["s"]
        remaining = max(expected - collected, 0)
        pct = (collected / expected * 100) if expected else 0

        r1 = st.columns(5)
        with r1[0]: metric_card("Total Expected", f"Rs {expected:,.0f}")
        with r1[1]: metric_card("Total Collected", f"Rs {collected:,.0f}")
        with r1[2]: metric_card("Remaining", f"Rs {remaining:,.0f}")
        with r1[3]: metric_card("Overdue Amount", f"Rs {overdue_amt:,.0f}")
        with r1[4]: metric_card("Collection %", f"{pct:.0f}%")

        rows = conn.execute("SELECT status, COUNT(*) c, SUM(amount_due-discount) a FROM invoices WHERE academy_id=? AND period=? GROUP BY status", (aid, period)).fetchall()
        if rows:
            st.dataframe(pd.DataFrame([dict(r) for r in rows]), use_container_width=True, hide_index=True)
        else:
            empty_state("No invoices generated for this period yet.")

    with tabs[1]:
        st.markdown("Generate monthly invoices for all active students, using each student's class fee.")
        gen_period = st.text_input("Period to generate (YYYY-MM)", value=this_period, key="gen_period")
        due_date = st.date_input("Due date", value=today.replace(day=1) + dt.timedelta(days=10))
        if st.button("⚙️ Generate Monthly Invoices", use_container_width=True):
            students = conn.execute(
                """SELECT s.id, c.monthly_fee FROM students s LEFT JOIN classes c ON s.class_id=c.id
                   WHERE s.academy_id=? AND s.status='active'""", (aid,)
            ).fetchall()
            created, skipped = 0, 0
            for s in students:
                fee = s["monthly_fee"] or 0
                try:
                    conn.execute(
                        "INSERT INTO invoices (academy_id, student_id, period, amount_due, due_date) VALUES (?,?,?,?,?)",
                        (aid, s["id"], gen_period, fee, str(due_date)),
                    )
                    created += 1
                except Exception:
                    skipped += 1
            conn.commit()
            log_action(conn, aid, user["id"], "generate_invoices", gen_period)
            st.success(f"Generated {created} invoice(s) for {gen_period}. {skipped} already existed and were skipped.")

        st.markdown("##### Mark Overdue")
        if st.button("🔎 Detect & flag overdue invoices"):
            conn.execute(
                "UPDATE invoices SET status='overdue' WHERE academy_id=? AND status='unpaid' AND due_date < ?",
                (aid, str(today)),
            )
            conn.commit()
            st.success("Overdue invoices flagged.")

    with tabs[2]:
        rows = conn.execute(
            """SELECT i.id, s.name, i.period, (i.amount_due - i.discount) due, COALESCE(SUM(p.amount),0) paid, i.status
               FROM invoices i JOIN students s ON s.id=i.student_id LEFT JOIN payments p ON p.invoice_id=i.id
               WHERE i.academy_id=? AND i.status != 'paid' GROUP BY i.id ORDER BY i.period DESC""", (aid,)
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if df.empty:
            empty_state("No outstanding invoices. Everything is paid up! 🎉")
        else:
            df["balance"] = df["due"] - df["paid"]
            label_map = {f"#{r.id} — {r['name']} ({r['period']}) — balance Rs {r['balance']:,.0f}": r.id for _, r in df.iterrows()}
            st.dataframe(df[["id", "name", "period", "due", "paid", "balance", "status"]], use_container_width=True, hide_index=True)
            pick = st.selectbox("Select invoice to pay", ["—"] + list(label_map.keys()))
            if pick != "—":
                inv_id = label_map[pick]
                inv_row = df[df["id"] == inv_id].iloc[0]
                with st.form(f"pay_form_{inv_id}"):
                    amount = st.number_input("Amount received", min_value=0.0, max_value=float(inv_row["balance"]) if inv_row["balance"] > 0 else None,
                                              value=float(inv_row["balance"]), step=100.0)
                    method = st.selectbox("Payment method", PAYMENT_METHODS)
                    discount = st.number_input("Apply additional discount (requires authorization)", min_value=0.0, value=0.0, step=50.0)
                    paid_date = st.date_input("Payment date", value=today)
                    if st.form_submit_button("💾 Record Payment"):
                        if user["role"] not in ("academy_owner", "administrator", "accountant"):
                            st.error("You are not authorized to apply discounts or record payments.")
                        else:
                            if discount > 0:
                                conn.execute("UPDATE invoices SET discount = discount + ? WHERE id=?", (discount, inv_id))
                            if amount > 0:
                                receipt_no = f"RCPT-{inv_id:05d}-{int(dt.datetime.now().timestamp())}"
                                conn.execute(
                                    "INSERT INTO payments (academy_id, invoice_id, amount, method, paid_at, recorded_by, receipt_no) VALUES (?,?,?,?,?,?,?)",
                                    (aid, inv_id, amount, method, str(paid_date), user["id"], receipt_no),
                                )
                            conn.commit()
                            _refresh_invoice_status(conn, inv_id)
                            log_action(conn, aid, user["id"], "record_payment", f"invoice {inv_id} amount {amount}")
                            st.success(f"Payment of Rs {amount:,.0f} recorded. Receipt: {receipt_no if amount > 0 else 'N/A (discount only)'}")
                            st.rerun()

    with tabs[3]:
        rows = conn.execute(
            """SELECT i.id, s.name, i.period, (i.amount_due - i.discount) due,
               COALESCE((SELECT SUM(amount) FROM payments WHERE invoice_id=i.id),0) paid, i.status
               FROM invoices i JOIN students s ON s.id=i.student_id WHERE i.academy_id=? ORDER BY i.period DESC""", (aid,)
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if df.empty:
            empty_state("No invoices yet.")
        else:
            searchable_table(df[["id", "name", "period", "due", "paid", "status"]], search_cols=["name"], key="all_invoices")

    with tabs[4]:
        rows = conn.execute(
            """SELECT s.name, i.period, i.amount_due, i.discount, i.status,
               COALESCE((SELECT SUM(amount) FROM payments WHERE invoice_id=i.id),0) paid
               FROM invoices i JOIN students s ON s.id=i.student_id WHERE i.academy_id=?""", (aid,)
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if df.empty:
            empty_state("Nothing to export yet.")
        else:
            st.download_button("⬇️ Export fee report to CSV", df.to_csv(index=False).encode(), "fee_report.csv", "text/csv")
