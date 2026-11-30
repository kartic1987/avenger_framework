"""Page 2: Role-Tailored Technical Documentation Explorer, Feedback, and Export."""

from pathlib import Path
import pandas as pd
import streamlit as st

from src.exporter import export_json_bundle, export_markdown_bundle, export_pdf_bundle
from src.storage import list_feedback, log_studio_event, record_feedback

bundle = st.session_state.get("active_bundle")
if not bundle:
    st.info("No repository loaded yet. Head to **Ingest & overview** to analyze a GitHub repo, ZIP archive, or demo.")
    st.stop()

role = str(st.session_state.get("stakeholder_role", "Developer"))
confidentiality = bool(st.session_state.get("confidentiality_mode", True))
ws_id = bundle.get("workspace_id", "")
repo_slug = Path(bundle.get("repo_name", "repo")).name.replace(" ", "_")

# Export Bar
exp_col1, exp_col2 = st.columns([2.2, 1.8], vertical_alignment="bottom")
exp_col1.caption(
    f"Showing technical documentation for **{bundle.get('repo_name')}** tailored to **{role}** "
    f"({'Confidentiality redaction ON' if confidentiality else 'Standard preview'})."
)
with exp_col2:
    with st.container(horizontal=True):
        st.download_button(
            "Markdown",
            data=export_markdown_bundle(bundle, stakeholder_role=role),
            file_name=f"{repo_slug}_{role.lower().replace(' ', '_')}_docs.md",
            mime="text/markdown",
            icon=":material/markdown:",
            key="export_md_btn",
        )
        st.download_button(
            "PDF",
            data=export_pdf_bundle(bundle, stakeholder_role=role),
            file_name=f"{repo_slug}_{role.lower().replace(' ', '_')}_docs.pdf",
            mime="application/pdf",
            icon=":material/picture_as_pdf:",
            key="export_pdf_btn",
        )
        st.download_button(
            "JSON",
            data=export_json_bundle(bundle),
            file_name=f"{repo_slug}_bundle.json",
            mime="application/json",
            icon=":material/data_object:",
            key="export_json_btn",
        )

# Executive / Stakeholder Brief
with st.container(border=True):
    st.markdown(bundle.get("overview_markdown", ""))

st.space("small")

# Interactive Module Browser & Deep Doc Card
files = bundle.get("files", [])
module_docs = bundle.get("module_docs", {})
edges = bundle.get("dependency_graph", {}).get("edges", [])
all_langs = sorted({f["language"] for f in files})

selected_langs = st.pills(
    "Filter by language",
    options=all_langs,
    selection_mode="multi",
    default=all_langs,
    key="docs_lang_pills",
)
filtered_files = [f for f in files if not selected_langs or f["language"] in selected_langs]
if not filtered_files:
    st.warning("No files match the selected language filter.")
    st.stop()

left_col, right_col = st.columns([1.05, 1.95])
with left_col:
    mod_rows = [
        {
            "Path": pf["path"],
            "Language": pf["language"],
            "LoC": pf["loc"],
            "Doc %": pf["existing_doc_ratio_pct"],
        }
        for pf in filtered_files
    ]
    mod_df = pd.DataFrame(mod_rows)
    sel_event = st.dataframe(
        mod_df,
        hide_index=True,
        height=470,
        on_select="rerun",
        selection_mode="single-row",
        key=f"docs_table_{ws_id}",
        alt="Interactive list of documented repository files; select a row to view full documentation",
    )

selected_indices = sel_event.selection.rows if sel_event and sel_event.selection else []
selected_idx = selected_indices[0] if selected_indices else 0
if selected_idx >= len(filtered_files):
    selected_idx = 0
active_pf = filtered_files[selected_idx]
active_doc = module_docs.get(active_pf["path"], {})

with right_col:
    with st.container(border=True):
        h1, h2 = st.columns([3, 1], vertical_alignment="center")
        h1.subheader(active_pf["name"], icon=":material/description:")
        h2.badge(active_pf["language"], color="indigo")
        st.caption(f"Path: `{active_pf['path']}` · Lines: `{active_pf['loc']}` · Generator: `{active_doc.get('generation_mode', 'Analyzer')}`")

        st.markdown("**Technical Summary**")
        st.write(active_doc.get("summary", ""))

        stake_note = active_doc.get("stakeholder_notes", {}).get(role, "")
        if stake_note:
            st.info(stake_note, title=f"{role} focus")

        c1, c2, c3 = st.columns(3)
        c1.markdown(f"**Symbols / Units ({len(active_pf.get('methods', []))})**")
        c1.caption(", ".join(active_pf.get("methods", [])[:8]) or "None")
        c2.markdown(f"**DB Tables ({len(active_pf.get('tables', []))})**")
        c2.caption(", ".join(active_pf.get("tables", [])[:8]) or "None")
        c3.markdown("**Calls / Copybooks**")
        c3.caption(", ".join((active_pf.get("calls", []) + active_pf.get("copybooks", []))[:8]) or "None")

        inbound = [e["source"] for e in edges if e["target"] == active_pf["path"]]
        outbound = [f"{e['target']} ({e['relation']})" for e in edges if e["source"] == active_pf["path"]]
        if inbound or outbound:
            st.caption(f"Inbound callers: `{', '.join(inbound) or 'None'}` | Outbound: `{', '.join(outbound) or 'None'}`")

        st.markdown("**Risks & Modernization Hint**")
        for r in active_doc.get("risks", []):
            st.markdown(f"- {r}")
        st.caption(f"Modernization recommendation: {active_doc.get('modernization_hint', '')}")

        # Developer Feedback Widget
        st.space("xsmall")
        fb_col1, fb_col2 = st.columns([1.2, 2.8], vertical_alignment="bottom")
        rating_val = fb_col1.feedback("thumbs", key=f"fb_thumbs_{ws_id}_{active_pf['path']}")
        fb_note = fb_col2.text_input(
            "Documentation accuracy note (optional)",
            placeholder="Suggest correction or confirm accuracy for KT handover...",
            key=f"fb_note_{ws_id}_{active_pf['path']}",
        )
        if st.button("Submit feedback", icon=":material/rate_review:", key=f"fb_btn_{ws_id}_{active_pf['path']}"):
            if rating_val is None and not fb_note.strip():
                st.warning("Select thumbs up/down or enter a note before submitting feedback.")
            else:
                record_feedback(
                    workspace_id=ws_id,
                    target_id=active_pf["path"],
                    rating=1 if rating_val == 1 else (0 if rating_val == 0 else 1),
                    comment=fb_note,
                    stakeholder_role=role,
                )
                log_studio_event("DOC_FEEDBACK", role, active_pf["path"], details={"rating": rating_val})
                st.success("Feedback recorded for documentation quality tracking.")

        # Source Preview
        code_exp = st.expander("View source code (confidentiality redacted)", on_change="rerun", key=f"code_exp_{active_pf['path']}")
        if code_exp.open:
            lang_hint = {
                "Java": "java",
                "COBOL": "cobol",
                "COBOL Copybook": "cobol",
                "PL/SQL": "sql",
                "Python": "python",
                "JavaScript": "javascript",
                "TypeScript": "typescript",
                "Config/XML": "xml",
                "Documentation": "markdown",
            }.get(active_pf["language"], "text")
            preview_lines = active_pf.get("redacted_text", "").splitlines()[:250]
            st.code("\n".join(preview_lines), language=lang_hint, line_numbers=True)
            if active_pf["loc"] > 250:
                st.caption(f"Showing first 250 of {active_pf['loc']} lines.")
