"""UI components for Legacy Doc Studio powered by `shared_ui`."""

import reflex as rx

from shared_ui import (
    assistant_chat_bubble,
    bar_chart_card,
    busy_indicator,
    chat_input_bar,
    chat_scroll_box,
    metric_card,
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
    CommitRow,
    EdgeRow,
    FeedbackRow,
    GraphNodeItem,
    HotspotRow,
    LegacyDocState,
    LegacyQAMessage,
    ModuleRow,
    SearchHitItem,
)


def render_sidebar() -> rx.Component:
    return sidebar_shell(
        sidebar_header("Legacy Doc", icon_name="layers"),
        sidebar_search(
            value=LegacyDocState.search_query,
            on_change=LegacyDocState.set_search_query,
            on_submit=lambda _fd: LegacyDocState.quick_search_from_sidebar(),
        ),
        rx.box(height="0.25rem"),
        rx.vstack(
            sidebar_nav_item("Overview", "home", LegacyDocState.is_tab_ingest, lambda: LegacyDocState.set_active_tab("ingest")),
            sidebar_nav_item("Technical Docs", "file-text", LegacyDocState.is_tab_docs, lambda: LegacyDocState.set_active_tab("docs")),
            sidebar_nav_item("Architecture", "bar-chart-2", LegacyDocState.is_tab_arch, lambda: LegacyDocState.set_active_tab("arch")),
            sidebar_nav_item("Search & AI Q&A", "message-square", LegacyDocState.is_tab_qa, lambda: LegacyDocState.set_active_tab("qa")),
            spacing="1",
            width="100%",
        ),
        sidebar_divider(),
        sidebar_section_label("FAVORITES"),
        rx.vstack(
            sidebar_item_row("Demo Repository", "star", LegacyDocState.ingest_demo, icon_color="#f59e0b"),
            sidebar_item_row("AI Assistant", "folder", lambda: LegacyDocState.open_qa_submode("AI codebase assistant"), icon_color="#a855f7"),
            sidebar_item_row("Feedback Log", "folder", lambda: LegacyDocState.open_qa_submode("Stakeholder feedback log"), icon_color="#4ade80"),
            spacing="1",
            width="100%",
        ),
        sidebar_divider(),
        rx.hstack(
            sidebar_section_label("SPACES"),
            rx.spacer(),
            rx.icon(
                rx.cond(LegacyDocState.sidebar_spaces_open, "chevron-down", "chevron-right"),
                size=14,
                color="#64748b",
                cursor="pointer",
                on_click=LegacyDocState.toggle_spaces_open,
            ),
            width="100%",
            align="center",
            padding_right="0.35rem",
        ),
        rx.cond(
            LegacyDocState.sidebar_spaces_open,
            rx.vstack(
                rx.cond(
                    LegacyDocState.workspace_labels.length() > 0,
                    rx.select(
                        LegacyDocState.workspace_labels,
                        value=LegacyDocState.selected_workspace_label,
                        on_change=LegacyDocState.select_workspace_by_label,
                        size="1",
                        width="100%",
                    ),
                ),
                sidebar_switch_row("Confidentiality", "shield", "#60a5fa", LegacyDocState.confidentiality_mode, LegacyDocState.toggle_confidentiality),
                sidebar_switch_row("Gemini AI", "sparkles", "#f87171", LegacyDocState.use_ai_enrichment, LegacyDocState.toggle_ai_enrichment),
                sidebar_item_row("Add repository", "circle-plus", lambda: LegacyDocState.set_active_tab("ingest"), icon_color="#cbd5e1", text_color="#94a3b8"),
                spacing="1",
                width="100%",
            ),
        ),
        sidebar_divider(),
        rx.vstack(
            sidebar_item_row("Export PDF Report", "file-down", LegacyDocState.download_pdf, icon_color="#8b5cf6"),
            sidebar_item_row("Download Markdown", "circle-help", LegacyDocState.download_markdown, icon_color="#64748b"),
            spacing="1",
            width="100%",
        ),
        rx.spacer(),
        sidebar_divider(),
        sidebar_profile_footer(
            LegacyDocState.stakeholder_role,
            LegacyDocState.repo_name,
            popover_content=rx.vstack(
                rx.text("Stakeholder View", size="2", weight="bold", color="#0f172a"),
                rx.select(
                    LegacyDocState.role_options,
                    value=LegacyDocState.stakeholder_role,
                    on_change=LegacyDocState.set_stakeholder_role,
                    size="2",
                    width="100%",
                ),
                rx.text(f"{LegacyDocState.vectordb_summary} · {LegacyDocState.secrets_masked_badge}", size="1", color="#64748b"),
                width="230px",
                spacing="2",
            ),
        ),
    )


