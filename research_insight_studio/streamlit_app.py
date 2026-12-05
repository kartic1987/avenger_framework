"""Life Sciences Research Paper Insight Extractor — Multipage Streamlit Entry Point."""

from pathlib import Path
import sys

import streamlit as st

_APP_ROOT = Path(__file__).resolve().parent
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

st.set_page_config(
    page_title="BioInsight Studio — Life Sciences Research Extractor",
    page_icon=":material/biotech:",
    layout="wide",
)

if "ls_use_ai" not in st.session_state:
    st.session_state["ls_use_ai"] = True
if "ls_include_internal_kb" not in st.session_state:
    st.session_state["ls_include_internal_kb"] = True
if "ls_qa_history" not in st.session_state:
    st.session_state["ls_qa_history"] = []

pages = [
    st.Page(
        "app_pages/1_ingest_and_library.py",
        title="Ingest & literature library",
        icon=":material/biotech:",
        help="Ingest papers from PubMed API, bioRxiv API, or PDF/XML/ZIP uploads and monitor ChromaDB library coverage.",
    ),
    st.Page(
        "app_pages/2_paper_insights.py",
        title="Extracted insights & sections",
        icon=":material/article:",
        help="Explore IMRaD section summaries, keyword-highlighted abstracts/results, experimental evidence matrices, provenance, and Markdown/PDF/JSON exports.",
    ),
    st.Page(
        "app_pages/3_knowledge_graph.py",
        title="Biomedical graph & trends",
        icon=":material/hub:",
        help="Explore interactive compound-target-disease co-occurrence graphs and study phase / licensing analytics.",
    ),
    st.Page(
        "app_pages/4_unified_qa_and_search.py",
        title="Unified search & AI Q&A",
        icon=":material/forum:",
        help="Search and ask grounded AI questions across external literature and internal ChromaDB knowledge bases with full citation traceability.",
    ),
]

current_page = st.navigation(pages, position="hidden")

with st.container(key="ls_site_header", gap="small"):
    with st.container(key="ls_brand_wrap", gap="xsmall"):
        st.header("BioInsight Studio", anchor=False, icon=":material/biotech:", text_alignment="center")
        st.caption("Pharma R&D Literature Intelligence", text_alignment="center")

    nav_cols = st.columns(len(pages), gap="xsmall")
    for idx, (col, p) in enumerate(zip(nav_cols, pages)):
        is_active = p.url_path == current_page.url_path
        tab_key = f"ls_tab_active_{idx}" if is_active else f"ls_tab_idle_{idx}"
        with col:
            with st.container(key=tab_key):
                if st.button(
                    p.title,
                    icon=p.icon,
                    width="stretch",
                    help=p.help,
                    key=f"ls_nav_btn_{idx}",
                ):
                    if not is_active:
                        st.switch_page(p)

st.html(
    """
    <style>
    .st-key-ls_site_header {
        background: linear-gradient(125deg, #042f2e 0%, #0f766e 54%, #0284c7 100%);
        border-radius: 0.85rem;
        padding: 1.1rem 1.25rem 0 1.25rem;
        margin-top: 0;
        margin-bottom: 0.35rem;
        box-shadow: 0 10px 26px -10px rgba(4, 47, 46, 0.45);
        border: 1px solid rgba(255, 255, 255, 0.14);
    }
    .st-key-ls_brand_wrap {
        padding-bottom: 0.3rem;
    }
    .st-key-ls_brand_wrap h2 {
        color: #ffffff;
        margin: 0 0 0.15rem 0;
        padding: 0.15rem 0 0.2rem 0;
        line-height: 1.3;
        font-weight: 700;
        letter-spacing: -0.02em;
    }
    .st-key-ls_brand_wrap p {
        color: #ccfbf1;
        margin: 0.05rem 0 0 0;
        line-height: 1.4;
        font-size: 0.94rem;
        font-weight: 500;
    }
    [class*="st-key-ls_tab_idle_"] button {
        background: rgba(255, 255, 255, 0.14);
        color: #f0fdfa;
        border: 1px solid rgba(255, 255, 255, 0.22);
        border-bottom: none;
        border-radius: 0.55rem 0.55rem 0 0;
        font-weight: 500;
        transition: background-color 0.15s ease, color 0.15s ease;
    }
    [class*="st-key-ls_tab_idle_"] button:hover {
        background: rgba(255, 255, 255, 0.26);
        color: #ffffff;
        border-color: rgba(255, 255, 255, 0.4);
    }
    [class*="st-key-ls_tab_active_"] button {
        background: #f8fafc;
        color: #0f766e;
        border: 1px solid #f8fafc;
        border-bottom: none;
        border-radius: 0.55rem 0.55rem 0 0;
        font-weight: 700;
        box-shadow: 0 -2px 10px rgba(4, 47, 46, 0.18);
    }
    [class*="st-key-ls_tab_active_"] button:hover {
        background: #ffffff;
        color: #0f766e;
    }
    </style>
    """
)

st.subheader(current_page.title, anchor=False, icon=current_page.icon)
current_page.run()
