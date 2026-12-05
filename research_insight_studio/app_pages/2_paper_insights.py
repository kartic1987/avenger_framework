"""Page 2: Section Summarization, Keyword Highlighting, Experimental Matrix & Provenance Export."""

import pandas as pd
import streamlit as st

from src.exporter import export_research_pdf
from src.insight_engine import highlight_keywords_markdown
from src.vector_store import list_papers, log_research_event, record_research_feedback

papers = list_papers()
if not papers:
    st.info("No papers indexed yet. Go to **Ingest & literature library** first.")
    st.stop()

role = "Research Team"

# Export Toolbar
c_desc, c_exp = st.columns([3.0, 1.0], vertical_alignment="bottom")
c_desc.caption("Inspect traceable experimental insights, IMRaD section summaries, and keyword highlights.")
with c_exp:
    with st.container(horizontal=True, horizontal_alignment="right"):
        st.download_button(
            "Download PDF",
            data=export_research_pdf(papers, stakeholder_role=role),
            file_name="research_insights.pdf",
            mime="application/pdf",
            icon=":material/picture_as_pdf:",
            key="ls_dl_pdf",
        )

# 1. Cross-Paper Experimental Matrix
with st.container(border=True):
    st.subheader("Experimental evidence comparison matrix", icon=":material/table_chart:")
    matrix_rows = []
    for p in papers:
        exp = p.get("experimental") or {}
        matrix_rows.append({
            "Paper ID": p.get("paper_id"),
            "Study Type": exp.get("study_type"),
            "Compounds": ", ".join(exp.get("compounds", [])) or "—",
            "Targets / Biomarkers": ", ".join(exp.get("targets_biomarkers", [])) or "—",
            "Indications": ", ".join(exp.get("diseases", [])) or "—",
            "Cohort": exp.get("cohort_sample_size"),
            "Key Metrics": ", ".join(exp.get("key_metrics", [])[:4]) or "—",
            "License": p.get("license_tier"),
        })
    sel_ev = st.dataframe(
        pd.DataFrame(matrix_rows),
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="ls_matrix_table",
        alt="Comparison matrix of extracted experimental details across ingested scientific articles",
    )

sel_rows = sel_ev.selection.rows if sel_ev and sel_ev.selection else []
active_idx = sel_rows[0] if sel_rows else 0
if active_idx >= len(papers):
    active_idx = 0
active_paper = papers[active_idx]
exp = active_paper.get("experimental") or {}
insights = active_paper.get("ai_insights") or {}

# 2. Deep Paper Insight & Section Highlighter
with st.container(border=True):
    h1, h2 = st.columns([3, 1], vertical_alignment="center")
    h1.subheader(active_paper.get("title", ""), icon=":material/biotech:")
    h2.badge(exp.get("study_type", "Study"), color="green")

    with st.container(horizontal=True):
        st.badge(f"ID: {active_paper.get('pmid_or_doi')}", color="blue")
        st.badge(active_paper.get("source_type", ""), color="violet")
        st.badge(active_paper.get("license_tier", ""), color="orange")

    st.caption(f"Authors: {active_paper.get('authors')} · Journal: {active_paper.get('journal')} · Date: {active_paper.get('publication_date')}")

    st.markdown("**Executive Synthesis**")
    st.write(insights.get("executive_summary", ""))

    takeaway = (insights.get("stakeholder_takeaways") or {}).get("Principal Investigator", "")
    if takeaway:
        st.info(takeaway, title="Key R&D takeaway")

    # Traceable Evidence & Safety Row
    e1, e2 = st.columns(2)
    with e1:
        st.success(f'"{exp.get("evidence_quote", "No quantitative quote extracted.")}"', title="Traceable verbatim evidence")
    with e2:
        st.warning(exp.get("safety_notes", "No safety notes."), title="Safety / protocol considerations")

    # Interactive Keyword Highlighting
    default_kws = list(dict.fromkeys(
        (exp.get("compounds") or []) + (exp.get("targets_biomarkers") or []) + (exp.get("diseases") or [])
    ))[:10]
    custom_kw_str = st.text_input(
        "Highlight custom keywords across sections (comma-separated)",
        value=", ".join(default_kws),
        key=f"ls_kw_input_{active_paper['paper_id']}",
    )
    active_kws = [k.strip() for k in custom_kw_str.split(",") if k.strip()]

    st.markdown("**Segmented Section Summaries**")
    sections = active_paper.get("sections") or {}
    sec_summaries = insights.get("section_summaries") or {}
    for s_idx, (sec_name, sec_body) in enumerate(sections.items()):
        summary_text = sec_summaries.get(sec_name) or sec_body[:500]
        with st.container(border=True):
            st.markdown(f"**{sec_name}**")
            st.markdown(highlight_keywords_markdown(summary_text, active_kws))
            if len(sec_body.strip()) > len(summary_text.strip()) + 40:
                with st.expander(
                    f"View full section source ({len(sec_body):,} chars)",
                    on_change="rerun",
                    key=f"ls_sec_exp_{active_paper['paper_id']}_{s_idx}",
                ) as sec_exp:
                    if sec_exp.open:
                        st.markdown(highlight_keywords_markdown(sec_body, active_kws))

    # Researcher Feedback
    st.space("xsmall")
    f1, f2 = st.columns([1.1, 2.9], vertical_alignment="bottom")
    fb_score = f1.feedback("thumbs", key=f"ls_fb_thumbs_{active_paper['paper_id']}")
    fb_note = f2.text_input(
        "Extraction accuracy feedback (optional)",
        placeholder="Note missing metrics, endpoint corrections, or approval for R&D brief...",
        key=f"ls_fb_note_{active_paper['paper_id']}",
    )
    if st.button("Save insight feedback", icon=":material/rate_review:", key=f"ls_fb_btn_{active_paper['paper_id']}"):
        if fb_score is None and not fb_note.strip():
            st.warning("Select thumbs up/down or enter a note first.")
        else:
            record_research_feedback(
                target_id=active_paper["paper_id"],
                rating=1 if fb_score == 1 else (0 if fb_score == 0 else 1),
                comment=fb_note,
                stakeholder_role=role,
            )
            log_research_event("INSIGHT_FEEDBACK", role, active_paper["paper_id"])
            st.success("Researcher feedback saved to ChromaDB.")
