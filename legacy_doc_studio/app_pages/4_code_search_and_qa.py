"""Page 4: Interactive Codebase Search, Grounded AI Q&A Assistant, and Feedback Log."""

import pandas as pd
import streamlit as st

from src.doc_generator import answer_codebase_question, search_codebase
from src.storage import list_feedback, log_studio_event, record_feedback

bundle = st.session_state.get("active_bundle")
if not bundle:
    st.info("No repository loaded yet. Head to **Ingest & overview** to analyze a repository.")
    st.stop()

ws_id = bundle.get("workspace_id", "")
role = str(st.session_state.get("stakeholder_role", "Developer"))
use_ai = bool(st.session_state.get("use_ai_enrichment", True))

mode = st.segmented_control(
    "Workspace tool",
    options=["AI codebase assistant", "Symbol & line search", "Stakeholder feedback log"],
    default="AI codebase assistant",
    key="search_qa_mode",
)

if mode == "AI codebase assistant":
    st.caption(
        f"Ask architecture, data-flow, business-rule, or onboarding questions about **{bundle.get('repo_name')}**. "
        f"Responses are tailored for **{role}** and grounded in extracted files and dependency edges."
    )

    history_map: dict[str, list[dict]] = st.session_state.setdefault("qa_history", {})
    messages = history_map.setdefault(ws_id, [])

    # Starter prompt chips when chat is fresh
    starter_prompts = [
        "Explain the end-to-end settlement and billing data flow across languages.",
        "Which modules read or update CORE_ACCOUNTS and what risks exist?",
        "What are the top QA edge cases and undocumented hotspots to test first?",
    ]
    chosen_chip = None
    with st.container(horizontal=True):
        for idx, sp in enumerate(starter_prompts):
            if st.button(sp, key=f"qa_chip_{ws_id}_{idx}"):
                chosen_chip = sp
        if messages and st.button("Clear chat", icon=":material/delete_sweep:", key=f"qa_clear_{ws_id}"):
            history_map[ws_id] = []
            st.rerun()

    for m_idx, msg in enumerate(messages):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant":
                cites = msg.get("citations") or []
                if cites:
                    st.caption(f"Sources: {', '.join(f'`{c}`' for c in cites)} · Engine: {msg.get('mode', '')}")
                fb_val = st.feedback("thumbs", key=f"qa_fb_{ws_id}_{m_idx}")
                if fb_val is not None and not msg.get("feedback_saved"):
                    record_feedback(
                        workspace_id=ws_id,
                        target_id=f"QA:{msg.get('question', '')[:60]}",
                        rating=int(fb_val),
                        stakeholder_role=role,
                    )
                    msg["feedback_saved"] = True

    typed_prompt = st.chat_input("Ask a question about this legacy codebase...", submit_mode="disable", key=f"qa_input_{ws_id}")
    active_prompt = chosen_chip or typed_prompt

    if active_prompt:
        messages.append({"role": "user", "content": active_prompt})
        with st.chat_message("user"):
            st.markdown(active_prompt)

        with st.chat_message("assistant"):
            with st.status(":shimmer[Searching indexed modules and synthesizing answer]", type="compact") as status_ui:
                res = answer_codebase_question(bundle, active_prompt, stakeholder_role=role, use_ai=use_ai)
                status_ui.update(label=f"Grounded across {len(res['citations'])} source files", state="complete")

            st.markdown(res["answer"])
            if res["citations"]:
                st.caption(f"Sources: {', '.join(f'`{c}`' for c in res['citations'])} · Engine: {res['mode']}")

        messages.append({
            "role": "assistant",
            "content": res["answer"],
            "citations": res["citations"],
            "mode": res["mode"],
            "question": active_prompt,
        })
        log_studio_event("QA_ASKED", role, ws_id, details={"question": active_prompt[:80]})
        st.rerun()

elif mode == "Symbol & line search":
    s1, s2 = st.columns([3, 1], vertical_alignment="bottom")
    query = s1.text_input(
        "Search symbols, tables, procedures, filenames, or code keywords",
        placeholder="e.g. PKG_SETTLEMENT, BILLCALC, CORE_ACCOUNTS, penalty...",
        key="code_search_query",
    )
    lang_opts = ["All"] + sorted({f["language"] for f in bundle.get("files", [])})
    lang_pick = s2.selectbox("Language", options=lang_opts, key="code_search_lang")

    if query.strip():
        hits = search_codebase(bundle, query, language_filter=lang_pick)
        st.caption(f"Found {len(hits)} matching file(s) for `{query}`.")
        for h in hits:
            with st.container(border=True):
                sem_txt = f" · Semantic match: {h['semantic_similarity']}%" if h.get("semantic_similarity") else ""
                range_txt = f" · Range: `{h['matched_range']}`" if h.get("matched_range") else ""
                st.markdown(f"**`{h['path']}`** · `{h['language']}` · {h['loc']} LoC{sem_txt}{range_txt}")
                st.write(h["summary"])
                if h["symbols"]:
                    st.caption(f"Symbols: {', '.join(h['symbols'])}")
                if h["matched_lines"]:
                    snippet = "\n".join(f"L{ln}: {txt}" for ln, txt in h["matched_lines"])
                    st.code(snippet, language="text")
    else:
        st.caption("Enter any class name, COBOL paragraph, PL/SQL procedure, or SQL table name to search across the repository.")

else:
    st.caption("Review developer and stakeholder documentation quality ratings and improvement suggestions.")
    fb_list = list_feedback(workspace_id=ws_id)
    if not fb_list:
        st.info("No feedback submitted yet for this workspace. Rate module docs on **Technical docs & export** or AI answers in **AI codebase assistant**.")
    else:
        fb_rows = [
            {
                "Timestamp (UTC)": item.get("timestamp_utc"),
                "Role": item.get("stakeholder_role"),
                "Target": item.get("target_id"),
                "Rating": "Helpful" if item.get("rating", 0) > 0 else "Needs Work",
                "Comment": item.get("comment") or "—",
            }
            for item in fb_list
        ]
        st.dataframe(pd.DataFrame(fb_rows), hide_index=True, alt="Stakeholder feedback log on documentation and AI answers")
