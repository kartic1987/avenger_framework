"""UI components for BioInsight Studio powered by `shared_ui`."""

import reflex as rx

from shared_ui import (
    assistant_chat_bubble,
    bar_chart_card,
    busy_indicator,
    chat_input_bar,
    chat_scroll_box,
    prompt_chip_button,
    sidebar_divider,
    sidebar_header,
    sidebar_item_row,
    sidebar_nav_item,
    sidebar_profile_footer,
    sidebar_search,
    sidebar_section_label,
    sidebar_shell,
    sidebar_switch_row,
    user_chat_bubble,
)
from .state import (
    BioInsightState,
    GraphNodeRow,
    LinkedStudyRow,
    MatrixRow,
    PaperLibraryRow,
    ResearchFeedbackRow,
    ResearchQAMessage,
    SectionItem,
    UnifiedSearchHit,
)


def render_sidebar() -> rx.Component:
    return sidebar_shell(
        sidebar_header("BioInsight", icon_name="flask-conical"),
        sidebar_search(
            value=BioInsightState.sem_query,
            on_change=BioInsightState.set_sem_query,
            on_submit=lambda _fd: BioInsightState.quick_search_from_sidebar(),
        ),
        rx.box(height="0.25rem"),
        rx.vstack(
            sidebar_nav_item("Literature Library", "home", BioInsightState.is_tab_ingest, lambda: BioInsightState.set_active_tab("ingest")),
            sidebar_nav_item("Extracted Insights", "file-text", BioInsightState.is_tab_insights, lambda: BioInsightState.set_active_tab("insights")),
            sidebar_nav_item("Biomedical Graph", "bar-chart-2", BioInsightState.is_tab_graph, lambda: BioInsightState.set_active_tab("graph")),
            sidebar_nav_item("Search & AI Q&A", "message-square", BioInsightState.is_tab_qa, lambda: BioInsightState.set_active_tab("qa")),
            spacing="1",
            width="100%",
        ),
        sidebar_divider(),
        sidebar_section_label("FAVORITES"),
        rx.vstack(
            sidebar_item_row("Demo Corpus", "star", BioInsightState.load_demo_corpus, icon_color="#f59e0b"),
            sidebar_item_row("AI Literature Chat", "folder", lambda: BioInsightState.open_qa_submode("AI literature assistant"), icon_color="#a855f7"),
            sidebar_item_row("Feedback Log", "folder", lambda: BioInsightState.open_qa_submode("Researcher feedback log"), icon_color="#4ade80"),
            spacing="1",
            width="100%",
        ),
        sidebar_divider(),
        rx.hstack(
            sidebar_section_label("SPACES"),
            rx.spacer(),
            rx.icon(
                rx.cond(BioInsightState.sidebar_spaces_open, "chevron-down", "chevron-right"),
                size=14,
                color="#64748b",
                cursor="pointer",
                on_click=BioInsightState.toggle_spaces_open,
            ),
            width="100%",
            align="center",
            padding_right="0.35rem",
        ),
        rx.cond(
            BioInsightState.sidebar_spaces_open,
            rx.vstack(
                sidebar_switch_row("Internal KB", "layers", "#60a5fa", BioInsightState.include_internal_kb, BioInsightState.toggle_internal_kb),
                sidebar_switch_row("Gemini AI", "sparkles", "#f87171", BioInsightState.use_ai, BioInsightState.toggle_use_ai),
                sidebar_item_row("Ingest PubMed / PDF", "circle-plus", lambda: BioInsightState.set_active_tab("ingest"), icon_color="#cbd5e1", text_color="#94a3b8"),
                spacing="1",
                width="100%",
            ),
        ),
        sidebar_divider(),
        rx.vstack(
            sidebar_item_row("Export PDF Dossier", "file-down", BioInsightState.download_research_pdf, icon_color="#8b5cf6"),
            sidebar_item_row("Semantic Search", "circle-help", lambda: BioInsightState.open_qa_submode("Unified cross-source search"), icon_color="#64748b"),
            spacing="1",
            width="100%",
        ),
        rx.spacer(),
        sidebar_divider(),
        sidebar_profile_footer("Pharma R&D Lead", BioInsightState.db_summary_banner),
    )


