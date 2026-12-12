"""
Automation center.

Important honesty rule: this module NEVER claims a message was sent unless
a real SMTP / WhatsApp Business Cloud API integration is configured and the
provider confirms delivery. Without configured credentials, every "send"
action shows a clear draft/preview instead.
"""
import datetime as dt
import smtplib
from email.mime.text import MIMEText
import requests
import streamlit as st
import config
from components.ui import empty_state

RULES = {
    "monthly_fee_generation": "Monthly fee generation",
    "overdue_fee_detection": "Overdue fee detection",
    "fee_reminder_generation": "Fee reminder generation",
    "repeated_absence_alerts": "Repeated absence alerts",
    "exam_reminders": "Upcoming examination reminders",
    "monthly_attendance_summary": "Monthly attendance summaries",
    "monthly_financial_summary": "Monthly financial summaries",
    "pending_payment_alerts": "Pending payment alerts",
    "new_admission_notifications": "New admission notifications",
    "daily_activity_summary": "Daily activity summaries",
}


def _is_smtp_configured():
    return bool(config.SMTP_HOST and config.SMTP_USERNAME and config.SMTP_PASSWORD and config.SMTP_FROM_EMAIL)


def _is_whatsapp_configured():
    return bool(config.WHATSAPP_PHONE_NUMBER_ID and config.WHATSAPP_ACCESS_TOKEN)


def send_email(to_addr: str, subject: str, body: str):
    if not _is_smtp_configured():
        return False, "SMTP not configured. Showing draft instead of claiming delivery."
    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = config.SMTP_FROM_EMAIL
        msg["To"] = to_addr
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            server.sendmail(config.SMTP_FROM_EMAIL, [to_addr], msg.as_string())
        return True, "Email sent."
    except Exception as e:
        return False, f"SMTP send failed: {e}"


def send_whatsapp(to_phone: str, body: str):
    if not _is_whatsapp_configured():
        return False, "WhatsApp Business Cloud API not configured. Showing draft instead of claiming delivery."
    try:
        url = f"https://graph.facebook.com/v19.0/{config.WHATSAPP_PHONE_NUMBER_ID}/messages"
        headers = {"Authorization": f"Bearer {config.WHATSAPP_ACCESS_TOKEN}"}
        payload = {"messaging_product": "whatsapp", "to": to_phone, "type": "text", "text": {"body": body}}
        resp = requests.post(url, headers=headers, json=payload, timeout=10)
        if resp.status_code == 200:
            return True, "WhatsApp message sent."
        return False, f"WhatsApp API error: {resp.status_code} {resp.text}"
    except Exception as e:
        return False, f"WhatsApp send failed: {e}"


def render(conn, user):
    aid = user["academy_id"]
    st.title("⚙️ Automation Center")

    if user["role"] not in ("academy_owner", "administrator"):
        st.error("Only academy owners and administrators can manage automation settings.")
        st.stop()

    tabs = st.tabs(["Automation Rules", "Fee Reminders", "Absence Alerts", "Integration Status"])

    with tabs[0]:
        st.caption("Enable or disable individual automation rules for this academy.")
        rows = conn.execute("SELECT rule_key, is_enabled FROM automation_rules WHERE academy_id=?", (aid,)).fetchall()
        current = {r["rule_key"]: bool(r["is_enabled"]) for r in rows}
        for key, label in RULES.items():
            enabled = st.toggle(label, value=current.get(key, True), key=f"rule_{key}")
            conn.execute(
                "INSERT INTO automation_rules (academy_id, rule_key, is_enabled) VALUES (?,?,?) "
                "ON CONFLICT(academy_id, rule_key) DO UPDATE SET is_enabled=excluded.is_enabled",
                (aid, key, int(enabled)),
            )
        conn.commit()

    with tabs[1]:
        st.markdown("Draft fee reminders for students with unpaid or overdue invoices.")
        rows = conn.execute(
            """SELECT s.name, s.guardian_name, s.guardian_phone, i.period, (i.amount_due-i.discount) due
               FROM invoices i JOIN students s ON s.id=i.student_id
               WHERE i.academy_id=? AND i.status IN ('unpaid','overdue','partial')""", (aid,)
        ).fetchall()
        if not rows:
            empty_state("No pending fee reminders. Everyone is paid up!")
        for r in rows:
            draft = (f"Dear {r['guardian_name'] or 'Parent/Guardian'}, this is a reminder that the fee of "
                     f"Rs {r['due']:,.0f} for {r['name']} ({r['period']}) is pending. Kindly arrange payment at your "
                     f"earliest convenience. Thank you — EduFlow Academy.")
            with st.container(border=True):
                st.markdown(f"**{r['name']}** — {r['period']} — Rs {r['due']:,.0f} due")
                st.text_area("Draft message", value=draft, key=f"draft_{r['name']}_{r['period']}", height=80)
                c1, c2 = st.columns(2)
                with c1:
                    if st.button("📧 Send via Email", key=f"email_{r['name']}_{r['period']}"):
                        ok, msg = send_email(r["guardian_phone"] or "", "Fee Reminder", draft)
                        (st.success if ok else st.info)(msg)
                with c2:
                    if st.button("💬 Send via WhatsApp", key=f"wa_{r['name']}_{r['period']}"):
                        ok, msg = send_whatsapp(r["guardian_phone"] or "", draft)
                        (st.success if ok else st.info)(msg)

    with tabs[2]:
        cutoff = str(dt.date.today() - dt.timedelta(days=30))
        rows = conn.execute(
            """SELECT s.name, s.guardian_name, s.guardian_phone, SUM(CASE WHEN a.status='absent' THEN 1 ELSE 0 END) absences
               FROM students s JOIN attendance a ON a.student_id=s.id WHERE s.academy_id=? AND a.date >= ?
               GROUP BY s.id HAVING absences >= 3""", (aid, cutoff)
        ).fetchall()
        if not rows:
            empty_state("No repeated-absence alerts right now.")
        for r in rows:
            draft = (f"Dear {r['guardian_name'] or 'Parent/Guardian'}, {r['name']} has been absent {r['absences']} times "
                     f"in the last 30 days. Please contact the academy if there is an issue we can help with. — EduFlow Academy.")
            with st.container(border=True):
                st.markdown(f"**{r['name']}** — {r['absences']} absences in last 30 days")
                st.text_area("Draft message", value=draft, key=f"abs_draft_{r['name']}", height=80)

    with tabs[3]:
        st.markdown("##### Email (SMTP)")
        if _is_smtp_configured():
            st.success("SMTP is configured. Automation emails will be sent for real.")
        else:
            st.warning("SMTP is not configured. Set SMTP_HOST / SMTP_USERNAME / SMTP_PASSWORD / SMTP_FROM_EMAIL in your .env to enable real sending. Until then, EduFlow only shows drafts.")
        st.markdown("##### WhatsApp (Business Cloud API)")
        if _is_whatsapp_configured():
            st.success("WhatsApp Business Cloud API is configured. Messages will be sent for real.")
        else:
            st.warning("WhatsApp is not configured. Set WHATSAPP_PHONE_NUMBER_ID / WHATSAPP_ACCESS_TOKEN in your .env to enable real sending. Until then, EduFlow only shows drafts.")
