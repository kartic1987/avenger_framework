"""Public Service Citizen Inquiry Assistant — Multipage Streamlit Entry Point."""

from pathlib import Path
import sys

import streamlit as st

_APP_ROOT = Path(__file__).resolve().parent
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from src.inquiry_engine import handle_citizen_inquiry
from src.sample_civic_data import DEFAULT_MUNICIPAL_KB, SYNTHETIC_INQUIRY_BENCHMARK
from src.vector_store import get_civic_db_stats, save_kb_articles

st.set_page_config(
    page_title="CivicAssist AI — Public Service Citizen Inquiry Assistant",
    page_icon=":material/account_balance:",
    layout="wide",
)

if "civic_chat_history" not in st.session_state:
    st.session_state["civic_chat_history"] = []

# Bootstrap municipal policy KB & initial baseline triage cases once when ChromaDB collections are empty
stats = get_civic_db_stats()
if stats["kb_articles"] == 0:
    save_kb_articles(DEFAULT_MUNICIPAL_KB)
if stats["crm_cases"] == 0:
    for sample in SYNTHETIC_INQUIRY_BENCHMARK[:3]:
        handle_citizen_inquiry(
            sample["inquiry"],
            channel=sample["channel"],
            use_ai=False,
            is_repeat_contact=sample["is_repeat_contact"],
            persist_case=True,
        )

pages = [
    st.Page(
        "app_pages/1_citizen_assistant.py",
        title="Citizen Chat & Triage",
        icon=":material/support_agent:",
        help="Multi-turn web, mobile, and voice inquiry assistant with PII anonymization and automated specialist escalation.",
    ),
    st.Page(
        "app_pages/2_crm_escalations.py",
        title="CRM Queue & Escalations",
        icon=":material/assignment_ind:",
        help="Inspect escalated cases, anonymized agent handoff briefs, SLA priorities, and export PDF dossiers.",
    ),
    st.Page(
        "app_pages/3_knowledge_and_crm_sync.py",
        title="Knowledge Base & CRM Sync",
        icon=":material/library_books:",
        help="Manage municipal department policies in ChromaDB, ingest PDF/CSV/ZIP guides, and run batch Q&A simulations.",
    ),
    st.Page(
        "app_pages/4_monitoring_dashboard.py",
        title="Monitoring & Audit",
        icon=":material/monitoring:",
        help="Track department volume, AI resolution rate, response latency, citizen feedback, and compliance audit logs.",
    ),
]

current_page = st.navigation(pages, position="hidden")

with st.container(key="civic_site_header", gap="small"):
    with st.container(key="civic_brand_wrap", gap="xsmall"):
        st.header("CivicAssist AI", anchor=False, icon=":material/account_balance:", text_alignment="center")
        st.caption("Municipal Citizen Inquiry & Case Routing Assistant", text_alignment="center")

    nav_cols = st.columns(len(pages), gap="xsmall")
    for idx, (col, p) in enumerate(zip(nav_cols, pages)):
        is_active = p.url_path == current_page.url_path
        tab_key = f"civic_tab_active_{idx}" if is_active else f"civic_tab_idle_{idx}"
        with col:
            with st.container(key=tab_key):
                if st.button(
                    p.title,
                    icon=p.icon,
                    width="stretch",
                    help=p.help,
                    key=f"civic_nav_btn_{idx}",
                ):
                    if not is_active:
                        st.switch_page(p)

st.html(
    """
    <style>
    .st-key-civic_site_header {
        background: linear-gradient(125deg, #0f172a 0%, #1d4ed8 55%, #0284c7 100%);
        border-radius: 0.85rem;
        padding: 1.05rem 1.25rem 0 1.25rem;
        margin-top: 0;
        margin-bottom: 0.35rem;
        box-shadow: 0 10px 26px -10px rgba(15, 23, 42, 0.45);
        border: 1px solid rgba(255, 255, 255, 0.14);
    }
    .st-key-civic_brand_wrap {
        padding-bottom: 0.3rem;
    }
    .st-key-civic_brand_wrap h2 {
        color: #ffffff;
        margin: 0 0 0.15rem 0;
        padding: 0.15rem 0 0.2rem 0;
        line-height: 1.3;
        font-weight: 700;
        letter-spacing: -0.02em;
    }
    .st-key-civic_brand_wrap p {
        color: #dbeafe;
        margin: 0.05rem 0 0 0;
        line-height: 1.4;
        font-size: 0.94rem;
        font-weight: 500;
    }
    [class*="st-key-civic_tab_idle_"] button {
        background: rgba(255, 255, 255, 0.14);
        color: #eff6ff;
        border: 1px solid rgba(255, 255, 255, 0.22);
        border-bottom: none;
        border-radius: 0.55rem 0.55rem 0 0;
        font-weight: 500;
        transition: background-color 0.15s ease, color 0.15s ease;
    }
    [class*="st-key-civic_tab_idle_"] button:hover {
        background: rgba(255, 255, 255, 0.26);
        color: #ffffff;
        border-color: rgba(255, 255, 255, 0.4);
    }
    [class*="st-key-civic_tab_active_"] button {
        background: #f8fafc;
        color: #1d4ed8;
        border: 1px solid #f8fafc;
        border-bottom: none;
        border-radius: 0.55rem 0.55rem 0 0;
        font-weight: 700;
        box-shadow: 0 -2px 10px rgba(15, 23, 42, 0.18);
    }
    [class*="st-key-civic_tab_active_"] button:hover {
        background: #ffffff;
        color: #1d4ed8;
    }
    </style>
    """
)

st.subheader(current_page.title, anchor=False, icon=current_page.icon)
current_page.run()