def _library_row_fn(row: PaperLibraryRow) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(row.paper_id, color="#1e40af", weight="medium", size="2")),
        rx.table.cell(row.title),
        rx.table.cell(row.source_type),
        rx.table.cell(row.study_type),
        rx.table.cell(row.targets_str),
        rx.table.cell(row.compounds_str),
        rx.table.cell(row.publication_date),
        rx.table.cell(rx.badge(row.license_tier, color_scheme="blue", variant="soft", radius="full", size="1")),
    )


def render_ingest_library_tab() -> rx.Component:
    return rx.vstack(
        rx.text("Ingest & Literature Library", class_name="clean-page-title"),
        rx.text(
            "Ingest scientific articles in PDF or XML from PubMed, bioRxiv, or internal R&D files into shared ChromaDB.",
            size="2",
            color="#64748b",
        ),
        rx.box(
            rx.vstack(
                rx.hstack(
                    rx.button(
                        "PubMed live API",
                        size="1",
                        class_name=rx.cond(BioInsightState.ingest_source == "PubMed live API", "clean-pill-selected", "clean-btn-pill"),
                        on_click=lambda: BioInsightState.set_ingest_source("PubMed live API"),
                    ),
                    rx.button(
                        "bioRxiv preprints API",
                        size="1",
                        class_name=rx.cond(BioInsightState.ingest_source == "bioRxiv preprints API", "clean-pill-selected", "clean-btn-pill"),
                        on_click=lambda: BioInsightState.set_ingest_source("bioRxiv preprints API"),
                    ),
                    rx.button(
                        "Upload PDF / XML / ZIP",
                        size="1",
                        class_name=rx.cond(BioInsightState.ingest_source == "Upload PDF / XML / ZIP", "clean-pill-selected", "clean-btn-pill"),
                        on_click=lambda: BioInsightState.set_ingest_source("Upload PDF / XML / ZIP"),
                    ),
                    rx.spacer(),
                    rx.button(
                        rx.icon("sparkles", size=13),
                        rx.text("Load Demo Corpus"),
                        size="1",
                        class_name="clean-btn-pill",
                        disabled=BioInsightState.ingest_busy,
                        on_click=BioInsightState.load_demo_corpus,
                    ),
                    spacing="2",
                    wrap="wrap",
                    width="100%",
                    align="center",
                ),
                rx.cond(
                    BioInsightState.ingest_source == "PubMed live API",
                    rx.form(
                        rx.hstack(
                            rx.input(
                                placeholder="e.g. KRAS G12C inhibitor NSCLC OR GLP-1 NASH",
                                value=BioInsightState.pm_query,
                                on_change=BioInsightState.set_pm_query,
                                flex="2.6",
                                size="2",
                            ),
                            rx.select(BioInsightState.sort_option_labels, value=BioInsightState.pm_sort, on_change=BioInsightState.set_pm_sort, size="2"),
                            rx.input(value=BioInsightState.pm_max, on_change=BioInsightState.set_pm_max, width="78px", size="2"),
                            rx.button(
                                rx.cond(BioInsightState.ingest_busy, rx.spinner(size="1"), rx.icon("search", size=14)),
                                rx.text("Fetch from PubMed"),
                                type="submit",
                                size="2",
                                class_name="clean-btn-primary",
                                disabled=BioInsightState.ingest_busy,
                            ),
                            width="100%",
                            spacing="2",
                            wrap="wrap",
                        ),
                        on_submit=lambda _fd: BioInsightState.fetch_pubmed(),
                        width="100%",
                    ),
                    rx.cond(
                        BioInsightState.ingest_source == "bioRxiv preprints API",
                        rx.form(
                            rx.hstack(
                                rx.input(
                                    placeholder="e.g. CRISPR, oncology, biomarker, antibody",
                                    value=BioInsightState.bio_query,
                                    on_change=BioInsightState.set_bio_query,
                                    flex="2.2",
                                    size="2",
                                ),
                                rx.select(BioInsightState.sort_option_labels, value=BioInsightState.bio_sort, on_change=BioInsightState.set_bio_sort, size="2"),
                                rx.input(placeholder="Days", value=BioInsightState.bio_days, on_change=BioInsightState.set_bio_days, width="72px", size="2"),
                                rx.input(placeholder="Max", value=BioInsightState.bio_max, on_change=BioInsightState.set_bio_max, width="68px", size="2"),
                                rx.button(
                                    rx.cond(BioInsightState.ingest_busy, rx.spinner(size="1"), rx.icon("flask-conical", size=14)),
                                    rx.text("Fetch bioRxiv"),
                                    type="submit",
                                    size="2",
                                    class_name="clean-btn-primary",
                                    disabled=BioInsightState.ingest_busy,
                                ),
                                width="100%",
                                spacing="2",
                                wrap="wrap",
                                align="center",
                            ),
                            on_submit=lambda _fd: BioInsightState.fetch_biorxiv(),
                            width="100%",
                        ),
                        rx.vstack(
                            rx.upload(
                                rx.vstack(
                                    rx.icon("upload", size=18, color="#1d4ed8"),
                                    rx.text("Drop PDF, PubMed/JATS XML, TXT/MD, or batch ZIP files here", size="2", color="#4b5563"),
                                    spacing="1",
                                    align="center",
                                ),
                                id="bio_paper_upload",
                                accept={".pdf": ["application/pdf"], ".xml": ["application/xml", "text/xml"], ".txt": ["text/plain"], ".md": ["text/markdown"], ".zip": ["application/zip"]},
                                multiple=True,
                                border="1px dashed #cbd5db",
                                padding="1rem",
                                border_radius="10px",
                                width="100%",
                            ),
                            rx.button(
                                rx.cond(BioInsightState.ingest_busy, rx.spinner(size="1"), rx.icon("upload", size=14)),
                                rx.text("Extract & index papers"),
                                size="2",
                                class_name="clean-btn-primary",
                                disabled=BioInsightState.ingest_busy,
                                on_click=BioInsightState.upload_papers(rx.upload_files(upload_id="bio_paper_upload")),
                            ),
                            spacing="2",
                            width="100%",
                        ),
                    ),
                ),
                rx.cond(
                    BioInsightState.ingest_busy,
                    rx.hstack(rx.spinner(size="1"), rx.text(BioInsightState.ingest_status, size="2", color="#1e40af"), spacing="2"),
                ),
                spacing="3",
                width="100%",
            ),
            class_name="clean-panel",
            width="100%",
        ),
        rx.box(
            rx.table.root(
                rx.table.header(
                    rx.table.row(
                        rx.table.column_header_cell("Paper ID"),
                        rx.table.column_header_cell("Title"),
                        rx.table.column_header_cell("Source"),
                        rx.table.column_header_cell("Study Type"),
                        rx.table.column_header_cell("Targets / Biomarkers"),
                        rx.table.column_header_cell("Compounds"),
                        rx.table.column_header_cell("Published"),
                        rx.table.column_header_cell("License"),
                    )
                ),
                rx.table.body(rx.foreach(BioInsightState.library_rows, _library_row_fn)),
                variant="ghost",
                size="2",
                width="100%",
            ),
            class_name="clean-table-wrap",
            width="100%",
        ),
        rx.hstack(
            rx.button(
                rx.cond(BioInsightState.manage_open, rx.text("Hide paper actions"), rx.text("Manage indexed papers")),
                size="1",
                class_name="clean-btn-pill",
                on_click=BioInsightState.toggle_manage_open,
            ),
            rx.cond(
                BioInsightState.manage_open,
                rx.hstack(
                    rx.select(BioInsightState.paper_ids, value=BioInsightState.delete_paper_id, on_change=BioInsightState.set_delete_paper_id, size="2"),
                    rx.button(rx.icon("trash-2", size=14), rx.text("Remove paper"), size="2", class_name="clean-btn-pill", on_click=BioInsightState.remove_selected_paper),
                    spacing="2",
                    align="center",
                ),
            ),
            spacing="3",
            align="center",
        ),
        width="100%",
        spacing="4",
        align="start",
    )


