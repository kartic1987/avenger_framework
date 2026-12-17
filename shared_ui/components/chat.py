"""Reusable Reflex chat bubbles, scroll area, starter prompt chips, and input bar."""

from typing import Any
import reflex as rx


def user_chat_bubble(content: str | rx.Var[str]) -> rx.Component:
    """Right-aligned WhatsApp-style light sky-blue user message pill."""
    return rx.box(
        rx.text(content, size="2", color="#103263", weight="medium"),
        class_name="wa-bubble-user",
    )


def assistant_chat_bubble(markdown_content: str | rx.Var[str]) -> rx.Component:
    """Left-aligned WhatsApp-style soft rounded assistant bubble."""
    return rx.box(
        rx.markdown(markdown_content),
        class_name="wa-bubble-bot",
    )


def whatsapp_quick_topic(label: str, on_click: Any) -> rx.Component:
    """Compact rounded quick-reply topic pill for WhatsApp-style flows."""
    return rx.button(
        label,
        size="1",
        class_name="wa-topic-pill",
        on_click=on_click,
    )


def whatsapp_chat_header(
    title: str | rx.Var[str],
    subtitle: str | rx.Var[str] = "We are online!",
    pretitle: str = "Chat with",
    avatar_src: str = "",
    on_clear: Any = None,
    on_toggle_fullscreen: Any = None,
    fullscreen: rx.Var[bool] | bool = False,
    on_close: Any = None,
    on_toggle_minimize: Any = None,
    minimized: rx.Var[bool] | bool = False,
) -> rx.Component:
    """Vibrant blue gradient header with avatar, online badge, and curved wave bottom."""
    avatar_content = (
        rx.image(
            src=avatar_src,
            width="40px",
            height="40px",
            border_radius="9999px",
            object_fit="cover",
            alt="Assistant Avatar",
        )
        if avatar_src
        else rx.icon("bot", size=21, color="#0284c7")
    )
    return rx.box(
        rx.vstack(
            rx.hstack(
                rx.box(
                    avatar_content,
                    rx.box(class_name="wa-online-dot"),
                    class_name="wa-avatar-wrap",
                ),
                rx.vstack(
                    rx.text(pretitle, size="1", color="rgba(255, 255, 255, 0.85)", line_height="1.15"),
                    rx.text(title, size="4", weight="bold", color="#ffffff", line_height="1.2"),
                    spacing="0",
                    align="start",
                ),
                rx.spacer(),
                rx.hstack(
                    rx.button(
                        rx.icon("rotate-ccw", size=14),
                        size="1",
                        class_name="wa-header-icon-btn",
                        title="Clear conversation",
                        on_click=on_clear,
                    )
                    if on_clear is not None
                    else rx.fragment(),
                    rx.button(
                        rx.cond(fullscreen, rx.icon("minimize-2", size=15), rx.icon("maximize-2", size=15)),
                        size="1",
                        class_name="wa-header-icon-btn",
                        title="Toggle full screen",
                        on_click=on_toggle_fullscreen,
                    )
                    if on_toggle_fullscreen is not None
                    else rx.fragment(),
                    rx.button(
                        rx.cond(minimized, rx.icon("chevron-up", size=16), rx.icon("chevron-down", size=16)),
                        size="1",
                        class_name="wa-header-icon-btn",
                        title="Collapse / expand chat",
                        on_click=on_toggle_minimize,
                    )
                    if on_toggle_minimize is not None
                    else rx.fragment(),
                    rx.button(
                        rx.icon("x", size=16),
                        size="1",
                        class_name="wa-header-icon-btn",
                        title="Close chat",
                        on_click=on_close,
                    )
                    if on_close is not None
                    else rx.fragment(),
                    spacing="1",
                    align="center",
                ),
                width="100%",
                spacing="3",
                align="center",
            ),
            rx.text(subtitle, size="2", color="rgba(255, 255, 255, 0.94)", weight="medium"),
            spacing="2",
            align="start",
            width="100%",
        ),
        class_name="wa-widget-header",
        width="100%",
    )


def whatsapp_chat_composer(
    placeholder: str | rx.Var[str],
    value: rx.Var[str],
    on_change: Any,
    on_submit: Any,
    busy: rx.Var[bool] | bool = False,
    brand_label: str = "ShopSense AI",
) -> rx.Component:
    """Clean rounded pill composer input with circular blue send button."""
    return rx.box(
        rx.form(
            rx.vstack(
                rx.hstack(
                    rx.input(
                        placeholder=placeholder,
                        value=value,
                        on_change=on_change,
                        class_name="wa-composer-input",
                        flex="1",
                        size="2",
                    ),
                    rx.button(
                        rx.icon("send", size=15),
                        type="submit",
                        class_name="wa-send-fab",
                        disabled=busy,
                        title="Send message",
                    ),
                    width="100%",
                    spacing="2",
                    align="center",
                ),
                rx.hstack(
                    rx.spacer(),
                    rx.hstack(
                        rx.text("POWERED BY", font_size="0.62rem", color="#94a3b8", letter_spacing="0.06em"),
                        rx.icon("message-circle", size=12, color="#106cf4"),
                        rx.text(brand_label, font_size="0.68rem", weight="bold", color="#1e293b"),
                        spacing="1",
                        align="center",
                    ),
                    width="100%",
                    align="center",
                    padding_top="0.1rem",
                ),
                spacing="1",
                width="100%",
            ),
            on_submit=on_submit,
            width="100%",
        ),
        class_name="wa-composer",
        width="100%",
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