def _metric_card(label: str, value: rx.Var[str], delta: rx.Var[str]) -> rx.Component:
    return metric_card(label, value, delta)


def _hotspot_row_fn(row: HotspotRow) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(row.path, color="#1e40af", weight="medium", size="2")),
        rx.table.cell(row.language),
        rx.table.cell(row.loc),
        rx.table.cell(rx.badge(row.doc_pct_str, color_scheme="amber", variant="soft", radius="full", size="1")),
        rx.table.cell(row.db_tables),
    )


def _commit_row_fn(row: CommitRow) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(row.commit, color="#1e40af", weight="medium", size="2")),
        rx.table.cell(row.date),
        rx.table.cell(row.author),
        rx.table.cell(row.message),
        rx.table.cell(row.files_changed),
    )


def render_ingest_overview_tab() -> rx.Component:
    return rx.vstack(
        rx.text("Ingest & Overview", class_name="clean-page-title"),
        rx.text(
            "Ingest legacy Java, COBOL, PL/SQL, or polyglot repositories from GitHub URLs or ZIP archives to generate diagrams and role-based technical documentation.",
            size="2",
            color="#64748b",
        ),
        rx.box(
            rx.vstack(
                rx.hstack(
                    rx.button(
                        "GitHub repository URL",
                        size="1",
                        class_name=rx.cond(LegacyDocState.ingest_mode == "GitHub repository URL", "clean-pill-selected", "clean-btn-pill"),
                        on_click=lambda: LegacyDocState.set_ingest_mode("GitHub repository URL"),
                    ),
                    rx.button(
                        "Upload codebase (.zip)",
                        size="1",
                        class_name=rx.cond(LegacyDocState.ingest_mode == "Upload codebase (.zip)", "clean-pill-selected", "clean-btn-pill"),
                        on_click=lambda: LegacyDocState.set_ingest_mode("Upload codebase (.zip)"),
                    ),
                    rx.button(
                        "Multi-language demo repo",
                        size="1",
                        class_name=rx.cond(LegacyDocState.ingest_mode == "Multi-language demo repo", "clean-pill-selected", "clean-btn-pill"),
                        on_click=lambda: LegacyDocState.set_ingest_mode("Multi-language demo repo"),
                    ),
                    spacing="2",
                    wrap="wrap",
                ),
                rx.cond(
                    LegacyDocState.ingest_mode == "GitHub repository URL",
                    rx.form(
                        rx.hstack(
                            rx.input(
                                placeholder="https://github.com/owner/repository (supports /tree/branch/subdir)",
                                value=LegacyDocState.gh_url,
                                on_change=LegacyDocState.set_gh_url,
                                flex="3",
                                size="2",
                            ),
                            rx.input(placeholder="Max files", value=LegacyDocState.max_files_gh, on_change=LegacyDocState.set_max_files_gh, width="100px", size="2"),
                            rx.button(
                                rx.cond(LegacyDocState.ingest_busy, rx.spinner(size="1"), rx.icon("cloud-download", size=14)),
                                rx.text("Ingest from GitHub"),
                                type="submit",
                                size="2",
                                class_name="clean-btn-primary",
                                disabled=LegacyDocState.ingest_busy,
                            ),
                            width="100%",
                            spacing="2",
                            wrap="wrap",
                            align="center",
                        ),
                        on_submit=lambda _fd: LegacyDocState.ingest_github(),
                        width="100%",
                    ),
                    rx.cond(
                        LegacyDocState.ingest_mode == "Upload codebase (.zip)",
                        rx.vstack(
                            rx.hstack(
                                rx.upload(
                                    rx.vstack(
                                        rx.icon("upload", size=18, color="#1d4ed8"),
                                        rx.text("Drop repository .zip archive here or click to browse", size="2", color="#4b5563"),
                                        spacing="1",
                                        align="center",
                                    ),
                                    id="legacy_zip_upload",
                                    accept={".zip": ["application/zip"]},
                                    multiple=False,
                                    border="1px dashed #cbd5db",
                                    padding="1rem",
                                    border_radius="10px",
                                    flex="3",
                                ),
                                rx.vstack(
                                    rx.text("Max files", size="1", color="#64748b"),
                                    rx.input(value=LegacyDocState.max_files_zip, on_change=LegacyDocState.set_max_files_zip, width="100px", size="2"),
                                    spacing="1",
                                ),
                                width="100%",
                                spacing="3",
                                align="center",
                            ),
                            rx.button(
                                rx.cond(LegacyDocState.ingest_busy, rx.spinner(size="1"), rx.icon("folder-archive", size=14)),
                                rx.text("Ingest ZIP archive"),
                                size="2",
                                class_name="clean-btn-primary",
                                disabled=LegacyDocState.ingest_busy,
                                on_click=LegacyDocState.ingest_zip_upload(rx.upload_files(upload_id="legacy_zip_upload")),
                            ),
                            spacing="2",
                            width="100%",
                        ),
                        rx.vstack(
                            rx.text(
                                "Loads the synthetic enterprise banking settlement codebase (Java services, COBOL programs + copybooks, Oracle PL/SQL, partial legacy docs, and commit history).",
                                size="2",
                                color="#4b5563",
                            ),
                            rx.button(
                                rx.cond(LegacyDocState.ingest_busy, rx.spinner(size="1"), rx.icon("play", size=14)),
                                rx.text("Analyze demo repository"),
                                size="2",
                                class_name="clean-btn-primary",
                                disabled=LegacyDocState.ingest_busy,
                                on_click=LegacyDocState.ingest_demo,
                            ),
                            spacing="2",
                            align="start",
                            width="100%",
                        ),
                    ),
                ),
                rx.cond(
                    LegacyDocState.ingest_busy,
                    rx.hstack(rx.spinner(size="1"), rx.text(LegacyDocState.ingest_status_msg, size="2", color="#1e40af"), spacing="2"),
                ),
                spacing="3",
                width="100%",
            ),
            class_name="clean-panel",
            width="100%",
        ),
        rx.box(
            rx.vstack(
                rx.hstack(
                    rx.text(f"Repository: {LegacyDocState.repo_name}", weight="bold", size="3", color="#0f172a"),
                    rx.spacer(),
                    rx.badge(LegacyDocState.source_type, color_scheme="blue", variant="soft", radius="full", size="1"),
                    rx.badge(LegacyDocState.ai_mode, color_scheme="gray", variant="soft", radius="full", size="1"),
                    rx.badge(LegacyDocState.chunks_badge, color_scheme="blue", variant="soft", radius="full", size="1"),
                    rx.badge(LegacyDocState.feedback_badge, color_scheme="green", variant="soft", radius="full", size="1"),
                    width="100%",
                    align="center",
                    wrap="wrap",
                    spacing="2",
                ),
                rx.hstack(
                    rx.button(rx.icon("file-text", size=14), rx.text("Download Markdown"), size="1", class_name="clean-btn-pill", on_click=LegacyDocState.download_markdown),
                    rx.button(rx.icon("file-down", size=14), rx.text("Download PDF"), size="1", class_name="clean-btn-pill", on_click=LegacyDocState.download_pdf),
                    spacing="2",
                ),
                rx.markdown(LegacyDocState.overview_markdown),
                spacing="2",
                width="100%",
            ),
            class_name="clean-panel",
            width="100%",
        ),
        rx.grid(
            _metric_card("Documentation coverage", LegacyDocState.cov_after_str, LegacyDocState.cov_delta_str),
            _metric_card("Codebase scale", LegacyDocState.loc_str, LegacyDocState.files_delta_str),
            _metric_card("Dependency links", LegacyDocState.edges_str, LegacyDocState.nodes_delta_str),
            _metric_card("Estimated KT saved", LegacyDocState.kt_saved_str, "Automated onboarding & docs"),
            columns=rx.breakpoints(initial="1", sm="2", md="4"),
            spacing="3",
            width="100%",
        ),
        rx.grid(
            bar_chart_card("Technology stack breakdown (Lines of Code)", LegacyDocState.lang_chart_data, "language", "loc"),
            rx.box(
                rx.vstack(
                    rx.text("Onboarding risk hotspots", weight="bold", size="3", color="#0f172a"),
                    rx.box(
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("Module"),
                                    rx.table.column_header_cell("Language"),
                                    rx.table.column_header_cell("LoC"),
                                    rx.table.column_header_cell("Doc %"),
                                    rx.table.column_header_cell("Tables"),
                                )
                            ),
                            rx.table.body(rx.foreach(LegacyDocState.hotspot_rows, _hotspot_row_fn)),
                            variant="ghost",
                            size="1",
                            width="100%",
                        ),
                        class_name="clean-table-wrap",
                        width="100%",
                    ),
                    spacing="2",
                    width="100%",
                ),
                class_name="clean-panel",
            ),
            columns=rx.breakpoints(initial="1", md="2"),
            spacing="3",
            width="100%",
        ),
        rx.box(
            rx.vstack(
                rx.text("Version control metadata & recent commits", weight="bold", size="3", color="#0f172a"),
                rx.cond(
                    LegacyDocState.commit_rows.length() == 0,
                    rx.text("No .git history detected (ingest via a GitHub URL for live commit history).", size="2", color="#64748b"),
                    rx.box(
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("Commit"),
                                    rx.table.column_header_cell("Date"),
                                    rx.table.column_header_cell("Author"),
                                    rx.table.column_header_cell("Message"),
                                    rx.table.column_header_cell("Files Changed"),
                                )
                            ),
                            rx.table.body(rx.foreach(LegacyDocState.commit_rows, _commit_row_fn)),
                            variant="ghost",
                            size="2",
                            width="100%",
                        ),
                        class_name="clean-table-wrap",
                        width="100%",
                    ),
                ),
                spacing="2",
                width="100%",
            ),
            class_name="clean-panel",
            width="100%",
        ),
        width="100%",
        spacing="4",
        align="start",
    )


