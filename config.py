"""
Central configuration for EduFlow.
Reads from environment variables / .env first, falls back to Streamlit
secrets (st.secrets) when running on Streamlit Community Cloud.
"""
import os
from dotenv import load_dotenv

load_dotenv()


def _get(key: str, default: str = "") -> str:
    """Env var first, then st.secrets (if available), then default."""
    val = os.getenv(key)
    if val:
        return val
    try:
        import streamlit as st
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return default


# --- Branding ---
APP_NAME = "EduFlow"
APP_TAGLINE = "Less Administration. More Education."

COLORS = {
    "primary": "#142B4A",     # Deep Navy Blue
    "secondary": "#2563EB",   # Royal Blue
    "accent": "#38BDF8",      # Soft Cyan
    "background": "#F4F7FB",  # Light Blue-Gray
    "card": "#FFFFFF",
    "text": "#172B4D",
    "success": "#16A34A",
    "warning": "#D97706",
    "error": "#DC2626",
}

# --- Database ---
DATABASE_PATH = _get("DATABASE_PATH", "eduflow.db")

# --- Security ---
APP_SECRET = _get("APP_SECRET", "dev-secret-change-me")
SESSION_TIMEOUT_MINUTES = int(_get("SESSION_TIMEOUT_MINUTES", "120"))

# --- Groq AI ---
GROQ_API_KEY = _get("GROQ_API_KEY", "")
GROQ_MODEL = _get("GROQ_MODEL", "llama-3.3-70b-versatile")

# --- Optional SMTP ---
SMTP_HOST = _get("SMTP_HOST", "")
SMTP_PORT = int(_get("SMTP_PORT", "587") or 587)
SMTP_USERNAME = _get("SMTP_USERNAME", "")
SMTP_PASSWORD = _get("SMTP_PASSWORD", "")
SMTP_FROM_EMAIL = _get("SMTP_FROM_EMAIL", "")

# --- Optional WhatsApp Cloud API ---
WHATSAPP_PHONE_NUMBER_ID = _get("WHATSAPP_PHONE_NUMBER_ID", "")
WHATSAPP_ACCESS_TOKEN = _get("WHATSAPP_ACCESS_TOKEN", "")

# --- Roles ---
ROLES = ["super_admin", "academy_owner", "administrator", "teacher", "accountant", "parent"]

# --- Subscription Plans ---
PLANS = {
    "STARTER": {
        "price_monthly": 29,
        "features": {"students", "teachers", "attendance", "fees", "basic_reports"},
    },
    "PROFESSIONAL": {
        "price_monthly": 79,
        "features": {
            "students", "teachers", "attendance", "fees", "basic_reports",
            "ai_assistant", "automation", "exams", "advanced_reports", "parent_portal",
        },
    },
    "ENTERPRISE": {
        "price_monthly": 149,
        "features": {
            "students", "teachers", "attendance", "fees", "basic_reports",
            "ai_assistant", "automation", "exams", "advanced_reports", "parent_portal",
            "multi_branch", "advanced_ai", "custom_roles", "priority_support",
        },
    },
}
