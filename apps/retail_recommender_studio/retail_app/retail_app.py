"""ShopSense AI — Reflex Entry Point."""

from pathlib import Path
import reflex as rx

from shared_ui import create_studio_app
from .components import (
    render_assistant_overlay,
    render_header,
    render_llm_audit_view,
    render_ops_shell,
    render_product_detail_view,
    render_storefront_view,
)
from .state import ShopSenseState

_STUDIO_ROOT = Path(__file__).resolve().parents[1]


@rx.page(
    route="/",
    title="ShopSense AI — Personalized Retail Experience",
    on_load=ShopSenseState.init_app,
)
def index() -> rx.Component:
    return rx.box(
        rx.vstack(
            render_header(),
            rx.cond(
                ShopSenseState.is_customer,
                rx.cond(
                    ShopSenseState.has_detail_open,
                    render_product_detail_view(),
                    render_storefront_view(),
                ),
                rx.cond(
                    ShopSenseState.is_llm_audit,
                    render_llm_audit_view(),
                    render_ops_shell(),
                ),
            ),
            width="100%",
            spacing="3",
        ),
        rx.cond(ShopSenseState.is_customer, render_assistant_overlay()),
        class_name="clean-shell",
        width="100%",
    )


app = create_studio_app(_STUDIO_ROOT)
