"""BioInsight Studio — Reflex Entry Point."""

from pathlib import Path
import reflex as rx

from shared_ui import create_studio_app, studio_shell
from .components import (
    render_biomed_graph_tab,
    render_extracted_insights_tab,
    render_ingest_library_tab,
    render_sidebar,
    render_unified_qa_tab,
)
from .state import BioInsightState

_STUDIO_ROOT = Path(__file__).resolve().parents[1]


@rx.page(
    route="/",
    title="BioInsight Studio — Life Sciences Research Extractor",
    on_load=BioInsightState.init_app,
)
def index() -> rx.Component:
    return studio_shell(
        render_sidebar(),
        rx.cond(
            BioInsightState.is_tab_ingest,
            render_ingest_library_tab(),
            rx.cond(
                BioInsightState.is_tab_insights,
                render_extracted_insights_tab(),
                rx.cond(
                    BioInsightState.is_tab_graph,
                    render_biomed_graph_tab(),
                    render_unified_qa_tab(),
                ),
            ),
        ),
    )


app = create_studio_app(_STUDIO_ROOT)
