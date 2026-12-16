"""__TITLE__ — Reflex Entry Point."""

from pathlib import Path
import reflex as rx

from shared_ui import create_studio_app, studio_shell
from .components import render_assistant, render_overview, render_sidebar
from .state import StarterStudioState

_STUDIO_ROOT = Path(__file__).resolve().parents[1]


@rx.page(
    route="/",
    title="__TITLE__",
)
def index() -> rx.Component:
    return studio_shell(
        render_sidebar(),
        rx.cond(
            StarterStudioState.is_tab_overview,
            render_overview(),
            render_assistant(),
        ),
    )


app = create_studio_app(_STUDIO_ROOT)
