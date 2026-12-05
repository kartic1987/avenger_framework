"""Page 1: Multi-Source Literature Ingestion (PubMed, bioRxiv, PDF/XML/ZIP) & Library Dashboard."""

import pandas as pd
import streamlit as st

from src.exporter import export_research_pdf
from src.ingestion import (
    SORT_OPTIONS,
    ingest_from_biorxiv_query,
    ingest_from_pubmed_query,
    ingest_uploaded_files_or_zip,
)
from src.insight_engine import enrich_paper_insights
from src.vector_store import (
    delete_paper,
    list_papers,
    log_research_event,
    save_paper_collection,
)

role = "Research Team"
use_ai = bool(st.session_state.get("ls_use_ai", True))

st.caption(
    "Ingest scientific articles in PDF or XML from PubMed, bioRxiv, or internal R&D files into shared ChromaDB "
    "for traceable experimental insight extraction and unified literature exploration."
)

# 1. Ingestion Hub
with st.container(border=True):
    st.subheader("Ingest scientific literature", icon=":material/science:")
    source_mode = st.segmented_control(
        "Select literature source",
        options=[
            "PubMed live API",
            "bioRxiv preprints API",
            "Upload PDF / XML / ZIP",
        ],
        default="PubMed live API",
        key="ls_ingest_source",
    )

    def _finalize_ingestion(raw_papers: list[dict], source_label: str, action_name: str, status_box) -> None:
        enriched = []
        total = len(raw_papers)
        for idx, paper in enumerate(raw_papers, start=1):
            status_box.write(f"Extracting sections & experimental insights ({idx}/{total}): {paper['paper_id']}...")
            enriched.append(enrich_paper_insights(paper, use_ai=use_ai))
        status_box.write("Indexing semantic sections into ChromaDB...")
        res = save_paper_collection(enriched, collection_label=source_label)
        log_research_event(action_name, role, source_label, details=res)
        st.session_state["ls_just_ingested"] = f"{res['papers_saved']} paper(s) ({res['sections_indexed']} section vectors indexed)"
        status_box.update(label=f"Indexed {res['papers_saved']} paper(s)", state="complete", expanded=False)
        st.rerun()

    if source_mode == "PubMed live API":
        with st.form("pubmed_ingest_form", border=False):
            c_q, c_sort, c_n, c_btn = st.columns([2.7, 0.95, 0.7, 1.25], vertical_alignment="bottom")
            pm_query = c_q.text_input(
                "PubMed search query",
                placeholder="e.g. KRAS G12C inhibitor NSCLC OR GLP-1 NASH",
                help="Uses official NCBI PubMed E-utilities (esearch + efetch XML) with public abstract compliance.",
            )
            pm_sort = c_sort.selectbox("Sort by", options=list(SORT_OPTIONS), key="pm_sort")
            pm_max = int(c_n.number_input("Max papers", min_value=1, max_value=15, value=4))
            sub_pm = c_btn.form_submit_button(
                "Fetch & extract from PubMed",
                type="primary",
                icon=":material/travel_explore:",
                width="stretch",
            )
        if sub_pm:
            with st.status("Querying NCBI PubMed E-utilities...", expanded=True) as box:
                try:
                    raw = ingest_from_pubmed_query(pm_query, max_results=pm_max, sort_by=SORT_OPTIONS[pm_sort])
                    _finalize_ingestion(raw, f"PubMed: {pm_query}", "INGEST_PUBMED", box)
                except Exception as exc:
                    box.update(label="PubMed fetch failed", state="error")
                    st.error(str(exc))

    elif source_mode == "bioRxiv preprints API":
        with st.form("biorxiv_ingest_form", border=False):
            b1, b2, b3, b4, b5 = st.columns([2.2, 0.95, 0.75, 0.7, 1.2], vertical_alignment="bottom")
            bio_query = b1.text_input(
                "bioRxiv keyword filter",
                placeholder="e.g. CRISPR, oncology, biomarker, antibody",
            )
            bio_sort = b2.selectbox("Sort by", options=list(SORT_OPTIONS), key="bio_sort")
            bio_days = int(b3.number_input("Lookback (days)", min_value=7, max_value=90, value=30))
            bio_max = int(b4.number_input("Max papers", min_value=1, max_value=12, value=4, key="bio_max"))
            sub_bio = b5.form_submit_button(
                "Fetch & extract bioRxiv",
                type="primary",
                icon=":material/biotech:",
                width="stretch",
            )
        if sub_bio:
            with st.status("Querying bioRxiv API...", expanded=True) as box:
                try:
                    raw = ingest_from_biorxiv_query(
                        bio_query,
                        max_results=bio_max,
                        days_back=bio_days,
                        sort_by=SORT_OPTIONS[bio_sort],
                    )
                    _finalize_ingestion(raw, f"bioRxiv: {bio_query}", "INGEST_BIORXIV", box)
                except Exception as exc:
                    box.update(label="bioRxiv fetch failed", state="error")
                    st.error(str(exc))

    elif source_mode == "Upload PDF / XML / ZIP":
        u_col, u_btn_col = st.columns([3.5, 1.3], vertical_alignment="bottom")
        up_files = u_col.file_uploader(
            "Upload scientific articles (PDF, PubMed/JATS XML, TXT/MD, or batch ZIP)",
            type=["pdf", "xml", "txt", "md", "zip"],
            accept_multiple_files=True,
            key="ls_paper_uploader",
        )
        sub_up = u_btn_col.button(
            "Extract & index uploaded papers",
            type="primary",
            icon=":material/upload_file:",
            width="stretch",
            disabled=not up_files,
            key="ls_upload_btn",
        )
        if up_files and sub_up:
            with st.status("Parsing uploaded articles...", expanded=True) as box:
                try:
                    raw = ingest_uploaded_files_or_zip(up_files)
                    _finalize_ingestion(raw, f"Upload ({len(up_files)} file(s))", "INGEST_UPLOAD", box)
                except Exception as exc:
                    box.update(label="Upload parsing failed", state="error")
                    st.error(str(exc))