def _matrix_row_fn(row: MatrixRow) -> rx.Component:
    is_sel = BioInsightState.selected_paper_id == row.paper_id
    return rx.table.row(
        rx.table.cell(rx.text(row.paper_id, color="#1e40af", weight="medium", size="2")),
        rx.table.cell(row.study_type),
        rx.table.cell(row.compounds),
        rx.table.cell(row.targets),
        rx.table.cell(row.diseases),
        rx.table.cell(row.cohort),
        rx.table.cell(row.metrics),
        rx.table.cell(row.license_tier),
        on_click=lambda: BioInsightState.select_paper_row(row.paper_id),
        cursor="pointer",
        class_name=rx.cond(is_sel, "clean-row-selected", ""),
    )


def _section_card(sec: SectionItem) -> rx.Component:
    is_exp = BioInsightState.expanded_sections.get(sec.name, False)
    return rx.box(
        rx.vstack(
            rx.text(sec.name, weight="bold", size="2", color="#1e3a8a"),
            rx.markdown(sec.summary_md),
            rx.cond(
                sec.has_more,
                rx.vstack(
                    rx.button(
                        rx.cond(is_exp, rx.text("Hide full section source"), rx.text(sec.chars_label)),
                        size="1",
                        class_name="clean-btn-pill",
                        on_click=lambda: BioInsightState.toggle_section_source(sec.name),
                    ),
                    rx.cond(is_exp, rx.markdown(sec.full_body_md)),
                    spacing="1",
                    align="start",
                    width="100%",
                ),
            ),
            spacing="2",
            align="start",
            width="100%",
        ),
        class_name="clean-soft-box",
        width="100%",
    )


