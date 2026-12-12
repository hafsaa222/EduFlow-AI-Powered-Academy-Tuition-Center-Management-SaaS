"""
Authentication, password security and role-based access control.

Security notes:
- Passwords are hashed with bcrypt - never stored or logged in plain text.
- Every protected page calls require_role(...) which checks the *backend*
  session state, not just whether a sidebar link is hidden. Hiding a nav
  item is a UX nicety, not a security control, in this app.
"""
import bcrypt
import streamlit as st
from database.connection import log_action


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def current_user():
    return st.session_state.get("user")


def is_logged_in() -> bool:
    return current_user() is not None


def login(conn, email: str, password: str):
    """Returns (success: bool, message: str)."""
    row = conn.execute(
        "SELECT * FROM users WHERE email = ? AND is_active = 1", (email.strip().lower(),)
    ).fetchone()
    if not row:
        return False, "No active account found with that email."
    if not verify_password(password, row["password_hash"]):
        return False, "Incorrect password."

    # Check academy-level subscription / active status (super_admin exempt)
    if row["role"] != "super_admin":
        academy = conn.execute(
            "SELECT * FROM academies WHERE id = ?", (row["academy_id"],)
        ).fetchone()
        if not academy or not academy["is_active"]:
            return False, "This academy's account has been deactivated. Contact support."

    st.session_state["user"] = {
        "id": row["id"],
        "academy_id": row["academy_id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
        "linked_teacher_id": row["linked_teacher_id"],
        "linked_parent_id": row["linked_parent_id"],
    }
    log_action(conn, row["academy_id"], row["id"], "login", "")
    return True, "Welcome back!"


def logout():
    st.session_state.pop("user", None)
    st.rerun()


def require_login():
    if not is_logged_in():
        st.warning("Please log in to continue.")
        st.stop()


def require_role(*allowed_roles):
    """Call at the top of any protected page body. Stops execution if not permitted."""
    require_login()
    user = current_user()
    if user["role"] not in allowed_roles:
        st.error("You don't have permission to view this page.")
        st.stop()
    return user


def academy_scope(user):
    """Returns the academy_id this user's queries must be scoped to.
    Raises if a non-super-admin somehow has no academy (defensive)."""
    if user["role"] == "super_admin":
        return None
    if not user["academy_id"]:
        st.error("Account misconfigured: no academy assigned.")
        st.stop()
    return user["academy_id"]
