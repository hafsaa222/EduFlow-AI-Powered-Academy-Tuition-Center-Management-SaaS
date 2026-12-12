import streamlit as st
import config
from database.connection import get_connection
from auth.core import login, is_logged_in, current_user, academy_scope
from components.ui import apply_theme, sidebar_nav
import seed_data

from modules import dashboard, students, teachers, classes, attendance, fees, expenses, exams, parents, reports, subscriptions
from automation import rules as automation
from ai import assistant as ai_assistant
from admin import super_admin

st.set_page_config(page_title=f"{config.APP_NAME} — Academy Management", page_icon="🎓", layout="wide")
apply_theme()

conn = get_connection()
seed_data.seed_demo_data(conn)  # safe no-op after first run


def login_page():
    col1, col2, col3 = st.columns([1, 1.3, 1])
    with col2:
        st.markdown(
            f"""
            <div style="text-align:center; padding-top: 2.5rem;">
                <div style="font-size:2.4rem;">🎓</div>
                <h1 style="margin-bottom:0;">{config.APP_NAME}</h1>
                <p style="color:#64748B;">{config.APP_TAGLINE}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.container(border=True):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            if st.button("Log In", use_container_width=True):
                ok, msg = login(conn, email, password)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

        with st.expander("🔑 Demo login credentials"):
            st.markdown(
                """
                All demo accounts use password **`Demo@123`** (super admin uses `SuperAdmin@123`):

                | Role | Email |
                |---|---|
                | Academy Owner | owner@demo.eduflow |
                | Administrator | admin@demo.eduflow |
                | Accountant | accountant@demo.eduflow |
                | Teacher | teacher@demo.eduflow |
                | Parent | parent*&lt;id&gt;*@demo.eduflow (see Students → Parents) |
                | Super Admin | superadmin@eduflow.app / `SuperAdmin@123` |
                """
            )


def feature_allowed(academy, feature_key: str) -> bool:
    plan = config.PLANS.get(academy["plan"], config.PLANS["STARTER"])
    return feature_key in plan["features"]


def main_app():
    user = current_user()

    if user["role"] == "super_admin":
        with st.sidebar:
            st.markdown(f"### 🛡️ {config.APP_NAME} — Platform Admin")
            st.markdown(f"**{user['name']}**")
            if st.button("🚪 Log out", use_container_width=True):
                from auth.core import logout
                logout()
        super_admin.render(conn, user)
        return

    aid = academy_scope(user)
    academy = conn.execute("SELECT * FROM academies WHERE id=?", (aid,)).fetchone()

    role = user["role"]
    nav_items = [("dashboard", "Dashboard", "📊")]

    if role in ("academy_owner", "administrator", "teacher"):
        nav_items.append(("students", "Students", "🎓"))
    if role in ("academy_owner", "administrator"):
        nav_items.append(("teachers", "Teachers", "👩‍🏫"))
        nav_items.append(("classes", "Classes", "🏫"))
    if role in ("academy_owner", "administrator", "teacher"):
        nav_items.append(("attendance", "Attendance", "🗓️"))
    if role in ("academy_owner", "administrator", "accountant"):
        nav_items.append(("fees", "Fees & Payments", "💳"))
        nav_items.append(("expenses", "Expenses", "💰"))
    if role in ("academy_owner", "administrator", "teacher") and feature_allowed(academy, "exams"):
        nav_items.append(("exams", "Examinations", "📝"))
    if role == "parent" and feature_allowed(academy, "parent_portal"):
        nav_items.append(("parent_portal", "My Children", "👨‍👩‍👧"))
    if role in ("academy_owner", "administrator", "accountant") and feature_allowed(academy, "advanced_reports"):
        nav_items.append(("reports", "Reports", "📈"))
    if role in ("academy_owner", "administrator") and feature_allowed(academy, "automation"):
        nav_items.append(("automation", "Automation", "⚙️"))
    if role in ("academy_owner", "administrator") and feature_allowed(academy, "ai_assistant"):
        nav_items.append(("ai", "AI Assistant", "🤖"))
    if role == "academy_owner":
        nav_items.append(("subscription", "Subscription", "💼"))

    if academy["subscription_status"] == "expired":
        st.sidebar.error("Subscription expired. Some features may be limited. Contact support to renew.")

    selected = sidebar_nav(user, nav_items)

    routes = {
        "dashboard": dashboard.render,
        "students": students.render,
        "teachers": teachers.render,
        "classes": classes.render,
        "attendance": attendance.render,
        "fees": fees.render,
        "expenses": expenses.render,
        "exams": exams.render,
        "parent_portal": parents.render,
        "reports": reports.render,
        "automation": automation.render,
        "ai": ai_assistant.render,
        "subscription": subscriptions.render,
    }
    handler = routes.get(selected)
    if handler:
        handler(conn, user)
    else:
        st.error("Page not found.")


if is_logged_in():
    main_app()
else:
    login_page()