def render_extracted_insights_tab() -> rx.Component:
    p = BioInsightState.active_paper
    return rx.vstack(
        rx.hstack(
            rx.text("Extracted Insights & Sections", class_name="clean-page-title", flex="1"),
            rx.button(rx.icon("file-down", size=14), rx.text("Download PDF"), size="2", class_name="clean-btn-pill", on_click=BioInsightState.download_research_pdf),
            width="100%",
            align="center",
        ),
        rx.box(
            rx.table.root(
                rx.table.header(
                    rx.table.row(
                        rx.table.column_header_cell("Paper ID"),
                        rx.table.column_header_cell("Study Type"),
                        rx.table.column_header_cell("Compounds"),
                        rx.table.column_header_cell("Targets / Biomarkers"),
                        rx.table.column_header_cell("Indications"),
                        rx.table.column_header_cell("Cohort"),
                        rx.table.column_header_cell("Key Metrics"),
                        rx.table.column_header_cell("License"),
                    )
                ),
                rx.table.body(rx.foreach(BioInsightState.matrix_rows, _matrix_row_fn)),
                variant="ghost",
                size="2",
                width="100%",
            ),
            class_name="clean-table-wrap",
            width="100%",
        ),
        rx.box(
            rx.vstack(
                rx.hstack(
                    rx.text(p.title, weight="bold", size="4", color="#1f2937", flex="1"),
                    rx.badge(p.study_type, color_scheme="green", variant="solid", radius="full", size="1"),
                    width="100%",
                    align="center",
                ),
                rx.hstack(
                    rx.badge(f"ID: {p.pmid_or_doi}", color_scheme="blue", variant="soft", radius="full", size="1"),
                    rx.badge(p.source_type, color_scheme="gray", variant="soft", radius="full", size="1"),
                    rx.badge(p.license_tier, color_scheme="amber", variant="soft", radius="full", size="1"),
                    spacing="2",
                    wrap="wrap",
                ),
                rx.text(p.meta_line, size="1", color="#64748b"),
                rx.text("Executive Synthesis", weight="bold", size="2", color="#1e3a8a"),
                rx.text(p.executive_summary, size="2", color="#334155"),
                rx.cond(p.takeaway != "", rx.callout(p.takeaway, icon="info", color_scheme="blue", size="1", width="100%")),
                rx.grid(
                    rx.callout(f'Traceable verbatim evidence: "{p.evidence_quote}"', icon="check", color_scheme="green", size="1"),
                    rx.callout(f"Safety / protocol considerations: {p.safety_notes}", icon="triangle-alert", color_scheme="amber", size="1"),
                    columns=rx.breakpoints(initial="1", md="2"),
                    spacing="2",
                    width="100%",
                ),
                rx.vstack(
                    rx.text("Highlight custom keywords across sections (comma-separated)", size="1", weight="medium", color="#64748b"),
                    rx.input(value=BioInsightState.keyword_input, on_change=BioInsightState.set_keyword_input, width="100%", size="2"),
                    spacing="1",
                    width="100%",
                ),
                rx.text("Segmented Section Summaries", weight="bold", size="2", color="#1e3a8a"),
                rx.vstack(rx.foreach(BioInsightState.section_items, _section_card), spacing="2", width="100%"),
                rx.box(
                    rx.hstack(
                        rx.button(
                            rx.icon("thumbs-up", size=14),
                            size="1",
                            class_name=rx.cond(BioInsightState.fb_choice == 1, "clean-pill-selected", "clean-btn-pill"),
                            on_click=lambda: BioInsightState.set_fb_choice(1),
                        ),
                        rx.button(
                            rx.icon("thumbs-down", size=14),
                            size="1",
                            class_name=rx.cond(BioInsightState.fb_choice == 0, "clean-pill-selected", "clean-btn-pill"),
                            on_click=lambda: BioInsightState.set_fb_choice(0),
                        ),
                        rx.input(
                            placeholder="Note missing metrics, endpoint corrections, or approval...",
                            value=BioInsightState.fb_note,
                            on_change=BioInsightState.set_fb_note,
                            flex="1",
                            size="1",
                        ),
                        rx.button("Save insight feedback", size="1", class_name="clean-btn-primary", on_click=BioInsightState.save_insight_feedback),
                        width="100%",
                        spacing="2",
                        align="center",
                    ),
                    class_name="clean-soft-box",
                    width="100%",
                ),
                spacing="3",
                width="100%",
            ),
            class_name="clean-panel",
            width="100%",
        ),
        width="100%",
        spacing="4",
        align="start",
    )


