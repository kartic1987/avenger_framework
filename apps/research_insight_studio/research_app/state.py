"""Reactive Reflex state for BioInsight Studio (Life Sciences Research Extractor)."""

import asyncio
from collections import Counter
from pathlib import Path
import re
import sys
from typing import Any

import pydantic
import reflex as rx

_STUDIO_ROOT = Path(__file__).resolve().parents[1]
if str(_STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(_STUDIO_ROOT))

from src.exporter import export_research_pdf
from src.ingestion import (
    SORT_OPTIONS,
    ingest_demo_literature,
    ingest_from_biorxiv_query,
    ingest_from_pubmed_query,
    ingest_uploaded_files_or_zip,
)
from src.insight_engine import (
    answer_research_question,
    build_biomed_graph,
    enrich_paper_insights,
    highlight_keywords_markdown,
)
from src.vector_store import (
    delete_paper,
    get_research_db_stats,
    list_papers,
    list_research_feedback,
    log_research_event,
    query_literature_and_internal_kb,
    record_research_feedback,
    save_paper_collection,
)


class _UploadedMemFile:
    """Adapter exposing .name and .getvalue() for ingest_uploaded_files_or_zip."""

    def __init__(self, name: str, data: bytes):
        self.name = name
        self._data = data

    def getvalue(self) -> bytes:
        return self._data


class PaperLibraryRow(pydantic.BaseModel):
    paper_id: str = ""
    title: str = ""
    source_type: str = ""
    study_type: str = ""
    targets_str: str = "—"
    compounds_str: str = "—"
    publication_date: str = ""
    license_tier: str = ""


class MatrixRow(pydantic.BaseModel):
    paper_id: str = ""
    study_type: str = ""
    compounds: str = "—"
    targets: str = "—"
    diseases: str = "—"
    cohort: str = ""
    metrics: str = "—"
    license_tier: str = ""


class SectionItem(pydantic.BaseModel):
    idx: int = 0
    name: str = ""
    summary_md: str = ""
    full_body_md: str = ""
    has_more: bool = False
    chars_label: str = ""


class ActivePaperDetail(pydantic.BaseModel):
    paper_id: str = ""
    title: str = ""
    study_type: str = "Study"
    pmid_or_doi: str = ""
    source_type: str = ""
    license_tier: str = ""
    meta_line: str = ""
    executive_summary: str = ""
    takeaway: str = ""
    evidence_quote: str = ""
    safety_notes: str = ""
    default_keywords: str = ""


class GraphNodeRow(pydantic.BaseModel):
    node_id: str = ""
    name: str = ""
    category_label: str = ""


class LinkedStudyRow(pydantic.BaseModel):
    paper_id: str = ""
    title: str = ""
    study_type: str = ""
    evidence_quote: str = ""


class ResearchQAMessage(pydantic.BaseModel):
    role: str = "assistant"
    content: str = ""
    citations_caption: str = ""
    question: str = ""


class UnifiedSearchHit(pydantic.BaseModel):
    header_line: str = ""
    origin: str = ""
    similarity_pct: str = ""
    meta_line: str = ""
    snippet_md: str = ""


class ResearchFeedbackRow(pydantic.BaseModel):
    timestamp_utc: str = ""
    stakeholder_role: str = ""
    target_id: str = ""
    rating_label: str = ""
    comment: str = "—"


def _clean_md_highlights(text: str, kws: list[str]) -> str:
    """Convert legacy background-color highlight directives into standard crisp bold markdown for Reflex."""
    raw = highlight_keywords_markdown(text, kws)
    return re.sub(r":yellow-background\[(.*?)\]", r"\1", raw)


