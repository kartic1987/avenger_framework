"""ShopSense AI — Reflex Entry Point."""

import reflex as rx

from .components import (
    render_header,
    render_ops_inventory_view,
    render_ops_uplift_view,
    render_product_detail_view,
    render_storefront_view,
)
from .state import ShopSenseState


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
                    ShopSenseState.is_ops_uplift,
                    render_ops_uplift_view(),
                    render_ops_inventory_view(),
                ),
            ),
            width="100%",
            spacing="3",
        ),
        class_name="metal-shell",
        width="100%",
    )


app = rx.App(
    theme=rx.theme(
        appearance="light",
        accent_color="blue",
        gray_color="slate",
        radius="medium",
    ),
    stylesheets=["/metallic.css"],
)
