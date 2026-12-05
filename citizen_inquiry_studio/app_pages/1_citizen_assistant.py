"""Page 1: Multi-Channel Conversational Citizen Assistant with Auto-Triage & Escalation."""

import streamlit as st

from src.inquiry_engine import handle_citizen_inquiry
from src.vector_store import log_civic_event, record_citizen_feedback

st.caption(
    "Ask questions across Social Services, Housing, and Permits. Sensitive citizen identifiers are automatically "
    "anonymized, answers cite official municipal policies, and urgent or complex cases escalate straight to CRM agents."
)

# Channel & Simulation Controls
with st.container(border=True):
    c_chan, c_rep, c_clr = st.columns([2.2, 1.3, 0.9], vertical_alignment="bottom")
    channel = c_chan.segmented_control(
        "Citizen intake channel",
        options=["Web Portal", "Mobile App", "Voice Transcript"],
        default="Web Portal",
        key="civic_channel",
    )
    repeat_contact = c_rep.toggle(
        "Flag as repeat contact",
        value=False,
        key="civic_repeat_flag",
        help="Simulates a citizen who has already contacted the agency previously about this issue.",
    )
    if c_clr.button("New conversation", icon=":material/refresh:", width="stretch", key="civic_clear_chat"):
        st.session_state["civic_chat_history"] = []
        st.rerun()

# Quick sample inquiry chips for live demonstration
sample_prompts = [
    "What documents do I need for SNAP food & utility assistance?",
    "I received a 14-day eviction notice with court next week—can I get rental aid?",
    "Do I need engineering drawings for a $10,000 kitchen cabinet renovation permit?",
]
picked_prompt = None
with st.container(horizontal=True):
    for idx, sp in enumerate(sample_prompts):
        if st.button(sp, key=f"civic_chip_{idx}"):
            picked_prompt = sp

history: list[dict] = st.session_state.setdefault("civic_chat_history", [])
for m_idx, msg in enumerate(history):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant":
            meta = msg.get("meta") or {}
            cites = ", ".join(f"`{c}`" for c in (meta.get("cited_kb_ids") or [])) or "None"
            badge_color = "orange" if meta.get("escalated") else "green"
            status_lbl = "Escalated to Agent" if meta.get("escalated") else "AI Resolved"
            with st.container(horizontal=True):
                st.badge(meta.get("department", "General"), color="blue")
                st.badge(status_lbl, color=badge_color)
                if meta.get("pii_redactions", 0) > 0:
                    st.badge(f"PII Redacted: {meta['pii_redactions']}", color="violet")
            st.caption(
                f"CRM Case: `{meta.get('case_id', '—')}` · Policies: {cites} · "
                f"Latency: {meta.get('response_latency_ms', 0)} ms · {meta.get('generation_mode', '')}"
            )
            if meta.get("escalated"):
                st.warning(
                    meta.get("handoff_brief", ""),
                    title=f"CRM Escalation Created · {meta.get('priority', '')} (SLA: {meta.get('sla_hours', 12)}h)",
                )

            fb_val = st.feedback("thumbs", key=f"civic_chat_fb_{m_idx}")
            if fb_val is not None and not msg.get("fb_saved"):
                record_citizen_feedback(
                    target_id=str(meta.get("case_id") or f"TURN-{m_idx}"),
                    rating=int(fb_val),
                    department=str(meta.get("department", "General")),
                    channel=str(meta.get("channel", channel or "Web Portal")),
                )
                msg["fb_saved"] = True
                log_civic_event("CITIZEN_FEEDBACK", str(channel), str(meta.get("case_id", "")), {"rating": int(fb_val)})

placeholder = (
    "Paste voice transcript e.g. [00:12] Caller: My power shut-off notice is tomorrow..."
    if channel == "Voice Transcript"
    else "Ask about benefits, housing waitlists, eviction help, building or business permits..."
)
typed = st.chat_input(placeholder, submit_mode="disable", key="civic_chat_input")
active_prompt = picked_prompt or typed

if active_prompt:
    history.append({"role": "user", "content": active_prompt})
    with st.chat_message("user"):
        st.markdown(active_prompt)

    with st.chat_message("assistant"):
        with st.status(":shimmer[Anonymizing PII, routing department & searching municipal KB]", type="compact") as box:
            res = handle_citizen_inquiry(
                raw_inquiry=active_prompt,
                channel=str(channel or "Web Portal"),
                conversation_history=history[:-1],
                use_ai=True,
                is_repeat_contact=bool(repeat_contact),
                persist_case=True,
            )
            case = res["case"]
            box.update(
                label=f"Routed to {case['department']} ({case['status']})",
                state="complete",
            )
        st.markdown(case["ai_response"])

    history.append({
        "role": "assistant",
        "content": case["ai_response"],
        "meta": {
            "case_id": case.get("case_id"),
            "department": case.get("department"),
            "channel": case.get("channel"),
            "escalated": case.get("escalated"),
            "priority": case.get("priority"),
            "sla_hours": case.get("sla_hours"),
            "pii_redactions": case.get("pii_redactions", 0),
            "cited_kb_ids": case.get("cited_kb_ids", []),
            "response_latency_ms": case.get("response_latency_ms", 0),
            "generation_mode": case.get("generation_mode", ""),
            "handoff_brief": case.get("agent_handoff_brief", ""),
        },
    })
    st.rerun()
