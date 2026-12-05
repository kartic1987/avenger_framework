"""Page 2: CRM Case Queue, Human Agent Escalations & Handoff Context Inspector."""

import pandas as pd
import streamlit as st

from src.exporter import export_crm_case_pdf
from src.vector_store import DEPARTMENTS, list_crm_cases, log_civic_event, update_crm_case_status

st.caption(
    "Frontline customer service agents and department managers can inspect routed cases, review anonymized citizen "
    "context, update ticket status, and download structured CRM handoff dossiers."
)

# Filters
with st.container(border=True):
    f1, f2 = st.columns([1.5, 1.5])
    dept_filter = f1.selectbox("Filter by department", options=list(DEPARTMENTS), key="civic_crm_dept")
    status_filter = f2.selectbox(
        "Filter by case status",
        options=["All", "Escalated to Agent", "In Review", "AI Resolved", "Closed"],
        key="civic_crm_status",
    )

cases = list_crm_cases(department=dept_filter, status=status_filter)
if not cases:
    st.info("No CRM cases match the current filters. Submit inquiries in **Citizen Chat & Triage** or adjust filters.")
    st.stop()

# Queue Summary Badges
esc_count = sum(1 for c in cases if c.get("status") == "Escalated to Agent")
res_count = sum(1 for c in cases if c.get("status") in ("AI Resolved", "Closed"))
with st.container(horizontal=True):
    st.badge(f"Visible cases: {len(cases)}", icon=":material/inbox:", color="blue")
    st.badge(f"Needs agent action: {esc_count}", icon=":material/priority_high:", color="orange")
    st.badge(f"Resolved / Closed: {res_count}", icon=":material/check_circle:", color="green")

# Case Queue Table
with st.container(border=True):
    st.markdown("**CRM case & escalation queue** (select a row to inspect handoff details)")
    rows = [
        {
            "Case ID": c.get("case_id"),
            "Department": c.get("department"),
            "Channel": c.get("channel"),
            "Status": c.get("status"),
            "Priority": c.get("priority"),
            "SLA (hrs)": c.get("sla_hours"),
            "PII Masked": c.get("pii_redactions", 0),
            "Redacted Inquiry": (c.get("redacted_inquiry", "")[:95] + "...")
            if len(c.get("redacted_inquiry", "")) > 95
            else c.get("redacted_inquiry", ""),
        }
        for c in cases
    ]
    sel = st.dataframe(
        pd.DataFrame(rows),
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="civic_crm_table",
        alt="Municipal CRM inquiry queue showing routed department, escalation status, priority, and anonymized inquiry text",
    )

sel_rows = sel.selection.rows if sel and sel.selection else []
active_idx = sel_rows[0] if sel_rows else 0
if active_idx >= len(cases):
    active_idx = 0
active_case = cases[active_idx]

# Active Case Context & Agent Actions
with st.container(border=True):
    h1, h2 = st.columns([2.6, 1.4], vertical_alignment="center")
    h1.subheader(f"Case `{active_case['case_id']}` — {active_case.get('department')}", anchor=False, icon=":material/folder_shared:")
    with h2:
        with st.container(horizontal=True, horizontal_alignment="right"):
            st.download_button(
                "Download Handoff PDF",
                data=export_crm_case_pdf(active_case),
                file_name=f"{active_case['case_id']}_handoff.pdf",
                mime="application/pdf",
                icon=":material/picture_as_pdf:",
                key="civic_dl_case_pdf",
            )

    with st.container(horizontal=True):
        st.badge(active_case.get("status", ""), color="orange" if active_case.get("escalated") else "green")
        st.badge(active_case.get("priority", ""), color="blue")
        st.badge(f"Channel: {active_case.get('channel')}", color="violet")
        st.badge(f"Confidence: {active_case.get('confidence_pct')}%", color="gray")

    c_left, c_right = st.columns(2)
    with c_left:
        st.info(active_case.get("redacted_inquiry", ""), title="Anonymized citizen inquiry")
        st.markdown("**Cited Municipal Policies:** " + (", ".join(f"`{k}`" for k in (active_case.get("cited_kb_ids") or [])) or "None"))
    with c_right:
        st.warning(active_case.get("agent_handoff_brief", ""), title="CRM Escalation & Context Brief")
        if active_case.get("escalation_reasons"):
            st.caption("Triggers: " + ", ".join(active_case["escalation_reasons"]))

    with st.expander("View AI citizen response", on_change="rerun", key=f"civic_resp_exp_{active_case['case_id']}") as resp_exp:
        if resp_exp.open:
            st.markdown(active_case.get("ai_response", ""))

    # Agent Status Update
    st.space("xsmall")
    u1, u2, u3 = st.columns([1.2, 2.0, 1.0], vertical_alignment="bottom")
    next_status = u1.selectbox(
        "Update case status",
        options=["Escalated to Agent", "In Review", "AI Resolved", "Closed"],
        index=["Escalated to Agent", "In Review", "AI Resolved", "Closed"].index(
            active_case.get("status", "Escalated to Agent")
            if active_case.get("status") in ("Escalated to Agent", "In Review", "AI Resolved", "Closed")
            else "Escalated to Agent"
        ),
        key=f"civic_status_pick_{active_case['case_id']}",
    )
    agent_note = u2.text_input(
        "Agent resolution note (optional)",
        value=active_case.get("agent_resolution_note", ""),
        placeholder="Document outbound callback, verification result, or housing referral...",
        key=f"civic_agent_note_{active_case['case_id']}",
    )
    if u3.button("Save CRM update", type="primary", icon=":material/save:", width="stretch", key=f"civic_save_btn_{active_case['case_id']}"):
        update_crm_case_status(active_case["case_id"], next_status, agent_note)
        log_civic_event("CRM_CASE_UPDATED", "Human Agent", active_case["case_id"], {"new_status": next_status})
        st.success(f"Updated `{active_case['case_id']}` to **{next_status}**.")
        st.rerun()