class BioInsightState(rx.State):
    """Unified reactive state for Literature Ingestion, Insights, Graph, and AI Q&A."""

    # Navigation & Governance
    active_tab: str = "ingest"  # "ingest" | "insights" | "graph" | "qa"
    use_ai: bool = True
    include_internal_kb: bool = True

    # ChromaDB stats & paper inventory
    paper_count: int = 0
    section_count: int = 0
    internal_kb_count: int = 0
    paper_ids: list[str] = []
    library_rows: list[PaperLibraryRow] = []
    matrix_rows: list[MatrixRow] = []
    source_filter_options: list[str] = ["All"]

    # Ingestion controls
    ingest_source: str = "PubMed live API"
    pm_query: str = ""
    pm_sort: str = "Relevance"
    pm_max: str = "4"

    bio_query: str = ""
    bio_sort: str = "Relevance"
    bio_days: str = "30"
    bio_max: str = "4"

    ingest_busy: bool = False
    ingest_status: str = ""
    manage_open: bool = False
    delete_paper_id: str = ""

    # Paper insights explorer
    selected_paper_id: str = ""
    active_paper: ActivePaperDetail = ActivePaperDetail()
    keyword_input: str = ""
    section_items: list[SectionItem] = []
    expanded_sections: dict[str, bool] = {}
    fb_choice: int = 1
    fb_note: str = ""

    # Biomedical knowledge graph & trends (Recharts requires list[dict[str, Any]])
    graph_nodes: list[GraphNodeRow] = []
    selected_graph_node_id: str = ""
    selected_graph_node_name: str = ""
    linked_studies: list[LinkedStudyRow] = []
    study_type_chart: list[dict[str, Any]] = []
    top_entities_chart: list[dict[str, Any]] = []

    # Unified Q&A, semantic search & feedback log
    sidebar_spaces_open: bool = True
    qa_mode: str = "AI literature assistant"
    qa_input: str = ""
    qa_busy: bool = False
    qa_messages: list[ResearchQAMessage] = []
    sem_query: str = ""
    sem_source: str = "All"
    sem_hits: list[UnifiedSearchHit] = []
    feedback_rows: list[ResearchFeedbackRow] = []

    @rx.var
    def is_tab_ingest(self) -> bool:
        return self.active_tab == "ingest"

    @rx.var
    def is_tab_insights(self) -> bool:
        return self.active_tab == "insights"

    @rx.var
    def is_tab_graph(self) -> bool:
        return self.active_tab == "graph"

    @rx.var
    def is_tab_qa(self) -> bool:
        return self.active_tab == "qa"

    @rx.var
    def sort_option_labels(self) -> list[str]:
        return list(SORT_OPTIONS.keys())

    @rx.var
    def db_summary_banner(self) -> str:
        return f"ChromaDB: {self.paper_count} paper(s) · {self.section_count} section vector(s) · {self.internal_kb_count} internal KB chunk(s)"

    def _refresh_all(self, select_pid: str = "") -> None:
        papers = list_papers()
        stats = get_research_db_stats()
        self.paper_count = int(stats.get("papers", len(papers)))
        self.section_count = int(stats.get("sections", 0))
        self.internal_kb_count = int(stats.get("internal_kb_chunks", 0))

        pids: list[str] = []
        lib_rows: list[PaperLibraryRow] = []
        mat_rows: list[MatrixRow] = []
        srcs = sorted({str(p.get("source_type") or "") for p in papers if p.get("source_type")})
        self.source_filter_options = ["All"] + srcs

        for p in papers:
            pid = str(p.get("paper_id") or "")
            pids.append(pid)
            exp = p.get("experimental") or {}
            targs = exp.get("targets_biomarkers") or []
            comps = exp.get("compounds") or []
            dis = exp.get("diseases") or []
            mets = exp.get("key_metrics") or []
            lib_rows.append(
                PaperLibraryRow(
                    paper_id=pid,
                    title=str(p.get("title") or ""),
                    source_type=str(p.get("source_type") or ""),
                    study_type=str(exp.get("study_type") or ""),
                    targets_str=", ".join(targs[:4]) or "—",
                    compounds_str=", ".join(comps[:3]) or "—",
                    publication_date=str(p.get("publication_date") or ""),
                    license_tier=str(p.get("license_tier") or ""),
                )
            )
            mat_rows.append(
                MatrixRow(
                    paper_id=pid,
                    study_type=str(exp.get("study_type") or ""),
                    compounds=", ".join(comps) or "—",
                    targets=", ".join(targs) or "—",
                    diseases=", ".join(dis) or "—",
                    cohort=str(exp.get("cohort_sample_size") or ""),
                    metrics=", ".join(mets[:4]) or "—",
                    license_tier=str(p.get("license_tier") or ""),
                )
            )

        self.paper_ids = pids
        self.library_rows = lib_rows
        self.matrix_rows = mat_rows
        if pids and (not self.delete_paper_id or self.delete_paper_id not in pids):
            self.delete_paper_id = pids[0]

        if pids:
            target_pid = select_pid if select_pid in pids else (self.selected_paper_id if self.selected_paper_id in pids else pids[0])
            self._load_paper_detail(papers, target_pid)
        else:
            self.selected_paper_id = ""
            self.active_paper = ActivePaperDetail()
            self.section_items = []

        # Graph & Trends
        graph = build_biomed_graph(papers)
        g_nodes = graph.get("nodes", [])
        g_cats = graph.get("categories", [])
        node_rows: list[GraphNodeRow] = []
        for n in g_nodes:
            cat_idx = int(n.get("category", 0))
            cat_lbl = g_cats[cat_idx] if 0 <= cat_idx < len(g_cats) else "Entity"
            node_rows.append(
                GraphNodeRow(
                    node_id=str(n.get("id") or ""),
                    name=str(n.get("name") or ""),
                    category_label=cat_lbl,
                )
            )
        self.graph_nodes = node_rows
        if node_rows:
            cur_gn = self.selected_graph_node_id if any(r.node_id == self.selected_graph_node_id for r in node_rows) else node_rows[0].node_id
            self._select_graph_node_internal(papers, node_rows, cur_gn)
        else:
            self.selected_graph_node_id = ""
            self.selected_graph_node_name = ""
            self.linked_studies = []

        st_counts = Counter((p.get("experimental") or {}).get("study_type", "Article") for p in papers)
        self.study_type_chart = [{"study_type": k, "papers": int(v)} for k, v in st_counts.items()]

        ent_counts: Counter[str] = Counter()
        for p in papers:
            exp = p.get("experimental") or {}
            for item in set((exp.get("targets_biomarkers") or []) + (exp.get("compounds") or [])):
                ent_counts[item] += 1
        self.top_entities_chart = [{"entity": k, "mentions": int(v)} for k, v in ent_counts.most_common(10)]

        self._refresh_feedback()

    def _load_paper_detail(self, papers: list[dict[str, Any]], paper_id: str) -> None:
        p = next((x for x in papers if x.get("paper_id") == paper_id), None)
        if not p:
            return
        self.selected_paper_id = paper_id
        exp = p.get("experimental") or {}
        insights = p.get("ai_insights") or {}
        default_kws = list(
            dict.fromkeys((exp.get("compounds") or []) + (exp.get("targets_biomarkers") or []) + (exp.get("diseases") or []))
        )[:10]
        if not self.keyword_input:
            self.keyword_input = ", ".join(default_kws)

        self.active_paper = ActivePaperDetail(
            paper_id=paper_id,
            title=str(p.get("title") or ""),
            study_type=str(exp.get("study_type") or "Study"),
            pmid_or_doi=str(p.get("pmid_or_doi") or ""),
            source_type=str(p.get("source_type") or ""),
            license_tier=str(p.get("license_tier") or ""),
            meta_line=f"Authors: {p.get('authors')} · Journal: {p.get('journal')} · Date: {p.get('publication_date')}",
            executive_summary=str(insights.get("executive_summary") or ""),
            takeaway=str((insights.get("stakeholder_takeaways") or {}).get("Principal Investigator", "")),
            evidence_quote=str(exp.get("evidence_quote") or "No quantitative quote extracted."),
            safety_notes=str(exp.get("safety_notes") or "No safety notes."),
            default_keywords=", ".join(default_kws),
        )
        self._rebuild_sections_with_highlights(p)

    def _rebuild_sections_with_highlights(self, paper: dict[str, Any]) -> None:
        kws = [k.strip() for k in (self.keyword_input or "").split(",") if k.strip()]
        sections = paper.get("sections") or {}
        sec_summaries = (paper.get("ai_insights") or {}).get("section_summaries") or {}
        items: list[SectionItem] = []
        for idx, (sec_name, sec_body) in enumerate(sections.items()):
            sum_txt = sec_summaries.get(sec_name) or sec_body[:500]
            has_more = len(sec_body.strip()) > len(sum_txt.strip()) + 40
            items.append(
                SectionItem(
                    idx=idx,
                    name=str(sec_name),
                    summary_md=_clean_md_highlights(sum_txt, kws),
                    full_body_md=_clean_md_highlights(sec_body, kws),
                    has_more=has_more,
                    chars_label=f"View full section source ({len(sec_body):,} chars)",
                )
            )
        self.section_items = items

    def _select_graph_node_internal(self, papers: list[dict[str, Any]], node_rows: list[GraphNodeRow], node_id: str) -> None:
        self.selected_graph_node_id = node_id
        match_row = next((r for r in node_rows if r.node_id == node_id), None)
        nname = match_row.name if match_row else node_id
        self.selected_graph_node_name = nname
        matched = [
            p
            for p in papers
            if f"PAPER:{p['paper_id']}" == node_id
            or nname.lower() in [c.lower() for c in (p.get("experimental") or {}).get("compounds", [])]
            or nname.lower() in [t.lower() for t in (p.get("experimental") or {}).get("targets_biomarkers", [])]
            or nname.lower() in [d.lower() for d in (p.get("experimental") or {}).get("diseases", [])]
        ]
        self.linked_studies = [
            LinkedStudyRow(
                paper_id=str(mp.get("paper_id") or ""),
                title=str(mp.get("title") or ""),
                study_type=str((mp.get("experimental") or {}).get("study_type") or ""),
                evidence_quote=str((mp.get("experimental") or {}).get("evidence_quote") or ""),
            )
            for mp in matched
        ]

    def _refresh_feedback(self) -> None:
        items = list_research_feedback()
        self.feedback_rows = [
            ResearchFeedbackRow(
                timestamp_utc=str(f.get("timestamp_utc") or ""),
                stakeholder_role=str(f.get("stakeholder_role") or ""),
                target_id=str(f.get("target_id") or ""),
                rating_label="Accurate / Helpful" if int(f.get("rating", 0)) > 0 else "Needs Review",
                comment=str(f.get("comment") or "—"),
            )
            for f in items
        ]

    @rx.event
    def init_app(self) -> None:
        if not list_papers():
            demo_raw = ingest_demo_literature()
            enriched = [enrich_paper_insights(p, use_ai=False) for p in demo_raw]
            save_paper_collection(enriched, collection_label="Pharma R&D Demo Corpus")
        self._refresh_all()

    @rx.event
    def set_active_tab(self, tab: str) -> None:
        if tab in ("ingest", "insights", "graph", "qa"):
            self.active_tab = tab

    @rx.event
    def toggle_spaces_open(self) -> None:
        self.sidebar_spaces_open = not self.sidebar_spaces_open

    @rx.event
    def open_qa_submode(self, mode: str) -> None:
        self.active_tab = "qa"
        self.qa_mode = mode

    @rx.event
    def quick_search_from_sidebar(self) -> None:
        self.active_tab = "qa"
        self.qa_mode = "Unified cross-source search"
        self._run_unified_search()

    @rx.event
    def toggle_use_ai(self, val: bool) -> None:
        self.use_ai = bool(val)

    @rx.event
    def toggle_internal_kb(self, val: bool) -> None:
        self.include_internal_kb = bool(val)

    @rx.event
    def set_ingest_source(self, src: str) -> None:
        self.ingest_source = src

    @rx.event
    def set_pm_query(self, val: str) -> None:
        self.pm_query = val

    @rx.event
    def set_pm_sort(self, val: str) -> None:
        self.pm_sort = val

    @rx.event
    def set_pm_max(self, val: str) -> None:
        self.pm_max = val

    @rx.event
    def set_bio_query(self, val: str) -> None:
        self.bio_query = val

    @rx.event
    def set_bio_sort(self, val: str) -> None:
        self.bio_sort = val

    @rx.event
    def set_bio_days(self, val: str) -> None:
        self.bio_days = val

    @rx.event
    def set_bio_max(self, val: str) -> None:
        self.bio_max = val

    async def _finalize_raw_papers(self, raw_papers: list[dict[str, Any]], source_label: str, action_name: str):
        enriched = []
        total = len(raw_papers)
        for idx, paper in enumerate(raw_papers, start=1):
            self.ingest_status = f"Extracting sections & insights ({idx}/{total}): {paper['paper_id']}..."
            yield
            ep = await asyncio.to_thread(enrich_paper_insights, paper, self.use_ai)
            enriched.append(ep)
        self.ingest_status = "Indexing semantic sections into ChromaDB..."
        yield
        res = await asyncio.to_thread(save_paper_collection, enriched, source_label)
        log_research_event(action_name, "Research Team", source_label, details=res)
        self._refresh_all(select_pid=enriched[0]["paper_id"] if enriched else "")
        yield rx.toast.success(f"Indexed {res['papers_saved']} paper(s) ({res['sections_indexed']} section vectors)!")

    @rx.event
    async def fetch_pubmed(self):
        q = (self.pm_query or "").strip()
        if not q:
            yield rx.toast.error("Enter a PubMed search query first.")
            return
        try:
            max_r = max(1, min(15, int(self.pm_max or 4)))
        except ValueError:
            max_r = 4
        self.ingest_busy = True
        self.ingest_status = "Querying NCBI PubMed E-utilities..."
        yield
        try:
            raw = await asyncio.to_thread(ingest_from_pubmed_query, q, max_r, SORT_OPTIONS.get(self.pm_sort, "relevance"))
            async for ev in self._finalize_raw_papers(raw, f"PubMed: {q}", "INGEST_PUBMED"):
                yield ev
        except Exception as exc:
            yield rx.toast.error(f"PubMed fetch failed: {exc}")
        finally:
            self.ingest_busy = False
            self.ingest_status = ""

    @rx.event
    async def fetch_biorxiv(self):
        q = (self.bio_query or "").strip()
        try:
            days = max(7, min(90, int(self.bio_days or 30)))
            max_r = max(1, min(12, int(self.bio_max or 4)))
        except ValueError:
            days, max_r = 30, 4
        self.ingest_busy = True
        self.ingest_status = "Querying bioRxiv API..."
        yield
        try:
            raw = await asyncio.to_thread(ingest_from_biorxiv_query, q, max_r, days, SORT_OPTIONS.get(self.bio_sort, "relevance"))
            async for ev in self._finalize_raw_papers(raw, f"bioRxiv: {q}", "INGEST_BIORXIV"):
                yield ev
        except Exception as exc:
            yield rx.toast.error(f"bioRxiv fetch failed: {exc}")
        finally:
            self.ingest_busy = False
            self.ingest_status = ""

    @rx.event
    async def upload_papers(self, files: list[rx.UploadFile]):
        if not files:
            yield rx.toast.warning("Select one or more PDF, XML, TXT, MD, or ZIP files.")
            return
        self.ingest_busy = True
        self.ingest_status = "Parsing uploaded articles..."
        yield
        try:
            wrapped = []
            for uf in files:
                data = await uf.read()
                wrapped.append(_UploadedMemFile(uf.filename or "paper.pdf", data))
            raw = await asyncio.to_thread(ingest_uploaded_files_or_zip, wrapped)
            async for ev in self._finalize_raw_papers(raw, f"Upload ({len(wrapped)} file(s))", "INGEST_UPLOAD"):
                yield ev
        except Exception as exc:
            yield rx.toast.error(f"Upload parsing failed: {exc}")
        finally:
            self.ingest_busy = False
            self.ingest_status = ""

    @rx.event
    async def load_demo_corpus(self):
        self.ingest_busy = True
        self.ingest_status = "Loading synthetic pharmaceutical R&D literature corpus..."
        yield
        try:
            raw = await asyncio.to_thread(ingest_demo_literature)
            async for ev in self._finalize_raw_papers(raw, "Pharma R&D Demo Corpus", "INGEST_DEMO"):
                yield ev
        finally:
            self.ingest_busy = False
            self.ingest_status = ""

    @rx.event
    def toggle_manage_open(self) -> None:
        self.manage_open = not self.manage_open

    @rx.event
    def set_delete_paper_id(self, pid: str) -> None:
        self.delete_paper_id = pid

    @rx.event
    def remove_selected_paper(self):
        if not self.delete_paper_id:
            return
        delete_paper(self.delete_paper_id)
        log_research_event("PAPER_REMOVED", "Research Team", self.delete_paper_id)
        self._refresh_all()
        return rx.toast.info("Removed paper from ChromaDB library.")

    @rx.event
    def download_research_pdf(self):
        papers = list_papers()
        if not papers:
            return
        pdf_bytes = export_research_pdf(papers, stakeholder_role="Research Team")
        return rx.download(data=pdf_bytes, filename="research_insights_dossier.pdf", mime_type="application/pdf")

    @rx.event
    def select_paper_row(self, paper_id: str) -> None:
        self.keyword_input = ""
        self.expanded_sections = {}
        papers = list_papers()
        self._load_paper_detail(papers, paper_id)

    @rx.event
    def set_keyword_input(self, val: str) -> None:
        self.keyword_input = val
        papers = list_papers()
        p = next((x for x in papers if x.get("paper_id") == self.selected_paper_id), None)
        if p:
            self._rebuild_sections_with_highlights(p)

    @rx.event
    def toggle_section_source(self, sec_name: str) -> None:
        cur = dict(self.expanded_sections)
        cur[sec_name] = not cur.get(sec_name, False)
        self.expanded_sections = cur

    @rx.event
    def set_fb_choice(self, val: int) -> None:
        self.fb_choice = int(val)

    @rx.event
    def set_fb_note(self, val: str) -> None:
        self.fb_note = val

    @rx.event
    def save_insight_feedback(self):
        pid = self.selected_paper_id
        if not pid:
            return
        record_research_feedback(
            target_id=pid,
            rating=self.fb_choice,
            comment=self.fb_note,
            stakeholder_role="Research Team",
        )
        log_research_event("INSIGHT_FEEDBACK", "Research Team", pid)
        self.fb_note = ""
        self._refresh_feedback()
        return rx.toast.success("Researcher feedback saved to ChromaDB.")

    @rx.event
    def select_graph_node(self, node_id: str) -> None:
        papers = list_papers()
        self._select_graph_node_internal(papers, self.graph_nodes, node_id)

    @rx.event
    def set_qa_mode(self, mode: str) -> None:
        self.qa_mode = mode

    @rx.event
    def set_qa_input(self, val: str) -> None:
        self.qa_input = val

    @rx.event
    def clear_qa_history(self) -> None:
        self.qa_messages = []

    @rx.event
    async def ask_research_qa(self, prompt_text: str = ""):
        q = (prompt_text or self.qa_input or "").strip()
        if not q or self.qa_busy:
            return
        self.qa_input = ""
        self.qa_busy = True
        msgs = list(self.qa_messages)
        msgs.append(ResearchQAMessage(role="user", content=q, question=q))
        self.qa_messages = msgs
        yield

        try:
            papers = list_papers()
            res = await asyncio.to_thread(
                answer_research_question,
                q,
                papers,
                "Research Team",
                self.use_ai,
                self.include_internal_kb,
            )
            cites = res.get("citations") or []
            cite_str = ", ".join(f"{c['paper_id']} ({c['section']})" for c in cites)
            cap = f"Traceable sources: {cite_str} · Engine: {res.get('mode', '')}" if cites else f"Engine: {res.get('mode', '')}"
            msgs = list(self.qa_messages)
            msgs.append(
                ResearchQAMessage(
                    role="assistant",
                    content=str(res.get("answer") or ""),
                    citations_caption=cap,
                    question=q,
                )
            )
            self.qa_messages = msgs
            log_research_event("RESEARCH_QA", "Research Team", q[:80])
        finally:
            self.qa_busy = False

    @rx.event
    def rate_qa_message(self, question: str, rating: int):
        record_research_feedback(
            target_id=f"QA:{question[:60]}",
            rating=int(rating),
            stakeholder_role="Research Team",
        )
        self._refresh_feedback()
        return rx.toast.success("QA feedback recorded!")

    @rx.event
    def set_sem_query(self, val: str) -> None:
        self.sem_query = val
        self._run_unified_search()

    @rx.event
    def set_sem_source(self, val: str) -> None:
        self.sem_source = val
        self._run_unified_search()

    def _run_unified_search(self) -> None:
        q = (self.sem_query or "").strip()
        if not q:
            self.sem_hits = []
            return
        hits = query_literature_and_internal_kb(
            query=q,
            top_k=8,
            source_filter=self.sem_source,
            include_internal_rag=self.include_internal_kb,
        )
        kws = [w for w in q.split() if len(w) >= 2]
        out: list[UnifiedSearchHit] = []
        for h in hits:
            sim_pct = f"{round(float(h.get('similarity', 0.0)) * 100.0, 1)}% match"
            out.append(
                UnifiedSearchHit(
                    header_line=f"{h['paper_id']} · {h['title']} · {h['section']}",
                    origin=str(h.get("origin") or ""),
                    similarity_pct=sim_pct,
                    meta_line=f"Source: {h.get('source_type')} | Compliance: {h.get('license_tier')}",
                    snippet_md=_clean_md_highlights(str(h.get("text") or "")[:900], kws),
                )
            )
        self.sem_hits = out
