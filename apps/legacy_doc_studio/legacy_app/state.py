"""Reactive Reflex state for Legacy Doc Studio (Multi-Language Codebase Intelligence)."""

import asyncio
import html
from pathlib import Path
import sys
from typing import Any

import pydantic
import reflex as rx

_STUDIO_ROOT = Path(__file__).resolve().parents[1]
if str(_STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(_STUDIO_ROOT))

from src.doc_generator import (
    STAKEHOLDER_ROLES,
    answer_codebase_question,
    build_documentation_bundle,
    search_codebase,
)
from src.exporter import export_json_bundle, export_markdown_bundle, export_pdf_bundle
from src.ingestion import ingest_from_demo_repo, ingest_from_github_url, ingest_from_zip_bytes
from src.storage import list_feedback, list_workspaces, load_workspace, log_studio_event, record_feedback, save_workspace
from src.vector_store import get_vectordb_stats


class WorkspaceOption(pydantic.BaseModel):
    workspace_id: str = ""
    label: str = ""


class HotspotRow(pydantic.BaseModel):
    path: str = ""
    language: str = ""
    loc: int = 0
    doc_pct_str: str = "0.0%"
    db_tables: int = 0


class CommitRow(pydantic.BaseModel):
    commit: str = ""
    date: str = ""
    author: str = ""
    message: str = ""
    files_changed: str = ""


class ModuleRow(pydantic.BaseModel):
    path: str = ""
    name: str = ""
    language: str = ""
    loc: int = 0
    doc_pct_str: str = "0.0%"


class ModuleDetail(pydantic.BaseModel):
    path: str = ""
    name: str = ""
    language: str = ""
    loc: int = 0
    generation_mode: str = "Structural Analyzer"
    summary: str = ""
    stakeholder_note: str = ""
    symbols_count: int = 0
    symbols_text: str = "None"
    tables_count: int = 0
    tables_text: str = "None"
    calls_text: str = "None"
    inbound_text: str = "None"
    outbound_text: str = "None"
    risks: list[str] = []
    modernization_hint: str = ""
    code_preview: str = ""
    code_language: str = "text"
    truncated_notice: str = ""


class GraphNodeItem(pydantic.BaseModel):
    node_id: str = ""
    label: str = ""
    category: str = ""
    loc: int = 0
    degree: int = 0


class EdgeRow(pydantic.BaseModel):
    source: str = ""
    relation: str = ""
    target: str = ""


class SearchHitItem(pydantic.BaseModel):
    path: str = ""
    language: str = ""
    loc: int = 0
    header_meta: str = ""
    summary: str = ""
    symbols_text: str = ""
    snippet: str = ""


class LegacyQAMessage(pydantic.BaseModel):
    role: str = "assistant"
    content: str = ""
    citations_caption: str = ""
    question: str = ""
    feedback_saved: bool = False


class FeedbackRow(pydantic.BaseModel):
    timestamp_utc: str = ""
    stakeholder_role: str = ""
    target_id: str = ""
    rating_label: str = ""
    comment: str = "—"


_LANG_HINT_MAP = {
    "Java": "java",
    "COBOL": "cobol",
    "COBOL Copybook": "cobol",
    "PL/SQL": "sql",
    "Python": "python",
    "JavaScript": "javascript",
    "TypeScript": "typescript",
    "Config/XML": "xml",
    "Documentation": "markdown",
}


