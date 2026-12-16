"""UI components for __TITLE__ built from `shared_ui.components`."""

import reflex as rx

from shared_ui import (
    assistant_chat_bubble,
    chat_input_bar,
    chat_scroll_box,
    metric_card,
    page_title,
    panel_card,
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
from .state import ChatEntry, StarterStudioState


def render_sidebar() -> rx.Component:
    return sidebar_shell(
        sidebar_header("__TITLE__", icon_name="layers"),
        sidebar_search(
            value=StarterStudioState.search_query,
            on_change=StarterStudioState.set_search_query,
            on_submit=lambda _fd: StarterStudioState.run_quick_search(),
        ),
        rx.vstack(
            sidebar_nav_item("Overview", "home", StarterStudioState.is_tab_overview, lambda: StarterStudioState.set_active_tab("overview")),
            sidebar_nav_item("AI Assistant", "message-square", StarterStudioState.is_tab_assistant, lambda: StarterStudioState.set_active_tab("assistant")),
            spacing="1",
            width="100%",
        ),
        sidebar_divider(),
        sidebar_section_label("CONTROLS"),
        sidebar_switch_row("Gemini AI", "sparkles", "#f59e0b", StarterStudioState.use_ai, StarterStudioState.toggle_use_ai),
        sidebar_divider(),
        sidebar_item_row("Export PDF Report", "file-down", StarterStudioState.export_pdf, icon_color="#8b5cf6"),
        rx.spacer(),
        sidebar_divider(),
        sidebar_profile_footer("__TITLE__", "__SUBTITLE__"),
    )


def _msg_bubble(entry: ChatEntry) -> rx.Component:
    return rx.cond(
        entry.role == "user",
        user_chat_bubble(entry.content),
        assistant_chat_bubble(entry.content),
    )


def render_overview() -> rx.Component:
    return rx.vstack(
        page_title("__TITLE__", "__SUBTITLE__"),
        rx.grid(
            metric_card("Status", "Ready", "Core & Shared UI connected"),
            metric_card("Messages", StarterStudioState.messages.length().to(str), "Active session"),
            columns=rx.breakpoints(initial="1", sm="2"),
            spacing="3",
            width="100%",
        ),
        panel_card(
            rx.vstack(
                rx.text("Modular Studio Blueprint", weight="bold", size="3", color="#0f172a"),
                rx.text("Add domain parsers under src/, plug shared_ui components, and customize state.py.", size="2", color="#475569"),
                spacing="2",
                align="start",
            )
        ),
        width="100%",
        spacing="4",
        align="start",
    )


def render_assistant() -> rx.Component:
    return rx.vstack(
        page_title("AI Assistant", "Powered by core.llm.LLMClient"),
        panel_card(
            rx.vstack(
                prompt_chip_button("Summarize capabilities of this studio", lambda: StarterStudioState.ask_assistant("Summarize capabilities of this studio")),
                chat_scroll_box(
                    rx.cond(
                        StarterStudioState.messages.length() == 0,
                        rx.text("Ask a question below to test the shared assistant.", size="1", color="#64748b"),
                        rx.foreach(StarterStudioState.messages, _msg_bubble),
                    )
                ),
                chat_input_bar(
                    placeholder="Ask anything...",
                    value=StarterStudioState.chat_input,
                    on_change=StarterStudioState.set_chat_input,
                    on_submit=lambda _fd: StarterStudioState.ask_assistant(""),
                    busy=StarterStudioState.chat_busy,
                ),
                spacing="3",
                width="100%",
            )
        ),
        width="100%",
        spacing="4",
        align="start",
    )