def _lang_filter_pill(lang: str) -> rx.Component:
    is_sel = LegacyDocState.selected_languages.contains(lang)
    return rx.button(
        lang,
        size="1",
        class_name=rx.cond(is_sel, "clean-pill-selected", "clean-btn-pill"),
        on_click=lambda: LegacyDocState.toggle_doc_language(lang),
    )


def _module_row_fn(mod: ModuleRow) -> rx.Component:
    is_sel = LegacyDocState.selected_module_path == mod.path
    return rx.table.row(
        rx.table.cell(rx.text(mod.path, color="#1e40af", weight="medium", size="2")),
        rx.table.cell(mod.language),
        rx.table.cell(mod.loc),
        rx.table.cell(mod.doc_pct_str),
        on_click=lambda: LegacyDocState.select_module(mod.path),
        cursor="pointer",
        class_name=rx.cond(is_sel, "clean-row-selected", ""),
    )


def _risk_bullet(risk_txt: str) -> rx.Component:
    return rx.text(f"• {risk_txt}", size="2", color="#374151")


def render_technical_docs_tab() -> rx.Component:
    d = LegacyDocState.active_module_detail
    return rx.vstack(
        rx.hstack(
            rx.text("Technical Docs & Export", class_name="clean-page-title", flex="1"),
            rx.hstack(
                rx.button(rx.icon("file-text", size=14), rx.text("Markdown"), size="2", class_name="clean-btn-pill", on_click=LegacyDocState.download_markdown),
                rx.button(rx.icon("file-down", size=14), rx.text("PDF"), size="2", class_name="clean-btn-primary", on_click=LegacyDocState.download_pdf),
                rx.button(rx.icon("braces", size=14), rx.text("JSON"), size="2", class_name="clean-btn-pill", on_click=LegacyDocState.download_json),
                spacing="2",
            ),
            width="100%",
            align="center",
            wrap="wrap",
        ),
        rx.hstack(
            rx.text("Filter by language:", size="2", weight="medium", color="#374151"),
            rx.flex(rx.foreach(LegacyDocState.all_languages, _lang_filter_pill), wrap="wrap", gap="8px"),
            align="center",
            spacing="2",
            width="100%",
        ),
        rx.box(
            rx.box(
                rx.scroll_area(
                    rx.table.root(
                        rx.table.header(
                            rx.table.row(
                                rx.table.column_header_cell("Path"),
                                rx.table.column_header_cell("Lang"),
                                rx.table.column_header_cell("LoC"),
                                rx.table.column_header_cell("Doc %"),
                            )
                        ),
                        rx.table.body(rx.foreach(LegacyDocState.module_rows, _module_row_fn)),
                        variant="ghost",
                        size="2",
                        width="100%",
                    ),
                    height="560px",
                    scrollbars="vertical",
                    width="100%",
                ),
                class_name="clean-table-wrap",
                width="100%",
            ),
            rx.box(
                rx.vstack(
                    rx.hstack(
                        rx.text(d.name, weight="bold", size="4", color="#0f172a", flex="1"),
                        rx.badge(d.language, color_scheme="blue", variant="soft", radius="full", size="1"),
                        width="100%",
                        align="center",
                    ),
                    rx.text(f"Path: {d.path} · Lines: {d.loc} · Generator: {d.generation_mode}", size="1", color="#64748b"),
                    rx.text("Technical Summary", weight="bold", size="2", color="#1e3a8a"),
                    rx.text(d.summary, size="2", color="#334155"),
                    rx.cond(d.stakeholder_note != "", rx.callout(d.stakeholder_note, icon="info", color_scheme="blue", size="1", width="100%")),
                    rx.grid(
                        rx.vstack(rx.text(f"Symbols ({d.symbols_count})", weight="bold", size="2"), rx.text(d.symbols_text, size="1", color="#64748b"), spacing="1"),
                        rx.vstack(rx.text(f"DB Tables ({d.tables_count})", weight="bold", size="2"), rx.text(d.tables_text, size="1", color="#64748b"), spacing="1"),
                        rx.vstack(rx.text("Calls / Copybooks", weight="bold", size="2"), rx.text(d.calls_text, size="1", color="#64748b"), spacing="1"),
                        columns="3",
                        spacing="2",
                        width="100%",
                    ),
                    rx.text(f"Inbound: {d.inbound_text} | Outbound: {d.outbound_text}", size="1", color="#64748b"),
                    rx.text("Risks & Modernization Hint", weight="bold", size="2", color="#1e3a8a"),
                    rx.vstack(rx.foreach(d.risks, _risk_bullet), spacing="1", align="start"),
                    rx.text(f"Modernization recommendation: {d.modernization_hint}", size="1", color="#64748b"),
                    rx.box(
                        rx.hstack(
                            rx.button(
                                rx.icon("thumbs-up", size=14),
                                size="1",
                                class_name=rx.cond(LegacyDocState.fb_thumbs_choice == 1, "clean-pill-selected", "clean-btn-pill"),
                                on_click=lambda: LegacyDocState.set_fb_thumbs_choice(1),
                            ),
                            rx.button(
                                rx.icon("thumbs-down", size=14),
                                size="1",
                                class_name=rx.cond(LegacyDocState.fb_thumbs_choice == 0, "clean-pill-selected", "clean-btn-pill"),
                                on_click=lambda: LegacyDocState.set_fb_thumbs_choice(0),
                            ),
                            rx.input(placeholder="Documentation accuracy note (optional)...", value=LegacyDocState.fb_note_input, on_change=LegacyDocState.set_fb_note_input, flex="1", size="1"),
                            rx.button("Submit feedback", size="1", class_name="clean-btn-primary", on_click=LegacyDocState.submit_module_feedback),
                            width="100%",
                            spacing="2",
                            align="center",
                        ),
                        class_name="clean-soft-box",
                        width="100%",
                    ),
                    rx.button(
                        rx.cond(LegacyDocState.show_source_code, rx.text("Hide source code"), rx.text("View source code (confidentiality controlled)")),
                        size="1",
                        class_name="clean-btn-pill",
                        on_click=LegacyDocState.toggle_source_code,
                    ),
                    rx.cond(
                        LegacyDocState.show_source_code,
                        rx.vstack(
                            rx.code_block(d.code_preview, language=d.code_language, show_line_numbers=True, width="100%"),
                            rx.cond(d.truncated_notice != "", rx.text(d.truncated_notice, size="1", color="#64748b")),
                            width="100%",
                            spacing="1",
                        ),
                    ),
                    spacing="2",
                    align="start",
                    width="100%",
                ),
                class_name="clean-panel",
                width="100%",
            ),
            class_name="exec-split-docs",
        ),
        width="100%",
        spacing="4",
        align="start",
    )


