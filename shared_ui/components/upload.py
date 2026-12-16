"""Reusable file upload dropzone and busy spinner indicators."""

import reflex as rx


def upload_dropzone(
    upload_id: str,
    prompt_text: str,
    accept: dict[str, list[str]],
    multiple: bool = False,
    **props,
) -> rx.Component:
    """Consistent dashed frosted dropzone for ZIP, PDF, XML, CSV, and JSON uploads."""
    props.setdefault("border", "1px dashed #cbd5db")
    props.setdefault("padding", "1rem")
    props.setdefault("border_radius", "4px")
    props.setdefault("width", "100%")
    return rx.upload(
        rx.vstack(
            rx.icon("upload", size=18, color="#1d4ed8"),
            rx.text(prompt_text, size="2", color="#475569"),
            spacing="1",
            align="center",
        ),
        id=upload_id,
        accept=accept,
        multiple=multiple,
        **props,
    )


def busy_indicator(busy: rx.Var[bool], status_text: rx.Var[str] | str) -> rx.Component:
    """Conditional loading spinner with cobalt status text."""
    return rx.cond(
        busy,
        rx.hstack(
            rx.spinner(size="1"),
            rx.text(status_text, size="2", color="#1e40af"),
            spacing="2",
            align="center",
        ),
    )
