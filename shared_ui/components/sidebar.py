"""Reusable 6-section floating frosted sidebar primitives for Reflex studios."""

from typing import Any
import reflex as rx


def sidebar_header(title: str | rx.Var[str], icon_name: str = "layers") -> rx.Component:
    """Section 1 header: light brushed metallic header bar with aqua-glass badge, title, and chevron."""
    return rx.hstack(
        rx.hstack(
            rx.box(
                rx.icon(icon_name, size=18, color="#102a4c"),
                class_name="sidebar-workspace-badge",
            ),
            rx.text(title, weight="bold", size="3", color="#0f172a"),
            spacing="3",
            align="center",
        ),
        rx.spacer(),
        rx.icon("chevron-right", size=15, color="#475569"),
        width="100%",
        align="center",
        class_name="sidebar-header-band",
    )


def sidebar_search(
    value: rx.Var[str],
    on_change: Any,
    on_submit: Any,
    placeholder: str = "Search anything",
) -> rx.Component:
    """Section 1 quick search bar."""
    return rx.form(
        rx.input(
            rx.input.slot(rx.icon("search", size=15, color="#475569")),
            placeholder=placeholder,
            value=value,
            on_change=on_change,
            class_name="sidebar-search-input",
            size="2",
            width="100%",
        ),
        on_submit=on_submit,
        width="100%",
    )


def sidebar_nav_item(
    label: str,
    icon_name: str,
    active: rx.Var[bool] | bool,
    on_click: Any,
) -> rx.Component:
    """Section 2 primary navigation button with dark graphite active state and silver idle state."""
    icon_color = rx.cond(active, "#102a4c", "#334155") if isinstance(active, rx.Var) else ("#102a4c" if active else "#334155")
    btn_class = rx.cond(active, "clean-nav-pill-active", "clean-nav-pill") if isinstance(active, rx.Var) else ("clean-nav-pill-active" if active else "clean-nav-pill")
    return rx.button(
        rx.hstack(
            rx.icon(icon_name, size=17, color=icon_color),
            rx.text(label),
            spacing="3",
            align="center",
        ),
        class_name=btn_class,
        on_click=on_click,
    )


def sidebar_divider() -> rx.Component:
    """Full-bleed hairline divider between sidebar sections."""
    return rx.box(class_name="sidebar-divider")


def sidebar_section_label(text: str) -> rx.Component:
    """Small uppercase label for sidebar sections 3 and 4."""
    return rx.text(text, class_name="sidebar-section-label")


def sidebar_item_row(
    label: str | rx.Var[str],
    icon_name: str,
    on_click: Any,
    icon_color: str = "#64748b",
    text_color: str = "#334155",
) -> rx.Component:
    """Compact icon + text action row for Favorites / Utilities sections."""
    return rx.button(
        rx.hstack(
            rx.icon(icon_name, size=16, color=icon_color),
            rx.text(label, color=text_color),
            spacing="3",
            align="center",
        ),
        class_name="sidebar-item-row",
        on_click=on_click,
    )


def sidebar_switch_row(
    label: str,
    icon_name: str,
    icon_color: str,
    checked: rx.Var[bool],
    on_change: Any,
) -> rx.Component:
    """Inline toggle row used in the sidebar Spaces / Controls section."""
    return rx.hstack(
        rx.icon(icon_name, size=15, color=icon_color),
        rx.text(label, size="2", color="#334155", flex="1"),
        rx.switch(checked=checked, on_change=on_change, color_scheme="blue", size="1"),
        width="100%",
        align="center",
        padding_x="0.55rem",
        padding_y="0.2rem",
    )


def sidebar_profile_footer(
    title: str | rx.Var[str],
    subtitle: str | rx.Var[str],
    popover_content: rx.Component | None = None,
) -> rx.Component:
    """Section 6 bottom metallic avatar identity row with optional switcher popover."""
    avatar_orb = rx.box(
        rx.icon("user", size=16, color="#334155"),
        class_name="sidebar-avatar-orb",
    )
    trigger = rx.button(
        rx.hstack(
            avatar_orb,
            rx.vstack(
                rx.text(title, size="2", weight="bold", color="#0f172a"),
                rx.text(subtitle, size="1", color="#475569"),
                spacing="0",
                align="start",
            ),
            spacing="3",
            align="center",
        ),
        rx.icon("chevron-down", size=14, color="#475569"),
        class_name="sidebar-profile-trigger",
    )
    if popover_content is None:
        return rx.hstack(
            rx.hstack(
                avatar_orb,
                rx.vstack(
                    rx.text(title, size="2", weight="bold", color="#0f172a"),
                    rx.text(subtitle, size="1", color="#475569"),
                    spacing="0",
                    align="start",
                ),
                spacing="3",
                align="center",
            ),
            rx.icon("chevron-down", size=14, color="#475569"),
            class_name="sidebar-profile-trigger",
            width="100%",
        )
    return rx.popover.root(
        rx.popover.trigger(trigger),
        rx.popover.content(popover_content),
    )


def sidebar_shell(*children: rx.Component) -> rx.Component:
    """Outer metallic container for the left navigation menu."""
    return rx.box(
        rx.vstack(
            *children,
            spacing="2",
            align="start",
            width="100%",
            height="100%",
            class_name="sidebar-inner-stack",
        ),
        class_name="clean-sidebar",
    )
