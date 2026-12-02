"""Page 1: Repository Ingestion (GitHub URL / ZIP / Demo) & Documentation Coverage Overview."""

from pathlib import Path

import pandas as pd
import streamlit as st

from src.doc_generator import build_documentation_bundle
from src.exporter import export_markdown_bundle, export_pdf_bundle
from src.ingestion import ingest_from_demo_repo, ingest_from_github_url, ingest_from_zip_bytes
from src.storage import list_feedback, log_studio_event, save_workspace

st.caption(
    "Ingest legacy Java, COBOL, PL/SQL, or polyglot repositories from GitHub URLs or ZIP archives "
    "to generate architecture diagrams, dependency graphs, and role-based technical documentation."
)

# 1. Ingestion Studio
with st.container(border=True):
    st.subheader("Ingest legacy codebase", icon=":material/input:")
    ingest_mode = st.segmented_control(
        "Repository source",
        options=[
            "GitHub repository URL",
            "Upload codebase (.zip)",
            "Multi-language demo repo",
        ],
        default="GitHub repository URL",
        key="ingest_source_mode",
    )

    use_ai = bool(st.session_state.get("use_ai_enrichment", True))
    actor_role = str(st.session_state.get("stakeholder_role", "Developer"))

    if ingest_mode == "GitHub repository URL":
        with st.form("github_ingest_form", border=False):
            c_url, c_max = st.columns([3, 1])
            gh_url = c_url.text_input(
                "GitHub repository URL",
                placeholder="https://github.com/owner/repository (supports /tree/branch/subdir)",
                help="Public HTTPS GitHub repository URL. Collects git commit history automatically when git clone succeeds.",
            )
            max_files_gh = int(
                c_max.number_input(
                    "Max source files",
                    min_value=10,
                    max_value=500,
                    value=150,
                    step=25,
                )
            )
            submitted_gh = st.form_submit_button("Ingest from GitHub & document", type="primary", icon=":material/cloud_download:")

        if submitted_gh:
            with st.status("Ingesting GitHub repository...", expanded=True) as status_box:
                try:
                    def _prog_gh(pct: float, msg: str) -> None:
                        status_box.write(msg)

                    ingested = ingest_from_github_url(gh_url, max_files=max_files_gh, progress_cb=_prog_gh)
                    bundle = build_documentation_bundle(ingested, use_ai=use_ai, progress_cb=_prog_gh)
                    saved = save_workspace(bundle)
                    st.session_state["active_workspace_id"] = saved["workspace_id"]
                    st.session_state["active_bundle"] = saved
                    st.session_state["just_documented_notice"] = saved["repo_name"]
                    log_studio_event("REPO_INGESTED_GITHUB", actor_role, saved["repo_name"], details={"files": saved["metrics"]["total_files"]})
                    status_box.update(label=f"Documented {saved['repo_name']}", state="complete", expanded=False)
                    st.rerun()
                except Exception as exc:
                    status_box.update(label="GitHub ingestion failed", state="error")
                    st.error(str(exc))

    elif ingest_mode == "Upload codebase (.zip)":
        c_up, c_opt = st.columns([3, 1])
        zip_file = c_up.file_uploader(
            "Upload entire codebase as a ZIP archive",
            type=["zip"],
            help="Supports Java, COBOL, PL/SQL, Python, JS/TS, SQL, config, and partial Markdown/text docs. Unsafe paths and binaries are filtered out.",
            key="zip_codebase_uploader",
        )
        max_files_zip = int(
            c_opt.number_input(
                "Max source files",
                min_value=10,
                max_value=500,
                value=200,
                step=25,
                key="zip_max_files",
            )
        )
        if zip_file is not None and st.button("Ingest ZIP archive & document", type="primary", icon=":material/folder_zip:", key="ingest_zip_btn"):
            with st.status(f"Extracting and analyzing {zip_file.name}...", expanded=True) as status_box:
                try:
                    def _prog_zip(pct: float, msg: str) -> None:
                        status_box.write(msg)

                    ingested = ingest_from_zip_bytes(zip_file.getvalue(), zip_file.name, max_files=max_files_zip, progress_cb=_prog_zip)
                    bundle = build_documentation_bundle(ingested, use_ai=use_ai, progress_cb=_prog_zip)
                    saved = save_workspace(bundle)
                    st.session_state["active_workspace_id"] = saved["workspace_id"]
                    st.session_state["active_bundle"] = saved
                    st.session_state["just_documented_notice"] = saved["repo_name"]
                    log_studio_event("REPO_INGESTED_ZIP", actor_role, zip_file.name, details={"files": saved["metrics"]["total_files"]})
                    status_box.update(label=f"Documented {saved['repo_name']}", state="complete", expanded=False)
                    st.rerun()
                except Exception as exc:
                    status_box.update(label="ZIP ingestion failed", state="error")
                    st.error(str(exc))

    else:
        st.caption(
            "Loads the built-in synthetic enterprise banking settlement codebase containing Java services, "
            "mainframe COBOL programs + copybooks, Oracle PL/SQL packages, partial legacy docs, and commit history."
        )
        if st.button("Analyze multi-language demo repository", type="primary", icon=":material/play_arrow:", key="ingest_demo_btn"):
            with st.status("Generating documentation for multi-language demo...", expanded=True) as status_box:
                ingested = ingest_from_demo_repo(progress_cb=lambda _p, m: status_box.write(m))
                bundle = build_documentation_bundle(ingested, use_ai=use_ai, progress_cb=lambda _p, m: status_box.write(m))
                saved = save_workspace(bundle)
                st.session_state["active_workspace_id"] = saved["workspace_id"]
                st.session_state["active_bundle"] = saved
                st.session_state["just_documented_notice"] = saved["repo_name"]
                log_studio_event("REPO_INGESTED_DEMO", actor_role, saved["repo_name"])
                status_box.update(label="Demo documentation ready", state="complete", expanded=False)
                st.rerun()

