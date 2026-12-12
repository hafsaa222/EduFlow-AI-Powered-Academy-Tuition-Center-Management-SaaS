"""
Groq AI Assistant.

Design rule: the model NEVER invents numbers. For every question that
needs a figure, we compute it ourselves from the database first, then hand
Groq only the verified numbers to explain/summarize/phrase. If Groq is
unavailable (no key, package missing, rate-limited, network error) we
fall back to a plain templated answer built from the same verified data,
so the assistant is still useful offline.
"""
import datetime as dt
import pandas as pd
import streamlit as st
import config
from components.ui import empty_state

try:
    from groq import Groq
    _GROQ_IMPORT_OK = True
except Exception:
    _GROQ_IMPORT_OK = False


def _get_client():
    if not _GROQ_IMPORT_OK or not config.GROQ_API_KEY:
        return None
    try:
        return Groq(api_key=config.GROQ_API_KEY)
    except Exception:
        return None


def _gather_academy_snapshot(conn, aid):
    today = dt.date.today()
    period = today.strftime("%Y-%m")

    total_students = conn.execute("SELECT COUNT(*) c FROM students WHERE academy_id=?", (aid,)).fetchone()["c"]
    active_students = conn.execute("SELECT COUNT(*) c FROM students WHERE academy_id=? AND status='active'", (aid,)).fetchone()["c"]
    unpaid_students = conn.execute(
        "SELECT COUNT(DISTINCT student_id) c FROM invoices WHERE academy_id=? AND status IN ('unpaid','overdue','partial')", (aid,)
    ).fetchone()["c"]
    collected = conn.execute(
        "SELECT COALESCE(SUM(p.amount),0) s FROM payments p JOIN invoices i ON p.invoice_id=i.id WHERE p.academy_id=? AND i.period=?",
        (aid, period)
    ).fetchone()["s"]
    expenses = conn.execute(
        "SELECT COALESCE(SUM(amount),0) s FROM expenses WHERE academy_id=? AND strftime('%Y-%m', expense_date)=?", (aid, period)
    ).fetchone()["s"]
    top_class = conn.execute(
        """SELECT c.name, COUNT(s.id) cnt FROM classes c LEFT JOIN students s ON s.class_id=c.id AND s.status='active'
           WHERE c.academy_id=? GROUP BY c.id ORDER BY cnt DESC LIMIT 1""", (aid,)
    ).fetchone()

    low_attendance = conn.execute(
        """SELECT s.name, SUM(CASE WHEN a.status IN ('present','late') THEN 1 ELSE 0 END)*1.0/COUNT(a.id) pct
           FROM students s JOIN attendance a ON a.student_id=s.id WHERE s.academy_id=? GROUP BY s.id
           HAVING pct < 0.75 ORDER BY pct ASC LIMIT 10""", (aid,)
    ).fetchall()

    return {
        "period": period,
        "total_students": total_students,
        "active_students": active_students,
        "students_with_unpaid_fees": unpaid_students,
        "monthly_fee_collected": collected,
        "monthly_expenses": expenses,
        "net_income": collected - expenses,
        "top_class": dict(top_class) if top_class else None,
        "low_attendance_students": [dict(r) for r in low_attendance],
    }


SYSTEM_PROMPT = """You are the EduFlow AI Assistant, embedded in a school/academy management SaaS product.
You help academy owners understand their OWN academy's data. You are given a JSON snapshot of verified,
already-computed figures for this academy - never invent, estimate, or guess any number that isn't in that
snapshot. If something isn't in the snapshot, say you don't have that data rather than making it up.
You may: explain figures in plain language, write polite fee reminder messages for parents, summarize
attendance/performance, and suggest practical, non-financial management actions. You must NOT execute any
financial transaction, payment, or database change yourself - you only explain and draft text; a human must
confirm any action inside the app. Keep answers concise and practical."""


def _fallback_answer(snapshot):
    lines = [
        f"Here's a snapshot of your academy for {snapshot['period']} (Groq AI is currently unavailable, so this is a direct data summary):",
        f"- Total students: {snapshot['total_students']} ({snapshot['active_students']} active)",
        f"- Students with unpaid/overdue fees: {snapshot['students_with_unpaid_fees']}",
        f"- Fee collected this month: Rs {snapshot['monthly_fee_collected']:,.0f}",
        f"- Expenses this month: Rs {snapshot['monthly_expenses']:,.0f}",
        f"- Net income this month: Rs {snapshot['net_income']:,.0f}",
    ]
    if snapshot["top_class"]:
        lines.append(f"- Largest class: {snapshot['top_class']['name']} ({snapshot['top_class']['cnt']} students)")
    if snapshot["low_attendance_students"]:
        names = ", ".join(r["name"] for r in snapshot["low_attendance_students"][:5])
        lines.append(f"- Students with attendance below 75%: {names}")
    return "\n".join(lines)


def ask_assistant(conn, aid, question: str) -> str:
    snapshot = _gather_academy_snapshot(conn, aid)
    client = _get_client()
    if client is None:
        return _fallback_answer(snapshot) + "\n\n_(To enable conversational answers, set GROQ_API_KEY in your environment.)_"

    import json
    try:
        resp = client.chat.completions.create(
            model=config.GROQ_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Verified academy data snapshot (JSON):\n{json.dumps(snapshot, default=str)}\n\nQuestion: {question}"},
            ],
            temperature=0.3,
            max_tokens=700,
        )
        return resp.choices[0].message.content
    except Exception as e:
        return _fallback_answer(snapshot) + f"\n\n_(Groq API error, showing verified data directly instead: {e})_"


SAMPLE_QUESTIONS = [
    "How much fee did we collect this month?",
    "How many students have unpaid fees?",
    "Which students have low attendance?",
    "Which class has the highest enrollment?",
    "Show me this month's financial summary.",
    "Write a polite fee reminder for parents.",
    "Suggest ways to improve attendance.",
]


def render(conn, user):
    aid = user["academy_id"]
    st.title("🤖 AI Assistant")
    st.caption("Ask questions about your academy. Answers are grounded in your real, verified data — never invented.")

    if not config.GROQ_API_KEY:
        st.info("GROQ_API_KEY is not set. The assistant will still answer using your verified data directly, without AI-generated phrasing. Set GROQ_API_KEY in your environment to enable full conversational responses.")

    if "ai_history" not in st.session_state:
        st.session_state["ai_history"] = []

    st.markdown("**Try asking:**")
    cols = st.columns(3)
    for i, q in enumerate(SAMPLE_QUESTIONS):
        with cols[i % 3]:
            if st.button(q, key=f"sample_{i}", use_container_width=True):
                st.session_state["ai_pending"] = q

    for role, content in st.session_state["ai_history"]:
        with st.chat_message(role):
            st.markdown(content)

    pending = st.session_state.pop("ai_pending", None)
    user_input = st.chat_input("Ask about students, fees, attendance, performance...") or pending

    if user_input:
        st.session_state["ai_history"].append(("user", user_input))
        with st.chat_message("user"):
            st.markdown(user_input)
        with st.chat_message("assistant"):
            with st.spinner("Checking your academy's records..."):
                answer = ask_assistant(conn, aid, user_input)
            st.markdown(answer)
        st.session_state["ai_history"].append(("assistant", answer))