def _node_badge_btn(node: GraphNodeItem) -> rx.Component:
    is_sel = LegacyDocState.selected_graph_node == node.node_id
    return rx.button(
        rx.text(f"{node.label} ({node.degree})"),
        size="1",
        class_name=rx.cond(is_sel, "clean-pill-selected", "clean-btn-pill"),
        on_click=lambda: LegacyDocState.select_graph_node(node.node_id),
    )


def _edge_row_fn(edge: EdgeRow) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(edge.source, color="#1e40af", weight="medium", size="2")),
        rx.table.cell(rx.badge(edge.relation, color_scheme="blue", variant="soft", radius="full", size="1")),
        rx.table.cell(edge.target),
    )


def _str_bullet(txt: str) -> rx.Component:
    return rx.text(f"• {txt}", size="1", color="#374151")


def render_architecture_tab() -> rx.Component:
    return rx.vstack(
        rx.text("Architecture & Graph", class_name="clean-page-title"),
        rx.box(
            rx.vstack(
                rx.text("Interactive cross-module dependency explorer", weight="bold", size="3", color="#0f172a"),
                rx.flex(rx.foreach(LegacyDocState.graph_nodes, _node_badge_btn), wrap="wrap", gap="8px"),
                rx.grid(
                    rx.box(
                        rx.vstack(
                            rx.text("Top coupled modules (degree)", weight="bold", size="2", color="#0f172a"),
                            rx.recharts.bar_chart(
                                rx.recharts.bar(data_key="connections", fill="#2563eb", radius=[6, 6, 0, 0]),
                                rx.recharts.x_axis(data_key="module"),
                                rx.recharts.y_axis(),
                                rx.recharts.cartesian_grid(stroke_dasharray="3 3", stroke="#dbe3ee"),
                                rx.recharts.graphing_tooltip(),
                                data=LegacyDocState.node_coupling_chart,
                                width="100%",
                                height=220,
                            ),
                            spacing="2",
                            width="100%",
                        ),
                        class_name="clean-soft-box",
                    ),
                    rx.box(
                        rx.vstack(
                            rx.text(f"Impact analysis: {LegacyDocState.selected_graph_node}", weight="bold", size="2", color="#0f172a"),
                            rx.text(LegacyDocState.impact_summary, size="2", color="#374151"),
                            rx.grid(
                                rx.vstack(
                                    rx.text("Upstream callers / dependents", weight="bold", size="1"),
                                    rx.cond(
                                        LegacyDocState.impact_inbound.length() == 0,
                                        rx.text("None", size="1", color="#64748b"),
                                        rx.vstack(rx.foreach(LegacyDocState.impact_inbound, _str_bullet), spacing="1"),
                                    ),
                                    spacing="1",
                                ),
                                rx.vstack(
                                    rx.text("Downstream targets / tables", weight="bold", size="1"),
                                    rx.cond(
                                        LegacyDocState.impact_outbound.length() == 0,
                                        rx.text("None", size="1", color="#64748b"),
                                        rx.vstack(rx.foreach(LegacyDocState.impact_outbound, _str_bullet), spacing="1"),
                                    ),
                                    spacing="1",
                                ),
                                columns="2",
                                spacing="3",
                                width="100%",
                            ),
                            spacing="2",
                            width="100%",
                        ),
                        class_name="clean-soft-box",
                    ),
                    columns=rx.breakpoints(initial="1", md="2"),
                    spacing="3",
                    width="100%",
                ),
                spacing="3",
                width="100%",
            ),
            class_name="clean-panel",
            width="100%",
        ),
        rx.hstack(
            rx.button(
                "System component architecture",
                size="1",
                class_name=rx.cond(LegacyDocState.diagram_view == "System component architecture", "clean-pill-selected", "clean-btn-pill"),
                on_click=lambda: LegacyDocState.set_diagram_view("System component architecture"),
            ),
            rx.button(
                "Cross-tier execution flow",
                size="1",
                class_name=rx.cond(LegacyDocState.diagram_view == "Cross-tier execution flow", "clean-pill-selected", "clean-btn-pill"),
                on_click=lambda: LegacyDocState.set_diagram_view("Cross-tier execution flow"),
            ),
            rx.button(
                "Raw edge table",
                size="1",
                class_name=rx.cond(LegacyDocState.diagram_view == "Raw edge table", "clean-pill-selected", "clean-btn-pill"),
                on_click=lambda: LegacyDocState.set_diagram_view("Raw edge table"),
            ),
            spacing="2",
            wrap="wrap",
        ),
        rx.box(
            rx.cond(
                LegacyDocState.diagram_view == "Raw edge table",
                rx.box(
                    rx.table.root(
                        rx.table.header(
                            rx.table.row(
                                rx.table.column_header_cell("Source Module"),
                                rx.table.column_header_cell("Relationship"),
                                rx.table.column_header_cell("Target Module / Table"),
                            )
                        ),
                        rx.table.body(rx.foreach(LegacyDocState.edge_rows, _edge_row_fn)),
                        variant="ghost",
                        size="2",
                        width="100%",
                    ),
                    class_name="clean-table-wrap",
                    width="100%",
                ),
                rx.vstack(
                    rx.el.iframe(
                        src_doc=LegacyDocState.mermaid_iframe_srcdoc,
                        width="100%",
                        height="440px",
                        border="1px solid #e2e6ea",
                        border_radius="10px",
                    ),
                    rx.button(
                        rx.cond(LegacyDocState.show_mermaid_source, rx.text("Hide Mermaid source"), rx.text("View Mermaid source")),
                        size="1",
                        class_name="clean-btn-pill",
                        on_click=LegacyDocState.toggle_mermaid_source,
                    ),
                    rx.cond(
                        LegacyDocState.show_mermaid_source,
                        rx.code_block(LegacyDocState.active_mermaid_code, language="markdown", width="100%"),
                    ),
                    spacing="2",
                    width="100%",
                ),
            ),
            class_name="clean-panel",
            width="100%",
        ),
        width="100%",
        spacing="4",
        align="start",
    )


