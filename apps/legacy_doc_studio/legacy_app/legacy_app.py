"""Legacy Doc Studio — Reflex Entry Point."""

from pathlib import Path
import reflex as rx

from shared_ui import create_studio_app, studio_shell
from .components import (
    render_architecture_tab,
    render_ingest_overview_tab,
    render_search_qa_tab,
    render_sidebar,
    render_technical_docs_tab,
)
from .state import LegacyDocState

_STUDIO_ROOT = Path(__file__).resolve().parents[1]


@rx.page(
    route="/",
    title="Legacy Doc Studio — AI Codebase Documentation",
    on_load=LegacyDocState.init_app,
)
def index() -> rx.Component:
    return studio_shell(
        render_sidebar(),
        rx.cond(
            LegacyDocState.is_tab_ingest,
            render_ingest_overview_tab(),
            rx.cond(
                LegacyDocState.is_tab_docs,
                render_technical_docs_tab(),
                rx.cond(
                    LegacyDocState.is_tab_arch,
                    render_architecture_tab(),
                    render_search_qa_tab(),
                ),
            ),
        ),
    )


app = create_studio_app(_STUDIO_ROOT)