class LegacyDocState(rx.State):
    """Reactive state powering Ingestion, Technical Docs, Architecture Graph, and Search/Q&A."""

    # Top-level navigation & governance
    active_tab: str = "ingest"  # "ingest" | "docs" | "arch" | "qa"
    stakeholder_role: str = "Developer"
    confidentiality_mode: bool = True
    use_ai_enrichment: bool = True

    # Workspace tracking
    active_workspace_id: str = ""
    workspace_labels: list[str] = []
    workspace_label_to_id: dict[str, str] = {}
    selected_workspace_label: str = ""

    # Stats & repo metadata
    repo_name: str = ""
    source_type: str = ""
    ai_mode: str = "Structural Analyzer"
    vectordb_summary: str = "ChromaDB (0 repos · 0 chunks)"
    chunks_badge: str = "ChromaDB: 0 chunks"
    secrets_masked_badge: str = "Secrets masked: 0"
    feedback_badge: str = "Feedback: No ratings yet"
    overview_markdown: str = ""

    # KPI cards
    cov_after_str: str = "0%"
    cov_delta_str: str = "+0% vs existing"
    loc_str: str = "0 LoC"
    files_delta_str: str = "0 files analyzed"
    edges_str: str = "0"
    nodes_delta_str: str = "0 nodes mapped"
    kt_saved_str: str = "0 hrs"

    # Ingestion controls
    ingest_mode: str = "GitHub repository URL"
    gh_url: str = ""
    max_files_gh: str = "150"
    max_files_zip: str = "200"
    ingest_busy: bool = False
    ingest_status_msg: str = ""

    # Overview tables & charts (Recharts requires list[dict[str, Any]])
    lang_chart_data: list[dict[str, Any]] = []
    hotspot_rows: list[HotspotRow] = []
    commit_rows: list[CommitRow] = []

    # Technical Docs explorer
    all_languages: list[str] = []
    selected_languages: list[str] = []
    module_rows: list[ModuleRow] = []
    selected_module_path: str = ""
    active_module_detail: ModuleDetail = ModuleDetail()
    show_source_code: bool = False
    fb_thumbs_choice: int = 1
    fb_note_input: str = ""

    # Architecture & dependency graph
    graph_nodes: list[GraphNodeItem] = []
    node_coupling_chart: list[dict[str, Any]] = []
    selected_graph_node: str = ""
    impact_summary: str = ""
    impact_inbound: list[str] = []
    impact_outbound: list[str] = []
    edge_rows: list[EdgeRow] = []
    diagram_view: str = "System component architecture"
    arch_mermaid: str = ""
    seq_mermaid: str = ""
    show_mermaid_source: bool = False

    # Search, Q&A & feedback
    sidebar_spaces_open: bool = True
    qa_submode: str = "AI codebase assistant"
    qa_input: str = ""
    qa_busy: bool = False
    qa_histories: dict[str, list[dict[str, Any]]] = {}
    search_query: str = ""
    search_lang: str = "All"
    search_hits: list[SearchHitItem] = []
    feedback_rows: list[FeedbackRow] = []

    # Backend-private workspace bundle cache
    _bundle_cache: dict[str, Any] = {}

    @rx.var
    def is_tab_ingest(self) -> bool:
        return self.active_tab == "ingest"

    @rx.var
    def is_tab_docs(self) -> bool:
        return self.active_tab == "docs"

    @rx.var
    def is_tab_arch(self) -> bool:
        return self.active_tab == "arch"

    @rx.var
    def is_tab_qa(self) -> bool:
        return self.active_tab == "qa"

    @rx.var
    def role_options(self) -> list[str]:
        return list(STAKEHOLDER_ROLES)

    @rx.var
    def search_lang_options(self) -> list[str]:
        return ["All"] + list(self.all_languages)

    @rx.var
    def qa_messages(self) -> list[LegacyQAMessage]:
        raw = self.qa_histories.get(self.active_workspace_id, [])
        return [
            LegacyQAMessage(
                role=str(m.get("role") or "assistant"),
                content=str(m.get("content") or ""),
                citations_caption=str(m.get("citations_caption") or ""),
                question=str(m.get("question") or ""),
                feedback_saved=bool(m.get("feedback_saved", False)),
            )
            for m in raw
        ]

    @rx.var
    def active_mermaid_code(self) -> str:
        return self.arch_mermaid if self.diagram_view == "System component architecture" else self.seq_mermaid

    @rx.var
    def mermaid_iframe_srcdoc(self) -> str:
        code = self.arch_mermaid if self.diagram_view == "System component architecture" else self.seq_mermaid
        escaped = html.escape(code or "graph TD\n  A[No diagram]")
        return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<style>
  body {{
    margin: 0;
    padding: 12px;
    background: #ffffff;
    font-family: Inter, system-ui, sans-serif;
    display: flex;
    justify-content: center;
  }}
  .mermaid {{
    width: 100%;
    text-align: center;
  }}