def _qa_msg_item(msg: LegacyQAMessage) -> rx.Component:
    return rx.cond(
        msg.role == "user",
        user_chat_bubble(msg.content),
        rx.vstack(
            assistant_chat_bubble(msg.content),
            rx.hstack(
                rx.text(msg.citations_caption, size="1", color="#64748b", flex="1"),
                rx.button(rx.icon("thumbs-up", size=13), size="1", variant="ghost", on_click=lambda: LegacyDocState.rate_qa_answer(msg.question, 1)),
                rx.button(rx.icon("thumbs-down", size=13), size="1", variant="ghost", on_click=lambda: LegacyDocState.rate_qa_answer(msg.question, 0)),
                width="100%",
                align="center",
            ),
            spacing="1",
            align="start",
            width="100%",
        ),
    )


def _search_hit_card(hit: SearchHitItem) -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.text(hit.header_meta, weight="bold", size="2", color="#1e40af"),
            rx.text(hit.summary, size="2", color="#374151"),
            rx.cond(hit.symbols_text != "", rx.text(f"Symbols: {hit.symbols_text}", size="1", color="#64748b")),
            rx.cond(hit.snippet != "", rx.code_block(hit.snippet, language="text", width="100%")),
            spacing="2",
            align="start",
            width="100%",
        ),
        class_name="clean-panel",
        width="100%",
    )