def _biomed_node_btn(node: GraphNodeRow) -> rx.Component:
    is_sel = BioInsightState.selected_graph_node_id == node.node_id
    return rx.button(
        rx.text(f"{node.name} ({node.category_label})"),
        size="1",
        class_name=rx.cond(is_sel, "clean-pill-selected", "clean-btn-pill"),
        on_click=lambda: BioInsightState.select_graph_node(node.node_id),
    )


def _linked_study_card(st_row: LinkedStudyRow) -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.text(f"{st_row.paper_id} — {st_row.title} ({st_row.study_type})", weight="bold", size="2", color="#1e40af"),
            rx.cond(st_row.evidence_quote != "", rx.text(f'Evidence: "{st_row.evidence_quote}"', size="1", color="#64748b")),
            spacing="1",
            align="start",
        ),
        class_name="clean-soft-box",
        width="100%",
    )


def render_biomed_graph_tab() -> rx.Component:
    return rx.vstack(
        rx.text("Biomedical Graph & Trends", class_name="clean-page-title"),
        rx.box(
            rx.vstack(
                rx.text("Target · Compound · Disease co-occurrence explorer", weight="bold", size="3", color="#0f172a"),
                rx.flex(rx.foreach(BioInsightState.graph_nodes, _biomed_node_btn), wrap="wrap", gap="8px"),
                rx.text(f"Linked studies for {BioInsightState.selected_graph_node_name} ({BioInsightState.linked_studies.length()})", weight="bold", size="2", color="#1e3a8a"),
                rx.vstack(rx.foreach(BioInsightState.linked_studies, _linked_study_card), spacing="2", width="100%"),
                spacing="3",
                width="100%",
            ),
            class_name="clean-panel",
            width="100%",
        ),
        rx.grid(
            bar_chart_card("Distribution by study type", BioInsightState.study_type_chart, "study_type", "papers"),
            bar_chart_card("Top mentioned targets, biomarkers & compounds", BioInsightState.top_entities_chart, "entity", "mentions", fill="#334155"),
            columns=rx.breakpoints(initial="1", md="2"),
            spacing="3",
            width="100%",
        ),
        width="100%",
        spacing="4",
        align="start",
    )