if st.session_state.get("ls_just_ingested"):
    msg = st.session_state.pop("ls_just_ingested")
    st.success(
        f"Successfully processed and indexed **{msg}** into ChromaDB! Explore insights below or switch to **Extracted insights & sections**.",
        title="Ingestion & extraction complete",
    )

papers = list_papers()
if not papers:
    st.info("No papers indexed yet. Use one of the ingestion sources above to begin.")
    st.stop()

# 2. Quick Actions & Literature Library Table
with st.container(horizontal=True):
    if st.button("Open Extracted Insights", type="primary", icon=":material/article:", key="ls_goto_insights"):
        st.switch_page("app_pages/2_paper_insights.py")
    if st.button("Open Biomedical Graph", icon=":material/hub:", key="ls_goto_graph"):
        st.switch_page("app_pages/3_knowledge_graph.py")
    if st.button("Unified AI Q&A", icon=":material/forum:", key="ls_goto_qa"):
        st.switch_page("app_pages/4_unified_qa_and_search.py")
    st.download_button(
        "Download PDF Dossier",
        data=export_research_pdf(papers, stakeholder_role=role),
        file_name="research_insights_dossier.pdf",
        mime="application/pdf",
        icon=":material/picture_as_pdf:",
        key="ls_home_dl_pdf",
    )

# 3. Literature Library Table + License / Compliance Governance
with st.container(border=True):
    st.markdown("**Indexed literature library & license compliance**")
    lib_rows = [
        {
            "Paper ID": p.get("paper_id"),
            "Title": p.get("title"),
            "Source": p.get("source_type"),
            "Study Type": (p.get("experimental") or {}).get("study_type"),
            "Targets / Biomarkers": ", ".join((p.get("experimental") or {}).get("targets_biomarkers", [])[:4]) or "—",
            "Compounds": ", ".join((p.get("experimental") or {}).get("compounds", [])[:3]) or "—",
            "Published": p.get("publication_date"),
            "License / Compliance": p.get("license_tier"),
        }
        for p in papers
    ]
    st.dataframe(
        pd.DataFrame(lib_rows),
        hide_index=True,
        alt="Indexed scientific research articles with extracted entities and licensing metadata",
    )

    with st.expander("Manage indexed papers", on_change="rerun", key="ls_manage_exp") as exp_m:
        if exp_m.open:
            del_id = st.selectbox(
                "Select paper to remove from ChromaDB",
                options=[p["paper_id"] for p in papers],
                format_func=lambda pid: next((f"{p['paper_id']} — {p['title'][:65]}" for p in papers if p["paper_id"] == pid), pid),
                key="ls_delete_select",
            )
            if st.button("Remove selected paper", icon=":material/delete:", key="ls_delete_btn"):
                delete_paper(del_id)
                log_research_event("PAPER_REMOVED", role, del_id)
                st.rerun()