</style>
</head>
<body>
<div class="mermaid">{escaped}</div>
<script type="module">
  import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
  mermaid.initialize({{
    startOnLoad: true,
    theme: 'base',
    themeVariables: {{
      primaryColor: '#eef4ff',
      primaryTextColor: '#1e3a8a',
      primaryBorderColor: '#2563eb',
      lineColor: '#475569',
      secondaryColor: '#f1f5f9',
      tertiaryColor: '#dbe3ee'
    }}
  }});
</script>
</body>
</html>"""

    def _get_bundle(self) -> dict[str, Any] | None:
        wid = self.active_workspace_id
        if wid and self._bundle_cache.get("workspace_id") == wid:
            return self._bundle_cache
        if wid:
            loaded = load_workspace(wid)
            if loaded is not None:
                self._bundle_cache = loaded
                return loaded
        return None

    def _refresh_workspaces_meta(self) -> None:
        ws_list = list_workspaces()
        labels: list[str] = []
        mapping: dict[str, str] = {}
        cur_label = ""
        for w in ws_list:
            wid = str(w.get("workspace_id") or "")
            lbl = f"{w.get('repo_name', wid)} ({w.get('source_type', '')}) [{wid[:6]}]"
            labels.append(lbl)
            mapping[lbl] = wid
            if wid == self.active_workspace_id:
                cur_label = lbl
        self.workspace_labels = labels
        self.workspace_label_to_id = mapping
        self.selected_workspace_label = cur_label or (labels[0] if labels else "")

    def _sync_from_bundle(self, bundle: dict[str, Any]) -> None:
        self._bundle_cache = bundle
        wid = str(bundle.get("workspace_id") or "")
        self.active_workspace_id = wid
        self.repo_name = str(bundle.get("repo_name") or "")
        self.source_type = str(bundle.get("source_type") or "Repository")
        self.ai_mode = str(bundle.get("ai_mode") or "Structural Analyzer")
        self.overview_markdown = str(bundle.get("overview_markdown") or "")

        m = bundle.get("metrics", {})
        vdb = get_vectordb_stats()
        self.vectordb_summary = (
            f"ChromaDB ({vdb['workspace_count']} repos · {m.get('vectordb_chunks', vdb['chunk_count'])} chunks)"
        )
        self.chunks_badge = f"ChromaDB: {m.get('vectordb_chunks', 0)} chunks ({m.get('embedding_backend', 'local-hash-384')})"
        self.secrets_masked_badge = f"Secrets masked: {m.get('redacted_secrets_count', 0)}"

        before_cov = float(m.get("before_doc_coverage_pct", 0.0))
        after_cov = float(m.get("after_doc_coverage_pct", 0.0))
        cov_gain = round(after_cov - before_cov, 1)
        self.cov_after_str = f"{after_cov}%"
        self.cov_delta_str = f"+{cov_gain}% vs existing ({before_cov}%)"
        self.loc_str = f"{int(m.get('total_loc', 0)):,} LoC"
        self.files_delta_str = f"{int(m.get('total_files', 0))} files analyzed"

        dep_graph = bundle.get("dependency_graph", {})
        nodes = dep_graph.get("nodes", [])
        edges = dep_graph.get("edges", [])
        self.edges_str = str(m.get("dependency_edges", len(edges)))
        self.nodes_delta_str = f"{len(nodes)} nodes mapped"
        self.kt_saved_str = f"{m.get('estimated_kt_hours_saved', 0)} hrs"

        # Language LoC Bar Chart
        self.lang_chart_data = [
            {"language": lang, "loc": int(loc)}
            for lang, loc in sorted((m.get("language_loc") or {}).items(), key=lambda x: x[1], reverse=True)
        ]

        files = bundle.get("files", [])
        code_files = [pf for pf in files if pf.get("language") != "Documentation"]
        code_files.sort(key=lambda pf: (float(pf.get("existing_doc_ratio_pct", 0.0)), -int(pf.get("loc", 0))))
        self.hotspot_rows = [
            HotspotRow(
                path=str(pf.get("path") or ""),
                language=str(pf.get("language") or ""),
                loc=int(pf.get("loc") or 0),
                doc_pct_str=f"{float(pf.get('existing_doc_ratio_pct') or 0.0):.1f}%",
                db_tables=len(pf.get("tables") or []),
            )
            for pf in code_files[:8]
        ]

        commits = bundle.get("commits") or []
        self.commit_rows = [
            CommitRow(
                commit=str(c.get("commit") or ""),
                date=str(c.get("date") or ""),
                author=str(c.get("author") or ""),
                message=str(c.get("message") or ""),
                files_changed=", ".join((c.get("files_changed") or [])[:4]),
            )
            for c in commits
        ]

        langs = sorted({str(f.get("language") or "") for f in files if f.get("language")})
        self.all_languages = langs
        self.selected_languages = list(langs)
        self._rebuild_module_rows(bundle)

        # Graph & diagrams
        node_items: list[GraphNodeItem] = []
        coupling_bars: list[dict[str, Any]] = []
        for n in nodes:
            nid = str(n.get("id") or "")
            deg = sum(1 for e in edges if e.get("source") == nid or e.get("target") == nid)
            node_items.append(
                GraphNodeItem(
                    node_id=nid,
                    label=str(n.get("label") or nid),
                    category=str(n.get("category") or "Other"),
                    loc=int(n.get("loc") or 0),
                    degree=deg,
                )
            )
            coupling_bars.append({"module": str(n.get("label") or nid)[:18], "connections": deg, "loc": int(n.get("loc") or 0)})
        coupling_bars.sort(key=lambda x: x["connections"], reverse=True)
        self.graph_nodes = node_items
        self.node_coupling_chart = coupling_bars[:12]
        self.edge_rows = [
            EdgeRow(
                source=str(e.get("source") or ""),
                relation=str(e.get("relation") or "").replace("_", " "),
                target=str(e.get("target") or ""),
            )
            for e in edges
        ]
        if node_items:
            self._select_node_details(bundle, node_items[0].node_id)
        else:
            self.selected_graph_node = ""
            self.impact_summary = ""
            self.impact_inbound = []
            self.impact_outbound = []

        diagrams = bundle.get("diagrams", {})
        self.arch_mermaid = str(diagrams.get("architecture_mermaid") or "")
        self.seq_mermaid = str(diagrams.get("sequence_mermaid") or "")

        self._refresh_feedback_state(wid)
        self._refresh_workspaces_meta()

    def _rebuild_module_rows(self, bundle: dict[str, Any]) -> None:
        files = bundle.get("files", [])
        allowed = set(self.selected_languages)
        filtered = [f for f in files if not allowed or f.get("language") in allowed]
        self.module_rows = [
            ModuleRow(
                path=str(pf.get("path") or ""),
                name=str(pf.get("name") or ""),
                language=str(pf.get("language") or ""),
                loc=int(pf.get("loc") or 0),
                doc_pct_str=f"{float(pf.get('existing_doc_ratio_pct') or 0.0):.1f}%",
            )
            for pf in filtered
        ]
        if filtered:
            paths = [pf["path"] for pf in filtered]
            target_path = self.selected_module_path if self.selected_module_path in paths else paths[0]
            self._select_module_internal(bundle, target_path)
        else:
            self.selected_module_path = ""
            self.active_module_detail = ModuleDetail()

    def _select_module_internal(self, bundle: dict[str, Any], path: str) -> None:
        self.selected_module_path = path
        files = bundle.get("files", [])
        pf = next((f for f in files if f.get("path") == path), None)
        if not pf:
            self.active_module_detail = ModuleDetail()
            return
        doc = (bundle.get("module_docs") or {}).get(path, {})
        edges = (bundle.get("dependency_graph") or {}).get("edges", [])
        inbound = [e["source"] for e in edges if e.get("target") == path]
        outbound = [f"{e['target']} ({e['relation']})" for e in edges if e.get("source") == path]

        methods = pf.get("methods") or []
        tables = pf.get("tables") or []
        calls = (pf.get("calls") or []) + (pf.get("copybooks") or [])
        preview_lines = (pf.get("redacted_text") or "").splitlines()[:250]
        raw_preview = pf.get("redacted_text") if self.confidentiality_mode else (pf.get("raw_text") or pf.get("redacted_text") or "")
        preview_lines = str(raw_preview).splitlines()[:250]
        loc = int(pf.get("loc") or 0)
        lang = str(pf.get("language") or "")

        self.active_module_detail = ModuleDetail(
            path=path,
            name=str(pf.get("name") or path),
            language=lang,
            loc=loc,
            generation_mode=str(doc.get("generation_mode") or "Structural Analyzer"),
            summary=str(doc.get("summary") or ""),
            stakeholder_note=str((doc.get("stakeholder_notes") or {}).get(self.stakeholder_role, "")),
            symbols_count=len(methods),
            symbols_text=", ".join(methods[:8]) or "None",
            tables_count=len(tables),
            tables_text=", ".join(tables[:8]) or "None",
            calls_text=", ".join(calls[:8]) or "None",
            inbound_text=", ".join(inbound) or "None",
            outbound_text=", ".join(outbound) or "None",
            risks=list(doc.get("risks") or []),
            modernization_hint=str(doc.get("modernization_hint") or ""),
            code_preview="\n".join(preview_lines),
            code_language=_LANG_HINT_MAP.get(lang, "text"),
            truncated_notice=f"Showing first 250 of {loc} lines." if loc > 250 else "",
        )

    def _select_node_details(self, bundle: dict[str, Any], node_id: str) -> None:
        self.selected_graph_node = node_id
        dep_graph = bundle.get("dependency_graph", {})
        edges = dep_graph.get("edges", [])
        mod_docs = bundle.get("module_docs", {})
        self.impact_summary = str((mod_docs.get(node_id) or {}).get("summary") or "Database / external target node.")
        self.impact_inbound = [f"{e['source']} ({e['relation']})" for e in edges if e.get("target") == node_id]
        self.impact_outbound = [f"{e['target']} ({e['relation']})" for e in edges if e.get("source") == node_id]

    def _refresh_feedback_state(self, ws_id: str) -> None:
        items = list_feedback(workspace_id=ws_id) if ws_id else []
        if items:
            pos_rate = round((sum(1 for f in items if int(f.get("rating", 0)) > 0) / len(items)) * 100.0, 0)
            self.feedback_badge = f"Feedback: {pos_rate:.0f}% ({len(items)} reviews)"
        else:
            self.feedback_badge = "Feedback: No ratings yet"
        self.feedback_rows = [
            FeedbackRow(
                timestamp_utc=str(f.get("timestamp_utc") or ""),
                stakeholder_role=str(f.get("stakeholder_role") or ""),
                target_id=str(f.get("target_id") or ""),
                rating_label="Helpful" if int(f.get("rating", 0)) > 0 else "Needs Work",
                comment=str(f.get("comment") or "—"),
            )
            for f in items
        ]

    @rx.event
    def init_app(self) -> None:
        if self.active_workspace_id and self._bundle_cache.get("workspace_id") == self.active_workspace_id:
            return
        saved = list_workspaces()
        if saved:
            self._sync_from_bundle(saved[0])
        else:
            demo_ingested = ingest_from_demo_repo()
            demo_bundle = build_documentation_bundle(demo_ingested, use_ai=False)
            saved_demo = save_workspace(demo_bundle)
            self._sync_from_bundle(saved_demo)

    @rx.event
    def set_active_tab(self, tab: str) -> None:
        if tab in ("ingest", "docs", "arch", "qa"):
            self.active_tab = tab

    @rx.event
    def toggle_spaces_open(self) -> None:
        self.sidebar_spaces_open = not self.sidebar_spaces_open

    @rx.event
    def open_qa_submode(self, submode: str) -> None:
        self.active_tab = "qa"
        self.qa_submode = submode

    @rx.event
    def quick_search_from_sidebar(self) -> None:
        self.active_tab = "qa"
        self.qa_submode = "Symbol & line search"
        self._run_code_search()

    @rx.event
    def set_stakeholder_role(self, role: str) -> None:
        if role in STAKEHOLDER_ROLES:
            self.stakeholder_role = role
            b = self._get_bundle()
            if b and self.selected_module_path:
                self._select_module_internal(b, self.selected_module_path)

    @rx.event
    def select_workspace_by_label(self, label: str) -> None:
        wid = self.workspace_label_to_id.get(label)
        if wid and wid != self.active_workspace_id:
            loaded = load_workspace(wid)
            if loaded is not None:
                self._sync_from_bundle(loaded)
                log_studio_event("WORKSPACE_SWITCHED", self.stakeholder_role, wid)

    @rx.event
    def toggle_confidentiality(self, val: bool) -> None:
        self.confidentiality_mode = bool(val)
        b = self._get_bundle()
        if b and self.selected_module_path:
            self._select_module_internal(b, self.selected_module_path)

    @rx.event
    def toggle_ai_enrichment(self, val: bool) -> None:
        self.use_ai_enrichment = bool(val)

    @rx.event
    def set_ingest_mode(self, mode: str) -> None:
        self.ingest_mode = mode

    @rx.event
    def set_gh_url(self, val: str) -> None:
        self.gh_url = val

    @rx.event
    def set_max_files_gh(self, val: str) -> None:
        self.max_files_gh = val

    @rx.event
    def set_max_files_zip(self, val: str) -> None:
        self.max_files_zip = val

    @rx.event
    async def ingest_github(self):
        url = (self.gh_url or "").strip()
        if not url:
            yield rx.toast.error("Please enter a public HTTPS GitHub repository URL.")
            return
        try:
            mf = max(10, min(500, int(self.max_files_gh or 150)))
        except ValueError:
            yield rx.toast.error("Max source files must be a number between 10 and 500.")
            return

        self.ingest_busy = True
        self.ingest_status_msg = "Cloning & parsing GitHub repository..."
        yield
        try:
            ingested = await asyncio.to_thread(ingest_from_github_url, url, mf)
            bundle = await asyncio.to_thread(build_documentation_bundle, ingested, self.use_ai_enrichment)
            saved = await asyncio.to_thread(save_workspace, bundle)
            log_studio_event("REPO_INGESTED_GITHUB", self.stakeholder_role, saved["repo_name"], details={"files": saved["metrics"]["total_files"]})
            self._sync_from_bundle(saved)
            yield rx.toast.success(f"Documented {saved['repo_name']}!")
        except Exception as exc:
            yield rx.toast.error(f"GitHub ingestion failed: {exc}")
        finally:
            self.ingest_busy = False
            self.ingest_status_msg = ""

    @rx.event
    async def ingest_zip_upload(self, files: list[rx.UploadFile]):
        if not files:
            yield rx.toast.warning("Select a .zip archive before ingesting.")
            return
        try:
            mf = max(10, min(500, int(self.max_files_zip or 200)))
        except ValueError:
            mf = 200

        self.ingest_busy = True
        self.ingest_status_msg = "Extracting ZIP & building AI documentation..."
        yield
        try:
            uf = files[0]
            raw_bytes = await uf.read()
            ingested = await asyncio.to_thread(ingest_from_zip_bytes, raw_bytes, uf.filename or "repo.zip", mf)
            bundle = await asyncio.to_thread(build_documentation_bundle, ingested, self.use_ai_enrichment)
            saved = await asyncio.to_thread(save_workspace, bundle)
            log_studio_event("REPO_INGESTED_ZIP", self.stakeholder_role, uf.filename or "repo.zip", details={"files": saved["metrics"]["total_files"]})
            self._sync_from_bundle(saved)
            yield rx.toast.success(f"Documented {saved['repo_name']}!")
        except Exception as exc:
            yield rx.toast.error(f"ZIP ingestion failed: {exc}")
        finally:
            self.ingest_busy = False
            self.ingest_status_msg = ""

    @rx.event
    async def ingest_demo(self):
        self.ingest_busy = True
        self.ingest_status_msg = "Analyzing multi-language banking settlement demo..."
        yield
        try:
            ingested = await asyncio.to_thread(ingest_from_demo_repo)
            bundle = await asyncio.to_thread(build_documentation_bundle, ingested, self.use_ai_enrichment)
            saved = await asyncio.to_thread(save_workspace, bundle)
            log_studio_event("REPO_INGESTED_DEMO", self.stakeholder_role, saved["repo_name"])
            self._sync_from_bundle(saved)
            yield rx.toast.success("Demo documentation ready!")
        finally:
            self.ingest_busy = False
            self.ingest_status_msg = ""

    def _repo_slug(self) -> str:
        return Path(self.repo_name or "repo").name.replace(" ", "_")

    @rx.event
    def download_markdown(self):
        b = self._get_bundle()
        if not b:
            return
        md = export_markdown_bundle(b, stakeholder_role=self.stakeholder_role)
        role_slug = self.stakeholder_role.lower().replace(" ", "_")
        return rx.download(data=md, filename=f"{self._repo_slug()}_{role_slug}_docs.md", mime_type="text/markdown")

    @rx.event
    def download_pdf(self):
        b = self._get_bundle()
        if not b:
            return
        pdf_bytes = export_pdf_bundle(b, stakeholder_role=self.stakeholder_role)
        role_slug = self.stakeholder_role.lower().replace(" ", "_")
        return rx.download(data=pdf_bytes, filename=f"{self._repo_slug()}_{role_slug}_docs.pdf", mime_type="application/pdf")

    @rx.event
    def download_json(self):
        b = self._get_bundle()
        if not b:
            return
        js = export_json_bundle(b)
        return rx.download(data=js, filename=f"{self._repo_slug()}_bundle.json", mime_type="application/json")

    @rx.event
    def toggle_doc_language(self, lang: str) -> None:
        cur = list(self.selected_languages)
        if lang in cur:
            if len(cur) > 1:
                cur.remove(lang)
        else:
            cur.append(lang)
        self.selected_languages = cur
        b = self._get_bundle()
        if b:
            self._rebuild_module_rows(b)

    @rx.event
    def select_module(self, path: str) -> None:
        b = self._get_bundle()
        if b:
            self._select_module_internal(b, path)

    @rx.event
    def toggle_source_code(self) -> None:
        self.show_source_code = not self.show_source_code

    @rx.event
    def set_fb_thumbs_choice(self, val: int) -> None:
        self.fb_thumbs_choice = int(val)

    @rx.event
    def set_fb_note_input(self, val: str) -> None:
        self.fb_note_input = val

    @rx.event
    def submit_module_feedback(self):
        wid = self.active_workspace_id
        path = self.selected_module_path
        if not wid or not path:
            return
        record_feedback(
            workspace_id=wid,
            target_id=path,
            rating=self.fb_thumbs_choice,
            comment=self.fb_note_input,
            stakeholder_role=self.stakeholder_role,
        )
        log_studio_event("DOC_FEEDBACK", self.stakeholder_role, path, details={"rating": self.fb_thumbs_choice})
        self.fb_note_input = ""
        self._refresh_feedback_state(wid)
        return rx.toast.success("Feedback recorded for documentation quality tracking.")

    @rx.event
    def select_graph_node(self, node_id: str) -> None:
        b = self._get_bundle()
        if b:
            self._select_node_details(b, node_id)

    @rx.event
    def set_diagram_view(self, view: str) -> None:
        self.diagram_view = view

    @rx.event
    def toggle_mermaid_source(self) -> None:
        self.show_mermaid_source = not self.show_mermaid_source

    @rx.event
    def set_qa_submode(self, mode: str) -> None:
        self.qa_submode = mode

    @rx.event
    def set_qa_input(self, val: str) -> None:
        self.qa_input = val

    @rx.event
    def clear_qa_chat(self) -> None:
        hist = dict(self.qa_histories)
        hist[self.active_workspace_id] = []
        self.qa_histories = hist

    @rx.event
    async def ask_codebase_qa(self, prompt_text: str = ""):
        wid = self.active_workspace_id
        q = (prompt_text or self.qa_input or "").strip()
        b = self._get_bundle()
        if not wid or not b or not q or self.qa_busy:
            return
        self.qa_input = ""
        self.qa_busy = True
        hist = dict(self.qa_histories)
        msgs = list(hist.get(wid, []))
        msgs.append({"role": "user", "content": q, "citations_caption": "", "question": q})
        hist[wid] = msgs
        self.qa_histories = hist
        yield

        try:
            res = await asyncio.to_thread(
                answer_codebase_question,
                b,
                q,
                self.stakeholder_role,
                self.use_ai_enrichment,
            )
            cites = res.get("citations") or []
            cite_str = f"Sources: {', '.join(cites)} · Engine: {res.get('mode', '')}" if cites else f"Engine: {res.get('mode', '')}"
            hist = dict(self.qa_histories)
            msgs = list(hist.get(wid, []))
            msgs.append(
                {
                    "role": "assistant",
                    "content": str(res.get("answer") or ""),
                    "citations_caption": cite_str,
                    "question": q,
                    "feedback_saved": False,
                }
            )
            hist[wid] = msgs
            self.qa_histories = hist
            log_studio_event("QA_ASKED", self.stakeholder_role, wid, details={"question": q[:80]})
        finally:
            self.qa_busy = False

    @rx.event
    def rate_qa_answer(self, question: str, rating: int):
        wid = self.active_workspace_id
        if not wid:
            return
        record_feedback(
            workspace_id=wid,
            target_id=f"QA:{question[:60]}",
            rating=int(rating),
            stakeholder_role=self.stakeholder_role,
        )
        self._refresh_feedback_state(wid)
        return rx.toast.success("QA feedback recorded!")

    @rx.event
    def set_search_query(self, val: str) -> None:
        self.search_query = val
        self._run_code_search()

    @rx.event
    def set_search_lang(self, lang: str) -> None:
        self.search_lang = lang
        self._run_code_search()

    def _run_code_search(self) -> None:
        b = self._get_bundle()
        q = (self.search_query or "").strip()
        if not b or not q:
            self.search_hits = []
            return
        hits = search_codebase(b, q, language_filter=self.search_lang)
        out: list[SearchHitItem] = []
        for h in hits:
            sem_txt = f" · Semantic match: {h['semantic_similarity']}%" if h.get("semantic_similarity") else ""
            range_txt = f" · Range: {h['matched_range']}" if h.get("matched_range") else ""
            lines = h.get("matched_lines") or []
            snippet = "\n".join(f"L{ln}: {txt}" for ln, txt in lines)
            out.append(
                SearchHitItem(
                    path=str(h.get("path") or ""),
                    language=str(h.get("language") or ""),
                    loc=int(h.get("loc") or 0),
                    header_meta=f"{h.get('path')} · {h.get('language')} · {h.get('loc')} LoC{sem_txt}{range_txt}",
                    summary=str(h.get("summary") or ""),
                    symbols_text=", ".join(h.get("symbols") or []),
                    snippet=snippet,
                )
            )
        self.search_hits = out
