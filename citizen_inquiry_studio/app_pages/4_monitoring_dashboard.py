"""Page 4: Department Manager & IT Operational Monitoring Dashboard + Audit Trail."""

from collections import Counter

import pandas as pd
import streamlit as st

from src.exporter import export_monitoring_pdf
from src.vector_store import list_citizen_feedback, list_civic_audit_events, list_crm_cases

cases = list_crm_cases()
feedback = list_citizen_feedback()
audit_events = list_civic_audit_events()

h_cap, h_dl = st.columns([3.0, 1.0], vertical_alignment="bottom")
h_cap.caption(
    "Real-time monitoring of citizen inquiry routing, AI deflection rate, escalation SLA compliance, citizen "
    "feedback, and public-sector PII audit logs."
)
with h_dl:
    with st.container(horizontal=True, horizontal_alignment="right"):
        st.download_button(
            "Download Report PDF",
            data=export_monitoring_pdf(cases, feedback),
            file_name="civic_assist_monitoring_report.pdf",
            mime="application/pdf",
            icon=":material/picture_as_pdf:",
            key="civic_dl_mon_pdf",
        )

if not cases:
    st.info("No operational inquiries recorded yet. Start a conversation or run a Q&A simulation first.")
    st.stop()

# 1. Operational KPIs
total = len(cases)
escalated = sum(1 for c in cases if c.get("escalated"))
resolved_pct = round((total - escalated) / max(1, total) * 100.0, 1)
avg_ms = round(sum(float(c.get("response_latency_ms") or 0.0) for c in cases) / max(1, total), 1)
pii_total = sum(int(c.get("pii_redactions") or 0) for c in cases)
pos_fb = sum(1 for f in feedback if int(f.get("rating", 0)) > 0)
csat_label = f"{round(pos_fb / len(feedback) * 100.0, 0):.0f}%" if feedback else "—"

with st.grid(4, gap="medium"):
    st.metric("Total citizen inquiries", str(total), delta=f"{len({c.get('channel') for c in cases})} active channels", border=True, height="stretch")
    st.metric("AI self-service resolution", f"{resolved_pct}%", delta=f"{escalated} escalated to agents", border=True, height="stretch")
    st.metric("Avg triage latency", f"{avg_ms} ms", delta="ChromaDB RAG + routing", border=True, height="stretch")
    st.metric("PII identifiers masked", str(pii_total), delta=f"CSAT: {csat_label}", border=True, height="stretch")

# 2. ECharts Analytics
c1, c2 = st.columns(2)
with c1:
    with st.container(border=True):
        st.markdown("**Inquiries by municipal department**")
        dept_counts = Counter(c.get("department", "General") for c in cases)
        dept_df = pd.DataFrame([{"Department": k, "Inquiries": v} for k, v in dept_counts.items()])
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis"},
                "dataset": {"source": dept_df},
                "xAxis": {"type": "category"},
                "yAxis": {"type": "value", "minInterval": 1},
                "series": [{"type": "bar", "encode": {"x": "Department", "y": "Inquiries"}, "itemStyle": {"borderRadius": [6, 6, 0, 0]}}],
            },
            height=270,
            alt="Bar chart showing citizen inquiry count routed per municipal department",
        )

with c2:
    with st.container(border=True):
        st.markdown("**Intake channel & escalation breakdown**")
        chan_counts = Counter(c.get("channel", "Web Portal") for c in cases)
        chan_df = pd.DataFrame([{"Channel": k, "Count": v} for k, v in chan_counts.items()])
        st.echarts_chart(
            {
                "tooltip": {"trigger": "item"},
                "dataset": {"source": chan_df},
                "series": [
                    {
                        "type": "pie",
                        "radius": ["42%", "72%"],
                        "encode": {"itemName": "Channel", "value": "Count"},
                        "label": {"formatter": "{b}: {c}"},
                    }
                ],
            },
            height=270,
            alt="Donut chart showing citizen inquiry distribution across Web Portal, Mobile App, and Voice Transcript channels",
        )

# 3. Citizen Feedback & Audit Trail
f_col, a_col = st.columns(2)
with f_col:
    with st.container(border=True):
        st.markdown("**Citizen response feedback (`civic_feedback`)**")
        if feedback:
            fb_df = pd.DataFrame([
                {
                    "Case / Turn": f.get("target_id"),
                    "Department": f.get("department"),
                    "Channel": f.get("channel"),
                    "Rating": "Helpful" if int(f.get("rating", 0)) > 0 else "Needs Review",
                    "Timestamp": f.get("timestamp_utc"),
                }
                for f in feedback[:20]
            ])
            st.dataframe(fb_df, hide_index=True, alt="Citizen feedback log captured from conversational assistant")
        else:
            st.caption("No thumbs ratings captured yet. Rate responses inside **Citizen Chat & Triage**.")

with a_col:
    with st.container(border=True):
        st.markdown("**Transparency & PII compliance audit trail**")
        if audit_events:
            aud_df = pd.DataFrame([
                {
                    "Action": ev.get("action"),
                    "Actor / Channel": ev.get("actor_role"),
                    "Subject ID": ev.get("target"),
                    "Timestamp": ev.get("timestamp_utc"),
                }
                for ev in audit_events[:20]
            ])
            st.dataframe(aud_df, hide_index=True, alt="Audit log of citizen inquiry routing, CRM updates, and KB changes")
        else:
            st.caption("No audit events recorded yet.")