if st.session_state.get("just_documented_notice"):
    doc_repo_name = st.session_state.pop("just_documented_notice")
    st.success(
        f"Documentation generated for **{doc_repo_name}**! View the summary below, download Markdown/PDF directly, or click **Open Technical Docs** for module-level documentation.",
        title="Documentation ready",
    )

bundle = st.session_state.get("active_bundle")
if not bundle:
    st.stop()

metrics = bundle.get("metrics", {})
ws_id = bundle.get("workspace_id", "")
feedback_items = list_feedback(workspace_id=ws_id)
if feedback_items:
    pos_rate = round((sum(1 for f in feedback_items if f.get("rating", 0) > 0) / len(feedback_items)) * 100.0, 0)
    sat_display = f"{pos_rate:.0f}% ({len(feedback_items)} reviews)"
else:
    sat_display = "No ratings yet"

# 2. Coverage & Impact KPIs
st.subheader(f"Repository snapshot: {bundle.get('repo_name')}", icon=":material/analytics:")
with st.container(horizontal=True):
    st.badge(bundle.get("source_type", "Repository"), icon=":material/source:", color="blue")
    st.badge(bundle.get("ai_mode", "Structural Analyzer"), icon=":material/auto_awesome:", color="violet")
    st.badge(
        f"ChromaDB: {metrics.get('vectordb_chunks', 0)} chunks ({metrics.get('embedding_backend', 'local-hash-384')})",
        icon=":material/database:",
        color="blue",
    )
    st.badge(f"Secrets masked: {metrics.get('redacted_secrets_count', 0)}", icon=":material/shield_lock:", color="green")
    st.badge(f"Feedback: {sat_display}", icon=":material/thumb_up:", color="orange")

repo_slug = Path(bundle.get("repo_name", "repo")).name.replace(" ", "_")
with st.container(horizontal=True):
    if st.button("Open Technical Docs", type="primary", icon=":material/menu_book:", key="goto_docs_btn"):
        st.switch_page("app_pages/2_technical_docs.py")
    if st.button("Open Architecture & Graph", icon=":material/hub:", key="goto_arch_btn"):
        st.switch_page("app_pages/3_architecture_and_deps.py")
    if st.button("Ask AI Assistant", icon=":material/chat:", key="goto_qa_btn"):
        st.switch_page("app_pages/4_code_search_and_qa.py")
    st.download_button(
        "Download Markdown",
        data=export_markdown_bundle(bundle, stakeholder_role=actor_role),
        file_name=f"{repo_slug}_{actor_role.lower().replace(' ', '_')}_docs.md",
        mime="text/markdown",
        icon=":material/markdown:",
        key="overview_dl_md_btn",
    )
    st.download_button(
        "Download PDF",
        data=export_pdf_bundle(bundle, stakeholder_role=actor_role),
        file_name=f"{repo_slug}_{actor_role.lower().replace(' ', '_')}_docs.pdf",
        mime="application/pdf",
        icon=":material/picture_as_pdf:",
        key="overview_dl_pdf_btn",
    )

