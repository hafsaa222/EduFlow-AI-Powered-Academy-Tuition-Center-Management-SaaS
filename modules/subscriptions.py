import pandas as pd
import streamlit as st
import config
from components.ui import metric_card, status_badge, empty_state


def render(conn, user):
    aid = user["academy_id"]
    st.title("💼 Subscription & Billing")

    academy = conn.execute("SELECT * FROM academies WHERE id=?", (aid,)).fetchone()
    plan = config.PLANS.get(academy["plan"], config.PLANS["STARTER"])

    c1, c2, c3 = st.columns(3)
    with c1: metric_card("Current Plan", academy["plan"])
    with c2:
        st.markdown(f"<div class='eduflow-card'><div class='eduflow-metric-label'>Status</div>{status_badge(academy['subscription_status'])}</div>", unsafe_allow_html=True)
    with c3: metric_card("Renews / Expires", academy["subscription_ends_at"] or "—")

    st.markdown("##### Features included in your plan")
    st.write(", ".join(sorted(plan["features"])).replace("_", " "))

    st.markdown("##### Available Plans")
    for plan_name, p in config.PLANS.items():
        with st.container(border=True):
            badge = " (current)" if plan_name == academy["plan"] else ""
            st.markdown(f"**{plan_name}{badge}** — ${p['price_monthly']}/month")
            st.caption(", ".join(sorted(p["features"])).replace("_", " "))
            if plan_name != academy["plan"] and user["role"] == "academy_owner":
                if st.button(f"Request upgrade/downgrade to {plan_name}", key=f"req_{plan_name}"):
                    conn.execute(
                        "INSERT INTO notifications (academy_id, title, body, audience) VALUES (?,?,?, 'owner')",
                        (aid, "Plan change requested", f"Academy owner requested a change to {plan_name}. A Super Admin must approve this — no payment has been processed."),
                    )
                    conn.commit()
                    st.info("Request submitted. No payment has been processed — this app does not claim to process real payments unless a verified payment gateway is integrated.")

    if "multi_branch" in plan["features"]:
        st.markdown("##### Branches (Enterprise feature)")
        branches = conn.execute("SELECT * FROM branches WHERE academy_id=?", (aid,)).fetchall()
        if branches:
            st.dataframe(pd.DataFrame([dict(r) for r in branches]), use_container_width=True, hide_index=True)
        else:
            empty_state("No branches yet.")
        with st.form("add_branch_form", clear_on_submit=True):
            name = st.text_input("Branch name")
            address = st.text_input("Address")
            if st.form_submit_button("Add Branch"):
                if name.strip():
                    conn.execute("INSERT INTO branches (academy_id, name, address, is_main) VALUES (?,?,?,0)", (aid, name.strip(), address))
                    conn.commit()
                    st.success(f"Branch '{name}' added.")
                    st.rerun()
    else:
        st.info("Multi-branch management is an Enterprise feature. Upgrade your plan to manage multiple campuses.")

    st.markdown("##### Billing History")
    st.caption("This demo tracks subscription status changes via the platform audit log rather than real invoicing, since no payment gateway is connected.")
    rows = conn.execute(
        "SELECT created_at, action, details FROM audit_logs WHERE academy_id=? AND action IN ('change_plan','reactivate_academy','deactivate_academy') ORDER BY created_at DESC",
        (aid,)
    ).fetchall()
    if rows:
        st.dataframe(pd.DataFrame([dict(r) for r in rows]), use_container_width=True, hide_index=True)
    else:
        empty_state("No billing events yet.")
