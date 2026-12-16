"""Reusable Reflex layout shells, cards, metrics, and split-grid containers."""

import reflex as rx


def studio_shell(sidebar: rx.Component, main_content: rx.Component) -> rx.Component:
    """Standard sidebar + pastel canvas workspace shell."""
    return rx.box(
        sidebar,
        rx.box(main_content, class_name="clean-main"),
        class_name="clean-app-shell",
    )


def page_title(title: str | rx.Var[str], subtitle: str | rx.Var[str] | None = None) -> rx.Component:
    """Consistent studio page header with optional subtitle."""
    if subtitle is None:
        return rx.text(title, class_name="clean-page-title")
    return rx.vstack(
        rx.text(title, class_name="clean-page-title"),
        rx.text(subtitle, size="2", color="#64748b"),
        spacing="1",
        align="start",
        width="100%",
    )


def metric_card(label: str | rx.Var[str], value: str | rx.Var[str], delta: str | rx.Var[str]) -> rx.Component:
    """Top-accented frosted KPI card."""
    return rx.box(
        rx.vstack(
            rx.text(label, size="1", weight="medium", color="#64748b"),
            rx.text(value, size="6", weight="bold", color="#0f172a"),
            rx.text(delta, size="1", weight="medium", color="#1e40af"),
            spacing="1",
            align="start",
        ),
        class_name="clean-metric-card",
        width="100%",
    )


def panel_card(*children: rx.Component, **props) -> rx.Component:
    """Standard floating frosted white content card."""
    props.setdefault("width", "100%")
    return rx.box(*children, class_name="clean-panel", **props)


def soft_box(*children: rx.Component, **props) -> rx.Component:
    """Subtle nested recessed section box."""
    props.setdefault("width", "100%")
    return rx.box(*children, class_name="clean-soft-box", **props)


def table_container(table_component: rx.Component, **props) -> rx.Component:
    """Styled table wrapper with machined header styling."""
    props.setdefault("width", "100%")
    return rx.box(table_component, class_name="clean-table-wrap", **props)


def split_view(*children: rx.Component, variant: str = "docs") -> rx.Component:
    """Responsive CSS split-column grid ('docs' = 1.05fr/1.95fr, 'shop' = 2fr/1.08fr)."""
    css_class = "exec-split-shop" if variant == "shop" else "exec-split-docs"
    return rx.box(*children, class_name=css_class)
