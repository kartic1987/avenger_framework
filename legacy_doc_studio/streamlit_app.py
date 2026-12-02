"""Legacy Codebase Documentation Studio — Main Streamlit multipage entry point."""

from pathlib import Path
import sys

import streamlit as st

_APP_ROOT = Path(__file__).resolve().parent
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from src.doc_generator import STAKEHOLDER_ROLES, build_documentation_bundle
from src.ingestion import ingest_from_demo_repo
from src.storage import list_workspaces, load_workspace, log_studio_event, save_workspace
from src.vector_store import get_vectordb_stats

st.set_page_config(
    page_title="Legacy Doc Studio — AI Codebase Documentation",
    page_icon=":material/hub:",
    layout="wide",
)

# Initialize session state cleanly once
if "stakeholder_role" not in st.session_state:
    st.session_state["stakeholder_role"] = "Developer"
if "confidentiality_mode" not in st.session_state:
    st.session_state["confidentiality_mode"] = True
if "use_ai_enrichment" not in st.session_state:
    st.session_state["use_ai_enrichment"] = True
if "qa_history" not in st.session_state:
    st.session_state["qa_history"] = {}

if "active_workspace_id" not in st.session_state:
    saved_list = list_workspaces()
    if saved_list:
        st.session_state["active_workspace_id"] = saved_list[0]["workspace_id"]
        st.session_state["active_bundle"] = saved_list[0]
    else:
        demo_ingested = ingest_from_demo_repo()
        demo_bundle = build_documentation_bundle(demo_ingested, use_ai=False)
        saved_demo = save_workspace(demo_bundle)
        st.session_state["active_workspace_id"] = saved_demo["workspace_id"]
        st.session_state["active_bundle"] = saved_demo

# Navigation
pages = [
    st.Page(
        "app_pages/1_ingest_and_overview.py",
        title="Ingest & overview",
        icon=":material/cloud_upload:",
        help="Ingest a GitHub repository URL, codebase ZIP archive, or multi-language demo and review documentation coverage KPIs and commit activity.",
    ),
    st.Page(
        "app_pages/2_technical_docs.py",
        title="Technical docs & export",
        icon=":material/menu_book:",
        help="Browse role-tailored executive and module-level documentation, inspect source snippets, submit feedback, and export Markdown, PDF, or JSON.",
    ),
    st.Page(
        "app_pages/3_architecture_and_deps.py",
        title="Architecture & graph",
        icon=":material/hub:",
        help="Explore the interactive cross-language dependency graph and auto-generated Mermaid architecture and execution sequence diagrams.",
    ),
    st.Page(
        "app_pages/4_code_search_and_qa.py",
        title="Search & AI Q&A",
        icon=":material/chat:",
        help="Search symbols, tables, and code lines or chat with the codebase-grounded AI assistant and review stakeholder feedback.",
    ),
]

with st.sidebar:
    st.markdown("### Legacy Doc Studio")
    st.caption("IT Services AI Knowledge & KT Hub")

current_page = st.navigation(pages, position="sidebar")

with st.sidebar:
    st.selectbox(
        "Stakeholder view",
        options=list(STAKEHOLDER_ROLES),
        key="stakeholder_role",
        help="Adapts documentation summaries, risk priorities, and AI Q&A tone to your team role.",
    )

    def _on_workspace_select() -> None:
        wid = st.session_state.get("sidebar_ws_select")
        if wid and wid != st.session_state.get("active_workspace_id"):
            loaded = load_workspace(wid)
            if loaded is not None:
                st.session_state["active_workspace_id"] = wid
                st.session_state["active_bundle"] = loaded
                log_studio_event("WORKSPACE_SWITCHED", st.session_state["stakeholder_role"], wid)

    workspaces = list_workspaces()
    if workspaces:
        ws_ids = [w["workspace_id"] for w in workspaces]
        ws_labels = {
            w["workspace_id"]: f"{w.get('repo_name', w['workspace_id'])} ({w.get('source_type', '')})"
            for w in workspaces
        }
        cur_ws = st.session_state.get("active_workspace_id")
        if cur_ws in ws_ids:
            st.session_state["sidebar_ws_select"] = cur_ws
        else:
            st.session_state["sidebar_ws_select"] = ws_ids[0]
        st.selectbox(
            "Active repository workspace",
            options=ws_ids,
            format_func=lambda wid: ws_labels.get(wid, wid),
            key="sidebar_ws_select",
            on_change=_on_workspace_select,
        )

    st.toggle(
        "Client confidentiality mode",
        key="confidentiality_mode",
        help="Automatically redacts DB credentials, tokens, and PII patterns across source previews and AI prompts.",
    )
    st.toggle(
        "Use Gemini AI enrichment",
        key="use_ai_enrichment",
        help="Uses Gemini when GEMINI_API_KEY is configured; falls back seamlessly to deterministic structural analysis offline.",
    )

    bundle = st.session_state.get("active_bundle")
    vdb_stats = get_vectordb_stats()
    if bundle:
        m = bundle.get("metrics", {})
        st.caption(
            f"Mode: {bundle.get('ai_mode', 'Structural')}\n\n"
            f"Vector DB: ChromaDB ({vdb_stats['workspace_count']} repos · {m.get('vectordb_chunks', vdb_stats['chunk_count'])} chunks)\n\n"
            f"Files: {m.get('total_files', 0)} · LoC: {m.get('total_loc', 0):,} · "
            f"Secrets Masked: {m.get('redacted_secrets_count', 0)}"
        )

st.title(current_page.title, icon=current_page.icon)
current_page.run()