with st.container(border=True):
    st.markdown("**Generated documentation overview**")
    st.markdown(bundle.get("overview_markdown", ""))

cov_gain = round(metrics.get("after_doc_coverage_pct", 0.0) - metrics.get("before_doc_coverage_pct", 0.0), 1)
with st.grid(4, gap="medium"):
    st.metric(
        "Documentation coverage",
        f"{metrics.get('after_doc_coverage_pct', 0)}%",
        delta=f"+{cov_gain}% vs existing ({metrics.get('before_doc_coverage_pct', 0)}%)",
        border=True,
        height="stretch",
    )
    st.metric(
        "Codebase scale",
        f"{metrics.get('total_loc', 0):,} LoC",
        delta=f"{metrics.get('total_files', 0)} files analyzed",
        border=True,
        height="stretch",
    )
    st.metric(
        "Dependency links",
        str(metrics.get("dependency_edges", 0)),
        delta=f"{len(bundle.get('dependency_graph', {}).get('nodes', []))} nodes mapped",
        border=True,
        height="stretch",
    )
    st.metric(
        "Estimated KT saved",
        f"{metrics.get('estimated_kt_hours_saved', 0)} hrs",
        delta="Automated onboarding & docs",
        border=True,
        height="stretch",
    )

# 3. Language Breakdown & Coverage Gap Analysis
col_left, col_right = st.columns(2)
with col_left:
    with st.container(border=True):
        st.markdown("**Technology stack breakdown (Lines of Code)**")
        lang_df = pd.DataFrame([
            {"Language": lang, "Lines": loc, "Files": metrics.get("language_file_counts", {}).get(lang, 0)}
            for lang, loc in sorted(metrics.get("language_loc", {}).items(), key=lambda x: x[1], reverse=True)
        ])
        if not lang_df.empty:
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis"},
                    "dataset": {"source": lang_df},
                    "xAxis": {"type": "category"},
                    "yAxis": {"type": "value", "name": "LoC"},
                    "series": [
                        {
                            "type": "bar",
                            "encode": {"x": "Language", "y": "Lines"},
                            "itemStyle": {"borderRadius": [6, 6, 0, 0]},
                        }
                    ],
                },
                height=260,
                alt="Lines of code breakdown across detected legacy programming languages",
            )

with col_right:
    with st.container(border=True):
        st.markdown("**Onboarding risk hotspots (lowest existing comment coverage)**")
        hotspot_rows = [
            {
                "Module": pf["path"],
                "Language": pf["language"],
                "LoC": pf["loc"],
                "Existing Doc %": pf["existing_doc_ratio_pct"],
                "DB Tables": len(pf.get("tables", [])),
            }
            for pf in bundle.get("files", [])
            if pf["language"] != "Documentation"
        ]
        hotspot_df = pd.DataFrame(hotspot_rows).sort_values(by=["Existing Doc %", "LoC"], ascending=[True, False]).head(8)
        st.dataframe(
            hotspot_df,
            hide_index=True,
            height=260,
            column_config={
                "Existing Doc %": st.column_config.ProgressColumn("Existing Doc %", min_value=0, max_value=100, format="%.1f%%"),
            },
            alt="Prioritized legacy modules with low existing documentation coverage",
        )

# 4. Version Control History
commits = bundle.get("commits") or []
with st.container(border=True):
    st.markdown("**Version control metadata & recent commits**")
    if commits:
        commit_rows = [
            {
                "Commit": c.get("commit"),
                "Date": c.get("date"),
                "Author": c.get("author"),
                "Message": c.get("message"),
                "Files Changed": ", ".join(c.get("files_changed", [])[:4]),
            }
            for c in commits
        ]
        st.dataframe(
            pd.DataFrame(commit_rows),
            hide_index=True,
            alt="Recent version control commit history and modified modules",
        )
    else:
        st.caption(
            "No `.git` history detected (ZIP archives without `.git` do not include commit logs). "
            "Ingest directly via a GitHub Repository URL to populate live commit metadata."
        )
