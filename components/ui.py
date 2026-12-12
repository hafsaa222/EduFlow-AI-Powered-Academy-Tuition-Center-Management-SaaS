import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import config


def apply_theme():
    c = config.COLORS
    st.markdown(
        f"""
        <style>
        .stApp {{ background-color: {c['background']}; }}
        [data-testid="stSidebar"] {{
            background-color: {c['primary']};
        }}
        [data-testid="stSidebar"] * {{ color: #FFFFFF !important; }}
        .eduflow-card {{
            background: {c['card']};
            border-radius: 14px;
            padding: 1.1rem 1.3rem;
            box-shadow: 0 2px 10px rgba(20,43,74,0.08);
            margin-bottom: 0.9rem;
            border: 1px solid rgba(20,43,74,0.06);
        }}
        .eduflow-metric-label {{
            color: #64748B; font-size: 0.82rem; font-weight: 600;
            text-transform: uppercase; letter-spacing: 0.03em;
        }}
        .eduflow-metric-value {{
            color: {c['text']}; font-size: 1.9rem; font-weight: 700; margin-top: 2px;
        }}
        .eduflow-metric-delta-up {{ color: {c['success']}; font-size: 0.8rem; font-weight: 600; }}
        .eduflow-metric-delta-down {{ color: {c['error']}; font-size: 0.8rem; font-weight: 600; }}
        .eduflow-badge-success {{ background:{c['success']}1A; color:{c['success']}; padding:2px 10px; border-radius:999px; font-size:0.78rem; font-weight:600; }}
        .eduflow-badge-warning {{ background:{c['warning']}1A; color:{c['warning']}; padding:2px 10px; border-radius:999px; font-size:0.78rem; font-weight:600; }}
        .eduflow-badge-error {{ background:{c['error']}1A; color:{c['error']}; padding:2px 10px; border-radius:999px; font-size:0.78rem; font-weight:600; }}
        .eduflow-empty {{ text-align:center; padding: 2rem 1rem; color:#94A3B8; }}
        h1, h2, h3 {{ color: {c['text']}; }}
        .stButton>button {{
            background-color: {c['secondary']}; color: white; border-radius: 8px; border: none;
        }}
        .stButton>button:hover {{ background-color: {c['primary']}; color: white; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def metric_card(label, value, delta=None, delta_positive=True):
    delta_html = ""
    if delta is not None:
        cls = "eduflow-metric-delta-up" if delta_positive else "eduflow-metric-delta-down"
        arrow = "▲" if delta_positive else "▼"
        delta_html = f'<div class="{cls}">{arrow} {delta}</div>'
    st.markdown(
        f"""
        <div class="eduflow-card">
            <div class="eduflow-metric-label">{label}</div>
            <div class="eduflow-metric-value">{value}</div>
            {delta_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def status_badge(status: str):
    status = (status or "").lower()
    mapping = {
        "paid": "eduflow-badge-success", "active": "eduflow-badge-success", "present": "eduflow-badge-success",
        "approved": "eduflow-badge-success", "partial": "eduflow-badge-warning", "pending": "eduflow-badge-warning",
        "late": "eduflow-badge-warning", "trial": "eduflow-badge-warning",
        "unpaid": "eduflow-badge-error", "overdue": "eduflow-badge-error", "absent": "eduflow-badge-error",
        "rejected": "eduflow-badge-error", "inactive": "eduflow-badge-error", "expired": "eduflow-badge-error",
    }
    cls = mapping.get(status, "eduflow-badge-warning")
    return f'<span class="{cls}">{status.title()}</span>'


def empty_state(message: str, icon: str = "📭"):
    st.markdown(f'<div class="eduflow-empty"><div style="font-size:2rem">{icon}</div>{message}</div>', unsafe_allow_html=True)


def bar_chart(df: pd.DataFrame, x: str, y: str, title: str, color=None):
    if df is None or df.empty:
        empty_state("No data yet for this chart.")
        return
    fig = go.Figure(go.Bar(x=df[x], y=df[y], marker_color=color or config.COLORS["secondary"]))
    fig.update_layout(title=title, template="plotly_white", margin=dict(t=40, b=10, l=10, r=10), height=320)
    st.plotly_chart(fig, use_container_width=True)


def line_chart(df: pd.DataFrame, x: str, y: str, title: str, color=None):
    if df is None or df.empty:
        empty_state("No data yet for this chart.")
        return
    fig = go.Figure(go.Scatter(x=df[x], y=df[y], mode="lines+markers", line=dict(color=color or config.COLORS["accent"], width=3)))
    fig.update_layout(title=title, template="plotly_white", margin=dict(t=40, b=10, l=10, r=10), height=320)
    st.plotly_chart(fig, use_container_width=True)


def donut_chart(labels, values, title: str):
    if not values or sum(values) == 0:
        empty_state("No data yet for this chart.")
        return
    fig = go.Figure(go.Pie(labels=labels, values=values, hole=0.6,
                            marker_colors=[config.COLORS["secondary"], config.COLORS["accent"], config.COLORS["warning"], config.COLORS["success"]]))
    fig.update_layout(title=title, template="plotly_white", margin=dict(t=40, b=10, l=10, r=10), height=320)
    st.plotly_chart(fig, use_container_width=True)


def searchable_table(df: pd.DataFrame, search_cols=None, key="table"):
    """Renders a dataframe with a search box filtering the given columns."""
    if df is None or df.empty:
        empty_state("No records found.")
        return df
    q = st.text_input("🔍 Search", key=f"{key}_search", placeholder="Type to filter...")
    if q and search_cols:
        mask = pd.Series(False, index=df.index)
        for col in search_cols:
            if col in df.columns:
                mask |= df[col].astype(str).str.contains(q, case=False, na=False)
        df = df[mask]
    st.dataframe(df, use_container_width=True, hide_index=True)
    return df


def sidebar_nav(user, nav_items):
    """nav_items: list of (key, label, icon). Returns selected key."""
    with st.sidebar:
        st.markdown(f"### 🎓 {config.APP_NAME}")
        st.caption(config.APP_TAGLINE)
        st.markdown("---")
        st.markdown(f"**{user['name']}**")
        st.caption(user["role"].replace("_", " ").title())
        st.markdown("---")
        labels = [f"{icon}  {label}" for _, label, icon in nav_items]
        keys = [key for key, _, _ in nav_items]
        default_idx = 0
        choice = st.radio("Navigate", labels, index=default_idx, label_visibility="collapsed")
        selected_key = keys[labels.index(choice)]
        st.markdown("---")
        if st.button("🚪 Log out", use_container_width=True):
            from auth.core import logout
            logout()
    return selected_key
