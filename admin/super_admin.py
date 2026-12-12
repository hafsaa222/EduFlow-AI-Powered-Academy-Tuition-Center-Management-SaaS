import datetime as dt
import pandas as pd
import streamlit as st
import config
from components.ui import metric_card, status_badge, empty_state, bar_chart
from database.connection import log_action


def render(conn, user):
    st.title("🛡️ Super Admin — Platform Dashboard")
    st.caption("Platform-level view across all academies. Only Super Admin accounts can see this.")

    tabs = st.tabs(["Platform Overview", "Academy Accounts", "Plan Management", "Activity Logs"])

    with tabs[0]:
        total_academies = conn.execute("SELECT COUNT(*) c FROM academies").fetchone()["c"]
        active_academies = conn.execute("SELECT COUNT(*) c FROM academies WHERE is_active=1").fetchone()["c"]
        total_users = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
        trial_accounts = conn.execute("SELECT COUNT(*) c FROM academies WHERE subscription_status='trial'").fetchone()["c"]
        expired = conn.execute("SELECT COUNT(*) c FROM academies WHERE subscription_status='expired'").fetchone()["c"]

        r1 = st.columns(5)
        with r1[0]: metric_card("Total Academies", total_academies)
        with r1[1]: metric_card("Active Academies", active_academies)
        with r1[2]: metric_card("Platform Users", total_users)
        with r1[3]: metric_card("Trial Accounts", trial_accounts)
        with r1[4]: metric_card("Expired Subscriptions", expired)

        rows = conn.execute("SELECT plan, COUNT(*) c FROM academies GROUP BY plan").fetchall()
        if rows:
            bar_chart(pd.DataFrame([dict(r) for r in rows]), "plan", "c", "Academies by Plan")
        else:
            empty_state("No academies registered yet.")

        st.markdown("##### System Health")
        st.success("Database connection: OK")
        st.success(f"Groq AI: {'Configured' if config.GROQ_API_KEY else 'Not configured (fallback mode active)'}")

    with tabs[1]:
        rows = conn.execute(
            """SELECT a.id, a.name, a.plan, a.subscription_status, a.trial_ends_at, a.subscription_ends_at, a.is_active,
               (SELECT COUNT(*) FROM students WHERE academy_id=a.id) students,
               (SELECT COUNT(*) FROM users WHERE academy_id=a.id) users
               FROM academies a ORDER BY a.created_at DESC"""
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if df.empty:
            empty_state("No academies yet.")
        else:
            st.dataframe(df, use_container_width=True, hide_index=True)
            pick = st.selectbox("Manage academy", ["—"] + df["name"].tolist())
            if pick != "—":
                arow = df[df["name"] == pick].iloc[0]
                aid = int(arow["id"])
                c1, c2 = st.columns(2)
                with c1:
                    if arow["is_active"]:
                        if st.button("🚫 Deactivate Academy"):
                            conn.execute("UPDATE academies SET is_active=0 WHERE id=?", (aid,))
                            conn.commit()
                            log_action(conn, aid, user["id"], "deactivate_academy", pick)
                            st.warning(f"{pick} deactivated.")
                            st.rerun()
                    else:
                        if st.button("✅ Reactivate Academy"):
                            conn.execute("UPDATE academies SET is_active=1 WHERE id=?", (aid,))
                            conn.commit()
                            log_action(conn, aid, user["id"], "reactivate_academy", pick)
                            st.success(f"{pick} reactivated.")
                            st.rerun()
                with c2:
                    new_expiry = st.date_input("Set new subscription expiry", value=dt.date.today() + dt.timedelta(days=30))
                    if st.button("💾 Update Expiry"):
                        conn.execute("UPDATE academies SET subscription_ends_at=?, subscription_status='active' WHERE id=?",
                                     (str(new_expiry), aid))
                        conn.commit()
                        st.success("Subscription expiry updated.")
                        st.rerun()

    with tabs[2]:
        st.markdown("##### Configured Plans")
        for plan_name, plan in config.PLANS.items():
            with st.container(border=True):
                st.markdown(f"**{plan_name}** — ${plan['price_monthly']}/month")
                st.caption(", ".join(sorted(plan["features"])))

        st.markdown("##### Change an Academy's Plan")
        academies = conn.execute("SELECT id, name, plan FROM academies").fetchall()
        academy_map = {a["name"]: a for a in academies}
        if not academy_map:
            empty_state("No academies yet.")
        else:
            pick = st.selectbox("Academy", list(academy_map.keys()), key="plan_pick")
            new_plan = st.selectbox("New plan", list(config.PLANS.keys()))
            if st.button("Apply Plan Change"):
                aid = academy_map[pick]["id"]
                conn.execute("UPDATE academies SET plan=? WHERE id=?", (new_plan, aid))
                conn.commit()
                log_action(conn, aid, user["id"], "change_plan", f"{pick} -> {new_plan}")
                st.success(f"{pick} moved to {new_plan}.")
                st.rerun()

    with tabs[3]:
        rows = conn.execute(
            """SELECT al.created_at, a.name as academy, u.name as actor, al.action, al.details
               FROM audit_logs al LEFT JOIN academies a ON al.academy_id=a.id LEFT JOIN users u ON al.user_id=u.id
               ORDER BY al.created_at DESC LIMIT 200"""
        ).fetchall()
        df = pd.DataFrame([dict(r) for r in rows])
        if df.empty:
            empty_state("No activity recorded yet.")
        else:
            st.dataframe(df, use_container_width=True, hide_index=True)
