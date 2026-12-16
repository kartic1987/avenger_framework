"""Reusable Reflex chat bubbles, scroll area, starter prompt chips, and input bar."""

from typing import Any
import reflex as rx


def user_chat_bubble(content: str | rx.Var[str]) -> rx.Component:
    """Right-aligned soft sapphire user message bubble."""
    return rx.box(
        rx.text(content, size="2", color="#1e3a8a", weight="medium"),
        background="#e8f0fe",
        border="1px solid #bfdbfe",
        padding="0.55rem 0.85rem",
        border_radius="4px",
        align_self="flex-end",
        max_width="86%",
    )


def assistant_chat_bubble(markdown_content: str | rx.Var[str]) -> rx.Component:
    """Left-aligned markdown assistant response card."""
    return rx.box(
        rx.markdown(markdown_content),
        background="#f8fafd",
        border="1px solid #cfd7e3",
        padding="0.65rem 0.9rem",
        border_radius="4px",
        width="100%",
        font_size="0.88rem",
    )


def prompt_chip_button(label: str, on_click: Any) -> rx.Component:
    """Full-width multi-line left-aligned starter prompt button."""
    return rx.button(
        label,
        size="1",
        class_name="clean-btn-pill clean-prompt-btn",
        on_click=on_click,
    )


def chat_scroll_box(*children: rx.Component, height: str = "390px") -> rx.Component:
    """Scrollable conversation viewport with styled scrollbar."""
    return rx.scroll_area(
        rx.vstack(*children, spacing="2", width="100%"),
        height=height,
        type="always",
        scrollbars="vertical",
        class_name="clean-scroll-box",
        width="100%",
    )


def chat_input_bar(
    placeholder: str,
    value: rx.Var[str],
    on_change: Any,
    on_submit: Any,
    busy: rx.Var[bool] | bool = False,
    button_label: str = "Ask AI",
) -> rx.Component:
    """Aligned single-row chat submission form."""
    return rx.form(
        rx.hstack(
            rx.input(
                placeholder=placeholder,
                value=value,
                on_change=on_change,
                flex="1",
                size="2",
            ),
            rx.button(
                rx.icon("send", size=14),
                rx.text(button_label),
                type="submit",
                size="2",
                class_name="clean-btn-primary",
                disabled=busy,
            ),
            width="100%",
            spacing="2",
            align="center",
        ),
        on_submit=on_submit,
        width="100%",
    )