def _bio_qa_msg(msg: ResearchQAMessage) -> rx.Component:
    return rx.cond(
        msg.role == "user",
        user_chat_bubble(msg.content),
        rx.vstack(
            assistant_chat_bubble(msg.content),
            rx.hstack(
                rx.text(msg.citations_caption, size="1", color="#64748b", flex="1"),
                rx.button(rx.icon("thumbs-up", size=13), size="1", variant="ghost", on_click=lambda: BioInsightState.rate_qa_message(msg.question, 1)),
                rx.button(rx.icon("thumbs-down", size=13), size="1", variant="ghost", on_click=lambda: BioInsightState.rate_qa_message(msg.question, 0)),
                width="100%",
                align="center",
            ),
            spacing="1",
            align="start",
            width="100%",
        ),
    )


def _sem_hit_card(hit: UnifiedSearchHit) -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.hstack(
                rx.text(hit.header_line, weight="bold", size="2", color="#1e40af", flex="1"),
                rx.badge(hit.origin, color_scheme="blue", variant="soft", radius="full", size="1"),
                rx.badge(hit.similarity_pct, color_scheme="green", variant="soft", radius="full", size="1"),
                width="100%",
                align="center",
                wrap="wrap",
            ),
            rx.text(hit.meta_line, size="1", color="#64748b"),
            rx.markdown(hit.snippet_md),
            spacing="2",
            width="100%",
        ),
        class_name="clean-panel",
        width="100%",
    )


def _fb_row_fn(fb: ResearchFeedbackRow) -> rx.Component:
    return rx.table.row(
        rx.table.cell(fb.timestamp_utc),
        rx.table.cell(fb.stakeholder_role),
        rx.table.cell(rx.text(fb.target_id, color="#1e40af", weight="medium", size="2")),
        rx.table.cell(fb.rating_label),
        rx.table.cell(fb.comment),
    )