def _feedback_row_fn(fb: FeedbackRow) -> rx.Component:
    return rx.table.row(
        rx.table.cell(fb.timestamp_utc),
        rx.table.cell(fb.stakeholder_role),
        rx.table.cell(rx.text(fb.target_id, color="#1e40af", weight="medium", size="2")),
        rx.table.cell(fb.rating_label),
        rx.table.cell(fb.comment),
    )


def render_search_qa_tab() -> rx.Component:
    return rx.vstack(
        rx.text("Search & AI Q&A", class_name="clean-page-title"),
        rx.hstack(
            rx.button(
                "AI codebase assistant",
                size="1",
                class_name=rx.cond(LegacyDocState.qa_submode == "AI codebase assistant", "clean-pill-selected", "clean-btn-pill"),
                on_click=lambda: LegacyDocState.set_qa_submode("AI codebase assistant"),
            ),
            rx.button(
                "Symbol & line search",
                size="1",
                class_name=rx.cond(LegacyDocState.qa_submode == "Symbol & line search", "clean-pill-selected", "clean-btn-pill"),
                on_click=lambda: LegacyDocState.set_qa_submode("Symbol & line search"),
            ),
            rx.button(
                "Stakeholder feedback log",
                size="1",
                class_name=rx.cond(LegacyDocState.qa_submode == "Stakeholder feedback log", "clean-pill-selected", "clean-btn-pill"),
                on_click=lambda: LegacyDocState.set_qa_submode("Stakeholder feedback log"),
            ),
            spacing="2",
            wrap="wrap",
        ),
        rx.cond(
            LegacyDocState.qa_submode == "AI codebase assistant",
            rx.box(
                rx.vstack(
                    rx.hstack(
                        rx.text(f"Ask architecture, data-flow, or onboarding questions about {LegacyDocState.repo_name} ({LegacyDocState.stakeholder_role}).", size="2", color="#64748b", flex="1"),
                        rx.button(rx.icon("trash-2", size=13), rx.text("Clear chat"), size="1", class_name="clean-btn-pill", on_click=LegacyDocState.clear_qa_chat),
                        width="100%",
                        align="center",
                    ),
                    rx.vstack(
                        prompt_chip_button("Settlement & billing data flow across languages", lambda: LegacyDocState.ask_codebase_qa("Explain the end-to-end settlement and billing data flow across languages.")),
                        prompt_chip_button("Modules reading/updating CORE_ACCOUNTS & risks", lambda: LegacyDocState.ask_codebase_qa("Which modules read or update CORE_ACCOUNTS and what risks exist?")),
                        prompt_chip_button("Top QA edge cases & undocumented hotspots", lambda: LegacyDocState.ask_codebase_qa("What are the top QA edge cases and undocumented hotspots to test first?")),
                        spacing="2",
                        width="100%",
                    ),
                    chat_scroll_box(
                        rx.cond(
                            LegacyDocState.qa_messages.length() == 0,
                            rx.text("Ask a codebase question below or click a starter prompt above — answers scroll cleanly here.", size="1", color="#64748b"),
                            rx.foreach(LegacyDocState.qa_messages, _qa_msg_item),
                        ),
                        busy_indicator(LegacyDocState.qa_busy, "Searching indexed modules & synthesizing grounded answer..."),
                    ),
                    chat_input_bar(
                        placeholder="Ask a question about this legacy codebase...",
                        value=LegacyDocState.qa_input,
                        on_change=LegacyDocState.set_qa_input,
                        on_submit=lambda _fd: LegacyDocState.ask_codebase_qa(""),
                        busy=LegacyDocState.qa_busy,
                    ),
                    spacing="3",
                    width="100%",
                ),
                class_name="clean-panel",
                width="100%",
            ),
            rx.cond(
                LegacyDocState.qa_submode == "Symbol & line search",
                rx.vstack(
                    rx.box(
                        rx.hstack(
                            rx.input(
                                rx.input.slot(rx.icon("search", size=15)),
                                placeholder="e.g. PKG_SETTLEMENT, BILLCALC, CORE_ACCOUNTS, penalty...",
                                value=LegacyDocState.search_query,
                                on_change=LegacyDocState.set_search_query,
                                flex="3",
                                size="2",
                            ),
                            rx.select(LegacyDocState.search_lang_options, value=LegacyDocState.search_lang, on_change=LegacyDocState.set_search_lang, width="170px", size="2"),
                            width="100%",
                            spacing="2",
                            align="center",
                        ),
                        class_name="clean-panel",
                        width="100%",
                    ),
                    rx.cond(
                        LegacyDocState.search_hits.length() == 0,
                        rx.text("Enter any class name, COBOL paragraph, PL/SQL procedure, or SQL table name.", size="2", color="#64748b"),
                        rx.vstack(
                            rx.text(f"Found {LegacyDocState.search_hits.length()} matching file(s).", size="1", color="#64748b"),
                            rx.foreach(LegacyDocState.search_hits, _search_hit_card),
                            spacing="2",
                            width="100%",
                        ),
                    ),
                    width="100%",
                    spacing="3",
                ),
                rx.box(
                    rx.cond(
                        LegacyDocState.feedback_rows.length() == 0,
                        rx.text("No feedback submitted yet for this workspace.", size="2", color="#64748b", padding="1rem"),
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
                            rx.table.body(rx.foreach(LegacyDocState.feedback_rows, _feedback_row_fn)),
                            variant="ghost",
                            size="2",
                            width="100%",
                        ),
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
