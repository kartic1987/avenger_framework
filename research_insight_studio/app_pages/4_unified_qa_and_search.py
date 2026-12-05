"""Page 4: Unified Semantic Search & Grounded AI Q&A across Literature & Internal ChromaDB KB."""

import pandas as pd
import streamlit as st

from src.insight_engine import answer_research_question, highlight_keywords_markdown
from src.vector_store import (
    list_papers,
    list_research_feedback,
    log_research_event,
    query_literature_and_internal_kb,
    record_research_feedback,
)

papers = list_papers()
role = "Research Team"
use_ai = bool(st.session_state.get("ls_use_ai", True))
include_internal = bool(st.session_state.get("ls_include_internal_kb", True))

tool_mode = st.segmented_control(
    "Research workspace tool",
    options=["AI literature assistant", "Unified cross-source search", "Researcher feedback log"],
    default="AI literature assistant",
    key="ls_qa_mode",
)

if tool_mode == "AI literature assistant":
    st.caption(
        f"Ask scientific, efficacy, biomarker, or safety questions across external literature"
        f"{' and internal R&D knowledge chunks' if include_internal else ''}."
    )

    starter_qs = [
        "Compare efficacy metrics, cohorts, and safety signals across all oncology / KRAS studies.",
        "What PK or formulation risks apply to AVX-412 Phase III dosing?",
        "Summarize CRISPR CAR-T tumor regression outcomes and off-target rates.",
    ]
    picked_chip = None
    with st.container(horizontal=True):
        for idx, sq in enumerate(starter_qs):
            if st.button(sq, key=f"ls_chip_{idx}"):
                picked_chip = sq
        if st.session_state.get("ls_qa_history") and st.button("Clear chat", icon=":material/delete_sweep:", key="ls_qa_clear"):
            st.session_state["ls_qa_history"] = []
            st.rerun()

    messages: list[dict] = st.session_state.setdefault("ls_qa_history", [])
    for m_idx, msg in enumerate(messages):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant":
                cites = msg.get("citations") or []
                if cites:
                    cite_str = ", ".join(f"`{c['paper_id']}` ({c['section']})" for c in cites)
                    st.caption(f"Traceable sources: {cite_str} · Engine: {msg.get('mode', '')}")
                fb_val = st.feedback("thumbs", key=f"ls_qa_fb_{m_idx}")
                if fb_val is not None and not msg.get("fb_saved"):
                    record_research_feedback(
                        target_id=f"QA:{msg.get('question', '')[:60]}",
                        rating=int(fb_val),
                        stakeholder_role=role,
                    )
                    msg["fb_saved"] = True

    typed = st.chat_input("Ask across PubMed, bioRxiv, uploaded papers & internal KB...", submit_mode="disable", key="ls_chat_input")
    active_q = picked_chip or typed

    if active_q:
        messages.append({"role": "user", "content": active_q})
        with st.chat_message("user"):
            st.markdown(active_q)

        with st.chat_message("assistant"):
            with st.status(":shimmer[Querying ChromaDB literature & internal KB]", type="compact") as st_box:
                res = answer_research_question(
                    question=active_q,
                    papers=papers,
                    stakeholder_role=role,
                    use_ai=use_ai,
                    include_internal_rag=include_internal,
                )
                st_box.update(label=f"Retrieved {len(res['citations'])} grounded passage(s)", state="complete")

            st.markdown(res["answer"])
            if res["citations"]:
                cite_str = ", ".join(f"`{c['paper_id']}` ({c['section']})" for c in res["citations"])
                st.caption(f"Traceable sources: {cite_str} · Engine: {res['mode']}")

        messages.append({
            "role": "assistant",
            "content": res["answer"],
            "citations": res["citations"],
            "mode": res["mode"],
            "question": active_q,
        })
        log_research_event("RESEARCH_QA", role, active_q[:80])
        st.rerun()

elif tool_mode == "Unified cross-source search":
    s1, s2 = st.columns([3, 1], vertical_alignment="bottom")
    q = s1.text_input(
        "Semantic search across literature sections & internal ChromaDB knowledge",
        placeholder="e.g. CYP3A4 drug-drug interaction, IC50 potency, hepatotoxicity...",
        key="ls_sem_query",
    )
    src_opts = ["All"] + sorted({p.get("source_type", "") for p in papers if p.get("source_type")})
    src_pick = s2.selectbox("Source filter", options=src_opts, key="ls_sem_source")

    if q.strip():
        hits = query_literature_and_internal_kb(
            query=q,
            top_k=8,
            source_filter=src_pick,
            include_internal_rag=include_internal,
        )
        st.caption(f"Found {len(hits)} semantic passage(s) in ChromaDB.")
        kws = [w for w in q.split() if len(w) >= 2]
        for h in hits:
            with st.container(border=True):
                st.markdown(
                    f"**`{h['paper_id']}`** · {h['title']} · *{h['section']}* · "
                    f":blue-badge[{h['origin']}] :green-badge[{round(h['similarity']*100, 1)}% match]"
                )
                st.caption(f"Source: {h['source_type']} | Compliance: {h['license_tier']}")
                st.markdown(highlight_keywords_markdown(h["text"][:900], kws))
    else:
        st.caption("Enter any biological target, assay metric, endpoint, or compound name to search semantically.")

else:
    st.caption("Researcher and stakeholder feedback captured in ChromaDB (`lifesci_feedback`).")
    fb_items = list_research_feedback()
    if not fb_items:
        st.info("No feedback submitted yet. Rate insights on **Extracted insights & sections** or AI answers in chat.")
    else:
        rows = [
            {
                "Timestamp (UTC)": item.get("timestamp_utc"),
                "Stakeholder Role": item.get("stakeholder_role"),
                "Target": item.get("target_id"),
                "Rating": "Accurate / Helpful" if item.get("rating", 0) > 0 else "Needs Review",
                "Comment": item.get("comment") or "—",
            }
            for item in fb_items
        ]
        st.dataframe(pd.DataFrame(rows), hide_index=True, alt="Researcher and stakeholder feedback log")