def render_unified_qa_tab() -> rx.Component:
    return rx.vstack(
        rx.text("Unified Search & AI Q&A", class_name="clean-page-title"),
        rx.hstack(
            rx.button(
                "AI literature assistant",
                size="1",
                class_name=rx.cond(BioInsightState.qa_mode == "AI literature assistant", "clean-pill-selected", "clean-btn-pill"),
                on_click=lambda: BioInsightState.set_qa_mode("AI literature assistant"),
            ),
            rx.button(
                "Unified cross-source search",
                size="1",
                class_name=rx.cond(BioInsightState.qa_mode == "Unified cross-source search", "clean-pill-selected", "clean-btn-pill"),
                on_click=lambda: BioInsightState.set_qa_mode("Unified cross-source search"),
            ),
            rx.button(
                "Researcher feedback log",
                size="1",
                class_name=rx.cond(BioInsightState.qa_mode == "Researcher feedback log", "clean-pill-selected", "clean-btn-pill"),
                on_click=lambda: BioInsightState.set_qa_mode("Researcher feedback log"),
            ),
            spacing="2",
            wrap="wrap",
        ),
        rx.cond(
            BioInsightState.qa_mode == "AI literature assistant",
            rx.box(
                rx.vstack(
                    rx.hstack(
                        rx.text("Ask scientific, efficacy, biomarker, or safety questions across literature & internal R&D knowledge.", size="2", color="#64748b", flex="1"),
                        rx.button(rx.icon("trash-2", size=13), rx.text("Clear chat"), size="1", class_name="clean-btn-pill", on_click=BioInsightState.clear_qa_history),
                        width="100%",
                        align="center",
                    ),
                    rx.vstack(
                        prompt_chip_button("Compare efficacy metrics & safety across KRAS studies", lambda: BioInsightState.ask_research_qa("Compare efficacy metrics, cohorts, and safety signals across all oncology / KRAS studies.")),
                        prompt_chip_button("PK / formulation risks for AVX-412 Phase III dosing", lambda: BioInsightState.ask_research_qa("What PK or formulation risks apply to AVX-412 Phase III dosing?")),
                        prompt_chip_button("CRISPR CAR-T tumor regression outcomes", lambda: BioInsightState.ask_research_qa("Summarize CRISPR CAR-T tumor regression outcomes and off-target rates.")),
                        spacing="2",
                        width="100%",
                    ),
                    chat_scroll_box(
                        rx.cond(
                            BioInsightState.qa_messages.length() == 0,
                            rx.text("Ask across PubMed, bioRxiv, uploaded papers & internal KB — grounded answers scroll here.", size="1", color="#64748b"),
                            rx.foreach(BioInsightState.qa_messages, _bio_qa_msg),
                        ),
                        busy_indicator(BioInsightState.qa_busy, "Querying ChromaDB literature & internal KB..."),
                    ),
                    chat_input_bar(
                        placeholder="Ask across PubMed, bioRxiv, uploaded papers & internal KB...",
                        value=BioInsightState.qa_input,
                        on_change=BioInsightState.set_qa_input,
                        on_submit=lambda _fd: BioInsightState.ask_research_qa(""),
                        busy=BioInsightState.qa_busy,
                    ),
                    spacing="3",
                    width="100%",
                ),
                class_name="clean-panel",
                width="100%",
            ),
            rx.cond(
                BioInsightState.qa_mode == "Unified cross-source search",
                rx.vstack(
                    rx.box(
                        rx.hstack(
                            rx.input(
                                rx.input.slot(rx.icon("search", size=15)),
                                placeholder="e.g. CYP3A4 drug-drug interaction, IC50 potency, hepatotoxicity...",
                                value=BioInsightState.sem_query,
                                on_change=BioInsightState.set_sem_query,
                                flex="3",
                                size="2",
                            ),
                            rx.select(BioInsightState.source_filter_options, value=BioInsightState.sem_source, on_change=BioInsightState.set_sem_source, width="200px", size="2"),
                            width="100%",
                            spacing="2",
                            align="center",
                        ),
                        class_name="clean-panel",
                        width="100%",
                    ),
                    rx.cond(
                        BioInsightState.sem_hits.length() == 0,
                        rx.text("Enter any biological target, assay metric, endpoint, or compound name to search semantically.", size="2", color="#64748b"),
                        rx.vstack(
                            rx.text(f"Found {BioInsightState.sem_hits.length} semantic passage(s) in ChromaDB.", size="1", color="#64748b"),
                            rx.foreach(BioInsightState.sem_hits, _sem_hit_card),
                            spacing="2",
                            width="100%",
                        ),
                    ),
                    width="100%",
                    spacing="3",
                ),
                rx.box(
                    rx.table.root(
                        rx.table.header(
                            rx.table.row(
                                rx.table.column_header_cell("Timestamp (UTC)"),
                                rx.table.column_header_cell("Role"),
                                rx.table.column_header_cell("Target"),
                                rx.table.column_header_cell("Rating"),
                                rx.table.column_header_cell("Comment"),
                            )
                        ),
                        rx.table.body(rx.foreach(BioInsightState.feedback_rows, _fb_row_fn)),
                        variant="ghost",
                        size="2",
                        width="100%",
                    ),
                    class_name="clean-table-wrap",
                    width="100%",
                ),
            ),
        ),
        width="100%",
        spacing="4",
        align="start",
    )
