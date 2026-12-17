"""UI components for ShopSense AI powered by `shared_ui`."""

import reflex as rx

from shared_ui import (
    assistant_chat_bubble,
    bar_chart_card,
    metric_card,
    pie_chart_card,
    sidebar_divider,
    sidebar_header,
    sidebar_item_row,
    sidebar_nav_item,
    sidebar_profile_footer,
    sidebar_search,
    sidebar_section_label,
    sidebar_shell,
    user_chat_bubble,
    whatsapp_chat_composer,
    whatsapp_chat_header,
)
from .state import (
    AssistantMessage,
    AssistantOptionItem,
    CartLineItem,
    DetailQAMessage,
    LLMAuditCallRow,
    OpsEventRow,
    OpsInventoryRow,
    ProductCardItem,
    ShopSenseState,
)


def _stock_badge(in_stock: rx.Var[bool], low_stock: rx.Var[bool], status_text: rx.Var[str]) -> rx.Component:
    return rx.cond(
        in_stock,
        rx.cond(
            low_stock,
            rx.badge(status_text, color_scheme="amber", variant="soft", radius="small", size="1"),
            rx.badge(status_text, color_scheme="green", variant="soft", radius="small", size="1"),
        ),
        rx.badge(status_text, color_scheme="red", variant="soft", radius="small", size="1"),
    )


def _cart_line_row(line: CartLineItem) -> rx.Component:
    return rx.hstack(
        rx.image(src=line.image_src, width="42px", height="42px", object_fit="contain", border_radius="3px"),
        rx.vstack(
            rx.text(line.title, weight="medium", size="2", color="#1f2937"),
            rx.text(f"{line.qty} × {line.unit_price_str} = {line.line_total_str}", size="1", color="#64748b"),
            spacing="1",
            align="start",
            flex="1",
        ),
        rx.button(
            "Remove",
            size="1",
            class_name="clean-btn-pill",
            on_click=lambda: ShopSenseState.remove_from_cart(line.sku_id),
        ),
        width="100%",
        align="center",
        spacing="2",
        padding_y="5px",
        border_bottom="1px solid #eef1f4",
    )


def _pref_pill_item(cat: str) -> rx.Component:
    is_sel = ShopSenseState.preferred_categories.contains(cat)
    return rx.button(
        cat,
        size="1",
        class_name=rx.cond(is_sel, "clean-pill-selected", "clean-btn-pill"),
        on_click=lambda: ShopSenseState.toggle_pref_category(cat),
    )


def render_header() -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(
                    "S",
                    width="40px",
                    height="40px",
                    border_radius="4px",
                    background="linear-gradient(135deg, #6366f1 0%, #4f46e5 100%)",
                    border="1px solid #4338ca",
                    color="#ffffff",
                    box_shadow="inset 0 1px 0 rgba(255, 255, 255, 0.30), 0 3px 10px rgba(79, 70, 229, 0.28)",
                    display="flex",
                    align_items="center",
                    justify_content="center",
                    font_weight="700",
                    font_size="1.05rem",
                    flex_shrink="0",
                ),
                rx.vstack(
                    rx.hstack(
                        rx.text("ShopSense", weight="bold", size="5", color="#0f172a", trim="both"),
                        rx.box(
                            rx.text("AI", size="1", weight="bold", color="#334155"),
                            background="#e2e8f0",
                            border="1px solid #bcc6d6",
                            border_radius="3px",
                            padding_x="0.45rem",
                            padding_y="0.08rem",
                            line_height="1.2",
                        ),
                        rx.hstack(
                            rx.box(width="6px", height="6px", border_radius="9999px", background="#ffffff"),
                            rx.text(f"{ShopSenseState.promo_count} live deals", size="1", weight="medium", color="#ffffff"),
                            background="#d2665a",
                            border="1px solid #b85247",
                            border_radius="3px",
                            padding_x="0.5rem",
                            padding_y="0.08rem",
                            spacing="1",
                            align="center",
                        ),
                        spacing="2",
                        align="center",
                    ),
                    rx.text("Curated storefront & AI shopping assistant", size="1", color="#475569", weight="medium"),
                    spacing="1",
                    align="start",
                ),
                spacing="3",
                align="center",
            ),
            rx.spacer(),
            rx.hstack(
                rx.cond(
                    ShopSenseState.is_customer,
                    rx.hstack(
                        rx.popover.root(
                            rx.popover.trigger(
                                rx.button(
                                    rx.icon("shopping-cart", size=15, color="#1e293b"),
                                    rx.text(f"Cart ({ShopSenseState.cart_count}) · ", color="#0f172a"),
                                    rx.text(ShopSenseState.cart_subtotal_str, color="#0f172a", weight="bold"),
                                    size="2",
                                    class_name="header-chrome-btn",
                                )
                            ),
                            rx.popover.content(
                                rx.vstack(
                                    rx.text("Your Shopping Cart", weight="bold", size="3", color="#0f172a"),
                                    rx.cond(
                                        ShopSenseState.cart_count == 0,
                                        rx.text("Your cart is empty. Click Add on any product.", size="2", color="#64748b"),
                                        rx.vstack(
                                            rx.foreach(ShopSenseState.cart_lines, _cart_line_row),
                                            rx.hstack(
                                                rx.text("Subtotal:", weight="bold", size="2"),
                                                rx.text(ShopSenseState.cart_subtotal_str, weight="bold", size="2", color="#1e40af"),
                                                spacing="2",
                                            ),
                                            rx.hstack(
                                                rx.button("Clear Cart", size="2", class_name="clean-btn-pill", flex="1", on_click=ShopSenseState.clear_cart),
                                                rx.button("Checkout", size="2", class_name="clean-btn-primary", flex="1", on_click=ShopSenseState.checkout_cart),
                                                width="100%",
                                                spacing="2",
                                            ),
                                            width="100%",
                                            spacing="2",
                                        ),
                                    ),
                                    width="330px",
                                    spacing="2",
                                ),
                                background="#ffffff",
                                border="1px solid #b3becb",
                                box_shadow="0 16px 36px -8px rgba(15, 23, 42, 0.24)",
                            ),
                        ),
                        rx.popover.root(
                            rx.popover.trigger(
                                rx.button(
                                    rx.icon("user", size=15, color="#334155"),
                                    rx.text(f"Profile ({ShopSenseState.pref_count})", color="#0f172a"),
                                    size="2",
                                    class_name="header-chrome-btn",
                                )
                            ),
                            rx.popover.content(
                                rx.vstack(
                                    rx.text("My Shopping Interests", weight="bold", size="3", color="#0f172a"),
                                    rx.text("Categories I'm interested in", size="1", color="#64748b"),
                                    rx.flex(rx.foreach(ShopSenseState.profile_categories, _pref_pill_item), wrap="wrap", gap="6px"),
                                    rx.hstack(
                                        rx.text("Preferred max budget:", size="2", weight="medium"),
                                        rx.text(f"₹{ShopSenseState.budget_max_inr}", size="2", weight="bold", color="#1e40af"),
                                        spacing="2",
                                    ),
                                    rx.slider(
                                        default_value=[12000],
                                        min=1000,
                                        max=25000,
                                        step=500,
                                        width="100%",
                                        color_scheme="blue",
                                        on_value_commit=ShopSenseState.set_budget_slider,
                                    ),
                                    width="310px",
                                    spacing="2",
                                ),
                                background="#ffffff",
                                border="1px solid #b3becb",
                                box_shadow="0 16px 36px -8px rgba(15, 23, 42, 0.24)",
                            ),
                        ),
                        rx.button(
                            rx.icon("bot", size=17, color="#ffffff"),
                            rx.box(
                                position="absolute",
                                top="0px",
                                right="0px",
                                width="9px",
                                height="9px",
                                border_radius="9999px",
                                background="#22c55e",
                                border="1.5px solid #e7ecf3",
                            ),
                            size="2",
                            class_name="header-bot-btn",
                            title="Chat with ShopSense AI",
                            on_click=ShopSenseState.toggle_assistant,
                        ),
                        spacing="2",
                        align="center",
                    ),
                ),
                rx.box(
                    rx.hstack(
                        rx.button(
                            "Customer",
                            size="1",
                            class_name=rx.cond(ShopSenseState.is_customer, "header-seg-active", "header-seg-idle"),
                            on_click=lambda: ShopSenseState.set_active_role("Customer"),
                        ),
                        rx.button(
                            "Ops Manager",
                            size="1",
                            class_name=rx.cond(ShopSenseState.is_ops_manager, "header-seg-active", "header-seg-idle"),
                            on_click=lambda: ShopSenseState.set_active_role("Ops Manager"),
                        ),
                        rx.button(
                            rx.icon("activity", size=13),
                            rx.text("LLM Audit"),
                            size="1",
                            class_name=rx.cond(ShopSenseState.is_llm_audit, "header-seg-active", "header-seg-idle"),
                            on_click=lambda: ShopSenseState.set_active_role("LLM Audit"),
                        ),
                        spacing="1",
                        align="center",
                    ),
                    class_name="header-well",
                ),
                spacing="3",
                align="center",
            ),
            width="100%",
            align="center",
        ),
        class_name="clean-header",
        width="100%",
    )


def render_product_card(item: ProductCardItem, show_rationale: bool = False, show_feedback: bool = False) -> rx.Component:
    img_h = "78px" if show_rationale else "92px"
    return rx.box(
        rx.vstack(
            rx.box(
                rx.image(src=item.image_src, max_height=img_h, max_width="100%", object_fit="contain", alt=item.title),
                height=img_h,
                width="100%",
                display="flex",
                align_items="center",
                justify_content="center",
                overflow="hidden",
                class_name="clean-img-stage",
                padding="0.35rem",
            ),
            rx.box(item.title, class_name="clean-card-title", width="100%"),
            rx.box(item.meta_line, class_name="clean-card-meta", width="100%"),
            rx.hstack(
                rx.cond(
                    item.short_discount_badge != "",
                    rx.badge(item.short_discount_badge, color_scheme="amber", variant="soft", radius="small", size="1"),
                ),
                _stock_badge(item.in_stock, item.low_stock, item.stock_status),
                spacing="1",
                wrap="wrap",
            ),
            rx.hstack(
                rx.text(item.final_price_str, weight="bold", size="2", color="#1f2937"),
                rx.cond(
                    item.has_discount,
                    rx.text(item.mrp_str, size="1", color="#94a3b8", text_decoration="line-through"),
                ),
                spacing="2",
                align="baseline",
            ),
            rx.box(item.ai_rationale, class_name="clean-card-rationale", width="100%") if show_rationale else rx.fragment(),
            rx.hstack(
                rx.button(
                    "View",
                    size="1",
                    class_name="clean-btn-white-styled",
                    flex="1",
                    on_click=lambda: ShopSenseState.view_product(item.sku_id, item.channel_source),
                ),
                rx.button(
                    item.cart_btn_label,
                    size="1",
                    class_name=rx.cond((item.in_stock) & (~item.in_cart), "clean-btn-primary", "clean-btn-pill"),
                    disabled=(~item.in_stock) | item.in_cart,
                    flex="1.2",
                    on_click=lambda: ShopSenseState.add_to_cart(item.sku_id, item.channel_source),
                ),
                width="100%",
                spacing="2",
            ),
            rx.hstack(
                rx.button(rx.icon("thumbs-up", size=13), size="1", variant="ghost", color_scheme="gray", on_click=lambda: ShopSenseState.give_feedback(item.sku_id, 1)),
                rx.button(rx.icon("thumbs-down", size=13), size="1", variant="ghost", color_scheme="gray", on_click=lambda: ShopSenseState.give_feedback(item.sku_id, 0)),
                spacing="1",
            )
            if show_feedback
            else rx.fragment(),
            spacing="2",
            align="start",
            width="100%",
        ),
        class_name="clean-card",
        width="100%",
        height="100%",
    )


def _spotlight_card_fn(item: ProductCardItem) -> rx.Component:
    return render_product_card(item, show_rationale=True, show_feedback=True)


def _catalog_card_fn(item: ProductCardItem) -> rx.Component:
    return render_product_card(item, show_rationale=False, show_feedback=False)


def _assistant_option_card(opt: AssistantOptionItem) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.vstack(
                rx.text(opt.title, weight="bold", size="2", color="#1f2937"),
                rx.hstack(
                    rx.text(opt.final_price_str, weight="bold", size="2", color="#1e40af"),
                    rx.cond(opt.has_discount, rx.badge(f"{opt.discount_pct}% OFF", color_scheme="amber", variant="soft", radius="small", size="1")),
                    rx.text(opt.stock_status, size="1", color="#64748b"),
                    spacing="2",
                    align="center",
                    wrap="wrap",
                ),
                rx.cond(opt.ai_rationale != "", rx.text(opt.ai_rationale, size="1", color="#64748b")),
                spacing="1",
                align="start",
                flex="1",
            ),
            rx.button(
                rx.icon("shopping-cart", size=13),
                rx.cond(opt.in_cart, rx.text("In Cart"), rx.text("Add Cart")),
                size="1",
                class_name=rx.cond(opt.in_cart, "clean-btn-pill", "clean-btn-primary"),
                disabled=opt.in_cart,
                on_click=lambda: ShopSenseState.add_to_cart(opt.sku_id, "AI Recommendation"),
            ),
            width="100%",
            align="center",
            spacing="2",
        ),
        class_name="wa-option-card",
        width="100%",
    )


def _assistant_msg_item(msg: AssistantMessage) -> rx.Component:
    return rx.cond(
        msg.role == "user",
        user_chat_bubble(msg.content),
        rx.vstack(
            assistant_chat_bubble(msg.content),
            rx.foreach(msg.options, _assistant_option_card),
            rx.cond(msg.mode_caption != "", rx.text(msg.mode_caption, size="1", color="#64748b")),
            spacing="2",
            align="start",
            width="100%",
        ),
    )


def _detail_msg_item(msg: DetailQAMessage) -> rx.Component:
    return rx.cond(
        msg.role == "user",
        user_chat_bubble(msg.content),
        rx.vstack(
            assistant_chat_bubble(msg.content),
            rx.cond(msg.mode_caption != "", rx.text(msg.mode_caption, size="1", color="#64748b")),
            spacing="1",
            align="start",
            width="100%",
        ),
    )


def render_product_detail_view() -> rx.Component:
    d = ShopSenseState.detail_item
    return rx.vstack(
        rx.hstack(
            rx.button(rx.icon("arrow-left", size=15), rx.text("Back to Storefront"), size="2", class_name="clean-btn-pill", on_click=ShopSenseState.close_product_detail),
            rx.text(f"Storefront / {d.category} / {d.title}", size="2", color="#64748b"),
            width="100%",
            align="center",
            spacing="3",
        ),
        rx.grid(
            rx.box(
                rx.vstack(
                    rx.box(
                        rx.image(src=d.image_src, max_height="155px", max_width="100%", object_fit="contain", alt=d.title),
                        height="160px",
                        width="100%",
                        display="flex",
                        align_items="center",
                        justify_content="center",
                    ),
                    rx.text(d.rating_reviews_line, size="1", color="#64748b"),
                    rx.text(d.title, weight="bold", size="4", color="#1f2937"),
                    rx.hstack(
                        rx.badge(d.category, color_scheme="gray", variant="soft", radius="small", size="1"),
                        rx.cond(d.promo_badge_text != "", rx.badge(d.promo_badge_text, color_scheme="amber", variant="soft", radius="small", size="1")),
                        _stock_badge(d.in_stock, d.low_stock, d.stock_status),
                        spacing="1",
                        wrap="wrap",
                    ),
                    rx.hstack(
                        rx.text(d.final_price_str, weight="bold", size="4", color="#1f2937"),
                        rx.cond(
                            d.has_discount,
                            rx.hstack(
                                rx.text(f"MRP {d.mrp_str}", size="2", color="#94a3b8", text_decoration="line-through"),
                                rx.text(f"Save {d.savings_str}", size="2", weight="bold", color="#1e40af"),
                                spacing="2",
                            ),
                        ),
                        spacing="2",
                        align="baseline",
                    ),
                    rx.text(d.description, size="2", color="#374151"),
                    rx.cond(d.highlights != "", rx.text(f"Highlights: {d.highlights}", size="1", color="#64748b")),
                    rx.button(
                        rx.icon("shopping-cart", size=16),
                        rx.cond(~d.in_stock, rx.text("Out of Stock"), rx.cond(d.in_cart, rx.text("Already in Cart"), rx.text("Add to Cart"))),
                        size="2",
                        width="100%",
                        class_name=rx.cond(d.in_stock & (~d.in_cart), "clean-btn-primary", "clean-btn-pill"),
                        disabled=(~d.in_stock) | d.in_cart,
                        on_click=lambda: ShopSenseState.add_to_cart(d.sku_id, d.channel_source),
                    ),
                    spacing="2",
                    align="start",
                    width="100%",
                ),
                class_name="clean-panel",
            ),
            rx.box(
                rx.vstack(
                    whatsapp_chat_header(
                        title="Product Expert",
                        pretitle="Ask about",
                        subtitle=d.title,
                        avatar_src="/assistant_avatar.svg",
                        on_clear=ShopSenseState.clear_detail_chat,
                    ),
                    rx.box(
                        rx.vstack(
                            assistant_chat_bubble(f"Hi! Ask me anything about {d.title} — specs, live stock & INR value."),
                            rx.foreach(ShopSenseState.detail_messages, _detail_msg_item),
                            rx.cond(
                                ShopSenseState.detail_busy,
                                rx.box(
                                    rx.hstack(rx.spinner(size="1"), rx.text("Checking product specs & live INR deal...", size="1", color="#475569"), spacing="2", align="center"),
                                    class_name="wa-bubble-bot",
                                ),
                            ),
                            spacing="2",
                            width="100%",
                        ),
                        id="shopsense-detail-chat-scroll",
                        flex="1 1 0%",
                        min_height="0",
                        class_name="wa-chat-scroll",
                        width="100%",
                    ),
                    whatsapp_chat_composer(
                        placeholder="Enter your message...",
                        value=ShopSenseState.detail_input,
                        on_change=ShopSenseState.set_detail_input,
                        on_submit=lambda _fd: ShopSenseState.ask_detail_question(""),
                        busy=ShopSenseState.detail_busy,
                        brand_label="ShopSense AI",
                    ),
                    spacing="0",
                    width="100%",
                    height="100%",
                    min_height="0",
                ),
                class_name="wa-widget-card",
            ),
            columns="2",
            spacing="4",
            width="100%",
            align_items="start",
        ),
        width="100%",
        spacing="3",
    )


def _category_tab_btn(cat: str) -> rx.Component:
    is_active = ShopSenseState.selected_category == cat
    return rx.button(
        cat,
        size="1",
        class_name=rx.cond(is_active, "clean-pill-selected", "clean-btn-pill"),
        on_click=lambda: ShopSenseState.set_selected_category(cat),
    )


def render_assistant_overlay() -> rx.Component:
    return rx.cond(
        ShopSenseState.assistant_open,
        rx.fragment(
            rx.box(
                class_name="wa-overlay-backdrop",
                on_click=ShopSenseState.close_assistant,
            ),
            rx.box(
                rx.vstack(
                    whatsapp_chat_header(
                        title="ShopSense AI",
                        pretitle="Chat with",
                        subtitle="We are online!",
                        avatar_src="/assistant_avatar.svg",
                        on_clear=ShopSenseState.clear_assistant_chat,
                        on_toggle_fullscreen=ShopSenseState.toggle_assistant_fullscreen,
                        fullscreen=ShopSenseState.assistant_fullscreen,
                        on_close=ShopSenseState.close_assistant,
                    ),
                    rx.box(
                        rx.vstack(
                            assistant_chat_bubble("Hi! Ask me about any product, specs, live stock, or INR deals."),
                            rx.foreach(ShopSenseState.assistant_messages, _assistant_msg_item),
                            rx.cond(
                                ShopSenseState.assistant_busy,
                                rx.box(
                                    rx.hstack(
                                        rx.spinner(size="1"),
                                        rx.text("Checking live INR pricing & inventory...", size="1", color="#475569"),
                                        spacing="2",
                                        align="center",
                                    ),
                                    class_name="wa-bubble-bot",
                                ),
                            ),
                            spacing="2",
                            width="100%",
                        ),
                        id="shopsense-chat-scroll",
                        flex="1 1 0%",
                        min_height="0",
                        class_name="wa-chat-scroll",
                        width="100%",
                    ),
                    whatsapp_chat_composer(
                        placeholder="Enter your message...",
                        value=ShopSenseState.assistant_input,
                        on_change=ShopSenseState.set_assistant_input,
                        on_submit=lambda _fd: ShopSenseState.ask_assistant(""),
                        busy=ShopSenseState.assistant_busy,
                        brand_label="ShopSense AI",
                    ),
                    spacing="0",
                    width="100%",
                    height="100%",
                    min_height="0",
                ),
                class_name=rx.cond(
                    ShopSenseState.assistant_fullscreen,
                    "wa-popup-fullscreen",
                    "wa-popup-floating",
                ),
            ),
        ),
    )


def render_storefront_view() -> rx.Component:
    return rx.vstack(
        rx.box(
            rx.form(
                rx.hstack(
                    rx.input(
                        rx.input.slot(rx.icon("search", size=15)),
                        placeholder="Search headphones, waterproof shoes, purifier, headphone above 10000 from sony...",
                        value=ShopSenseState.search_query,
                        on_change=ShopSenseState.set_search_query,
                        flex="1",
                        size="2",
                    ),
                    rx.button(rx.icon("search", size=14), rx.text("Search"), type="submit", size="2", class_name="clean-btn-primary"),
                    rx.button(rx.icon("rotate-ccw", size=14), rx.text("Reset"), type="button", size="2", class_name="clean-btn-pill", on_click=ShopSenseState.reset_session),
                    width="100%",
                    spacing="2",
                    align="center",
                ),
                on_submit=lambda _fd: ShopSenseState.submit_search(),
                width="100%",
            ),
            class_name="clean-panel",
            width="100%",
        ),
        rx.flex(rx.foreach(ShopSenseState.available_categories, _category_tab_btn), wrap="wrap", gap="8px", width="100%"),
        rx.vstack(
            rx.box(
                rx.vstack(
                    rx.hstack(
                        rx.vstack(
                            rx.cond(
                                ShopSenseState.has_activity,
                                rx.text("Welcome back · Picked for you", weight="bold", size="4", color="#0f172a"),
                                rx.text("Curated for you", weight="bold", size="4", color="#0f172a"),
                            ),
                            rx.cond(
                                ShopSenseState.has_activity,
                                rx.text("Personalized from your recent views & searches, ranked by rating & INR savings", size="1", color="#64748b"),
                                rx.text("Top-rated in-stock picks matched to your interests & best INR deals", size="1", color="#64748b"),
                            ),
                            spacing="1",
                            align="start",
                        ),
                        rx.spacer(),
                        rx.text(f"{ShopSenseState.spotlight_count} spotlight pick(s) · {ShopSenseState.excluded_out_of_stock} out-of-stock hidden", size="1", color="#64748b"),
                        width="100%",
                        align="center",
                    ),
                    rx.cond(
                        ShopSenseState.spotlight_count == 0,
                        rx.callout("No in-stock recommendations match your current search constraints (product, brand, or INR price range).", icon="info", color_scheme="blue", size="1"),
                        rx.grid(rx.foreach(ShopSenseState.spotlight_items, _spotlight_card_fn), columns=rx.breakpoints(initial="1", sm="2", md="3"), spacing="3", width="100%"),
                    ),
                    spacing="3",
                    width="100%",
                ),
                class_name="clean-spotlight",
                width="100%",
            ),
            rx.hstack(
                rx.text(ShopSenseState.selected_category, weight="bold", size="3", color="#0f172a"),
                rx.text(f"· {ShopSenseState.catalog_count} product(s)", size="2", color="#64748b"),
                spacing="2",
                align="baseline",
            ),
            rx.cond(
                ShopSenseState.catalog_count == 0,
                rx.callout("No products match that product, brand, or INR price filter.", icon="info", color_scheme="blue", size="1"),
                rx.grid(rx.foreach(ShopSenseState.catalog_items, _catalog_card_fn), columns=rx.breakpoints(initial="1", sm="2", md="3", lg="4"), spacing="3", width="100%"),
            ),
            spacing="3",
            width="100%",
        ),
        width="100%",
        spacing="3",
    )


def _metric_box(label: str, value: rx.Var[str], delta: rx.Var[str]) -> rx.Component:
    return metric_card(label, value, delta)


def _event_row_fn(ev: OpsEventRow) -> rx.Component:
    return rx.table.row(
        rx.table.cell(ev.event_type),
        rx.table.cell(rx.text(ev.sku_id, color="#1e40af", weight="medium", size="2")),
        rx.table.cell(ev.category),
        rx.table.cell(ev.channel_source),
        rx.table.cell(ev.price_str),
        rx.table.cell(ev.session_token),
        rx.table.cell(ev.timestamp_utc),
    )


def _inventory_row_fn(row: OpsInventoryRow) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(row.sku_id, color="#1e40af", weight="medium", size="2")),
        rx.table.cell(row.title),
        rx.table.cell(row.category),
        rx.table.cell(row.mrp_str),
        rx.table.cell(row.discount_str),
        rx.table.cell(row.active_price_str),
        rx.table.cell(row.promo_label),
        rx.table.cell(row.stock_qty),
        rx.table.cell(row.stock_status),
    )


def render_ops_shell() -> rx.Component:
    return rx.box(
        sidebar_shell(
            sidebar_header("Ops Console", icon_name="layers"),
            sidebar_search(
                value=ShopSenseState.search_query,
                on_change=ShopSenseState.set_search_query,
                on_submit=lambda _fd: ShopSenseState.set_active_role("Customer"),
                placeholder="Search products",
            ),
            rx.box(height="0.2rem"),
            rx.vstack(
                sidebar_nav_item("AI Performance & Uplift", "bar-chart-3", ShopSenseState.is_ops_uplift, lambda: ShopSenseState.set_ops_tab("uplift")),
                sidebar_nav_item("Inventory & Promos API", "package", ShopSenseState.is_ops_inventory, lambda: ShopSenseState.set_ops_tab("inventory")),
                spacing="1",
                width="100%",
            ),
            sidebar_divider(),
            sidebar_section_label("FAVORITES"),
            rx.vstack(
                sidebar_item_row("Customer Storefront", "star", lambda: ShopSenseState.set_active_role("Customer"), icon_color="#334155", text_color="#1e293b"),
                sidebar_item_row("Curated INR Catalog", "file-text", lambda: ShopSenseState.set_ops_tab("inventory"), icon_color="#334155", text_color="#1e293b"),
                spacing="1",
                width="100%",
            ),
            sidebar_divider(),
            sidebar_item_row("Download Uplift PDF", "download", ShopSenseState.download_uplift_pdf, icon_color="#334155", text_color="#1e293b"),
            rx.spacer(),
            sidebar_divider(),
            sidebar_profile_footer("Ops Manager", "ShopSense Analytics"),
        ),
        rx.box(
            rx.cond(
                ShopSenseState.is_ops_uplift,
                rx.vstack(
                    rx.text("AI Performance & Uplift", class_name="clean-page-title"),
                    rx.text("Track live recommendation CTR, AI-assisted cart conversion uplift, and ChromaDB logs.", size="2", color="#64748b"),
                    rx.grid(
                        _metric_box("Recommendation CTR", ShopSenseState.ctr_str, ShopSenseState.ctr_delta),
                        _metric_box("AI cart conversion", ShopSenseState.ai_conv_str, ShopSenseState.ai_conv_delta),
                        _metric_box("AI-assisted cart value", ShopSenseState.ai_cart_inr_str, ShopSenseState.active_promo_skus_delta),
                        _metric_box("Customer satisfaction", ShopSenseState.csat_str, ShopSenseState.csat_delta),
                        columns=rx.breakpoints(initial="1", sm="2", md="4"),
                        spacing="3",
                        width="100%",
                    ),
                    rx.grid(
                        bar_chart_card("Engagement funnel", ShopSenseState.funnel_chart_data, "name", "value"),
                        pie_chart_card("Engagement by product category", ShopSenseState.category_chart_data),
                        columns=rx.breakpoints(initial="1", md="2"),
                        spacing="3",
                        width="100%",
                    ),
                    rx.box(
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("Event"),
                                    rx.table.column_header_cell("SKU"),
                                    rx.table.column_header_cell("Category"),
                                    rx.table.column_header_cell("Source"),
                                    rx.table.column_header_cell("Price"),
                                    rx.table.column_header_cell("Session Token"),
                                    rx.table.column_header_cell("Timestamp"),
                                )
                            ),
                            rx.table.body(rx.foreach(ShopSenseState.recent_events, _event_row_fn)),
                            variant="ghost",
                            size="2",
                            width="100%",
                        ),
                        class_name="clean-table-wrap",
                        width="100%",
                    ),
                    width="100%",
                    spacing="4",
                    align="start",
                ),
                rx.vstack(
                    rx.text("Inventory & Promos API", class_name="clean-page-title"),
                    rx.text("Update live SKU stock & INR discounts or sync external retail catalogs.", size="2", color="#64748b"),
                    rx.grid(
                        rx.box(
                            rx.vstack(
                                rx.text("Real-time SKU stock & promo API", weight="bold", size="3", color="#0f172a"),
                                rx.select(ShopSenseState.api_sku_options, value=ShopSenseState.api_selected_sku, on_change=ShopSenseState.select_api_sku, width="100%"),
                                rx.grid(
                                    rx.vstack(rx.text("Stock qty", size="1", color="#64748b"), rx.input(value=ShopSenseState.api_stock_qty, on_change=ShopSenseState.set_api_stock_qty, width="100%"), spacing="1"),
                                    rx.vstack(rx.text("Discount %", size="1", color="#64748b"), rx.input(value=ShopSenseState.api_discount_pct, on_change=ShopSenseState.set_api_discount_pct, width="100%"), spacing="1"),
                                    rx.vstack(rx.text("Promo label", size="1", color="#64748b"), rx.input(value=ShopSenseState.api_promo_label, on_change=ShopSenseState.set_api_promo_label, placeholder="Flash Sale", width="100%"), spacing="1"),
                                    columns="3",
                                    spacing="2",
                                    width="100%",
                                ),
                                rx.button(rx.icon("refresh-cw", size=14), rx.text("Push live SKU API update"), width="100%", size="2", class_name="clean-btn-primary", on_click=ShopSenseState.push_sku_update),
                                spacing="2",
                                width="100%",
                            ),
                            class_name="clean-panel",
                        ),
                        rx.box(
                            rx.vstack(
                                rx.text("Category-wide flash promotion", weight="bold", size="3", color="#0f172a"),
                                rx.select(ShopSenseState.profile_categories, value=ShopSenseState.promo_category, on_change=ShopSenseState.set_promo_category, width="100%"),
                                rx.grid(
                                    rx.vstack(rx.text("Campaign discount %", size="1", color="#64748b"), rx.input(value=ShopSenseState.promo_discount_pct, on_change=ShopSenseState.set_promo_discount_pct, width="100%"), spacing="1"),
                                    rx.vstack(rx.text("Campaign tag", size="1", color="#64748b"), rx.input(value=ShopSenseState.promo_campaign_tag, on_change=ShopSenseState.set_promo_campaign_tag, width="100%"), spacing="1"),
                                    columns="2",
                                    spacing="2",
                                    width="100%",
                                ),
                                rx.button(rx.icon("sparkles", size=14), rx.text("Activate category promo"), width="100%", size="2", class_name="clean-btn-primary", on_click=ShopSenseState.apply_promo_campaign),
                                spacing="2",
                                width="100%",
                            ),
                            class_name="clean-panel",
                        ),
                        columns=rx.breakpoints(initial="1", md="2"),
                        spacing="3",
                        width="100%",
                    ),
                    rx.box(
                        rx.vstack(
                            rx.text("Catalog ingestion & external API sync", weight="bold", size="3", color="#0f172a"),
                            rx.hstack(
                                rx.button("Live Product API (DummyJSON -> INR)", size="1", class_name=rx.cond(ShopSenseState.sync_mode == "Live Product API (DummyJSON -> INR)", "clean-pill-selected", "clean-btn-pill"), on_click=lambda: ShopSenseState.set_sync_mode("Live Product API (DummyJSON -> INR)")),
                                rx.button("Upload CSV / JSON / ZIP", size="1", class_name=rx.cond(ShopSenseState.sync_mode == "Upload CSV / JSON / ZIP", "clean-pill-selected", "clean-btn-pill"), on_click=lambda: ShopSenseState.set_sync_mode("Upload CSV / JSON / ZIP")),
                                rx.button("Restore Curated INR Catalog", size="1", class_name=rx.cond(ShopSenseState.sync_mode == "Restore Curated INR Catalog", "clean-pill-selected", "clean-btn-pill"), on_click=lambda: ShopSenseState.set_sync_mode("Restore Curated INR Catalog")),
                                wrap="wrap",
                                spacing="2",
                            ),
                            rx.cond(
                                ShopSenseState.sync_mode == "Live Product API (DummyJSON -> INR)",
                                rx.hstack(
                                    rx.vstack(rx.text("Max SKUs", size="1", color="#64748b"), rx.input(value=ShopSenseState.dummy_limit, on_change=ShopSenseState.set_dummy_limit, width="110px"), spacing="1"),
                                    rx.checkbox("Replace existing catalog", checked=ShopSenseState.dummy_replace, on_change=ShopSenseState.set_dummy_replace, color_scheme="blue"),
                                    rx.button(rx.cond(ShopSenseState.ops_busy, rx.spinner(size="1"), rx.icon("refresh-cw", size=14)), rx.text("Sync live products (INR)"), size="2", class_name="clean-btn-primary", disabled=ShopSenseState.ops_busy, on_click=ShopSenseState.sync_live_api),
                                    spacing="3",
                                    align="end",
                                    wrap="wrap",
                                ),
                                rx.cond(
                                    ShopSenseState.sync_mode == "Upload CSV / JSON / ZIP",
                                    rx.vstack(
                                        rx.upload(
                                            rx.vstack(rx.icon("upload", size=18, color="#1d4ed8"), rx.text("Drop CSV / JSON / ZIP files here or click to select", size="2", color="#475569"), align="center", spacing="1"),
                                            id="retail_cat_upload",
                                            accept={".csv": ["text/csv"], ".json": ["application/json"], ".zip": ["application/zip"]},
                                            multiple=True,
                                            border="1px dashed #cbd5db",
                                            padding="1rem",
                                            border_radius="4px",
                                            width="100%",
                                        ),
                                        rx.button("Index uploaded catalog", size="2", class_name="clean-btn-primary", on_click=ShopSenseState.handle_catalog_upload(rx.upload_files(upload_id="retail_cat_upload"))),
                                        spacing="2",
                                        width="100%",
                                    ),
                                    rx.button("Reset to curated 12-SKU Indian INR catalog", size="2", class_name="clean-btn-primary", on_click=ShopSenseState.restore_curated_catalog),
                                ),
                            ),
                            spacing="3",
                            width="100%",
                        ),
                        class_name="clean-panel",
                        width="100%",
                    ),
                    rx.box(
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("SKU"),
                                    rx.table.column_header_cell("Product"),
                                    rx.table.column_header_cell("Category"),
                                    rx.table.column_header_cell("MRP"),
                                    rx.table.column_header_cell("Discount %"),
                                    rx.table.column_header_cell("Active Price"),
                                    rx.table.column_header_cell("Promo"),
                                    rx.table.column_header_cell("Stock Qty"),
                                    rx.table.column_header_cell("Availability"),
                                )
                            ),
                            rx.table.body(rx.foreach(ShopSenseState.inventory_rows, _inventory_row_fn)),
                            variant="ghost",
                            size="2",
                            width="100%",
                        ),
                        class_name="clean-table-wrap",
                        width="100%",
                    ),
                    width="100%",
                    spacing="4",
                    align="start",
                ),
            ),
            flex="1",
            min_width="0",
        ),
        class_name="exec-split-ops",
    )


def _llm_call_row_fn(row: LLMAuditCallRow) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(row.timestamp_ist, size="1", color="#64748b", white_space="nowrap")),
        rx.table.cell(rx.text(row.use_case, weight="medium", size="2", color="#0f172a", white_space="nowrap")),
        rx.table.cell(rx.text(row.query_detail, size="2", color="#1e293b")),
        rx.table.cell(row.prompt_tokens_str),
        rx.table.cell(row.completion_tokens_str),
        rx.table.cell(rx.text(row.total_tokens_str, weight="bold", size="2", color="#1e40af")),
    )


def render_llm_audit_view() -> rx.Component:
    return rx.vstack(
        rx.box(
            rx.hstack(
                rx.vstack(
                    rx.hstack(
                        rx.icon("activity", size=19, color="#14588a"),
                        rx.text("LLM Token Audit", class_name="clean-page-title"),
                        spacing="2",
                        align="center",
                    ),
                    rx.text(
                        "Unified view of total LLM tokens consumed and token usage per query.",
                        size="2",
                        color="#64748b",
                    ),
                    spacing="1",
                    align="start",
                ),
                rx.spacer(),
                rx.hstack(
                    rx.button(
                        rx.icon("refresh-cw", size=14),
                        rx.text("Refresh"),
                        size="2",
                        class_name="clean-btn-primary",
                        on_click=ShopSenseState.refresh_llm_audit,
                    ),
                    rx.button(
                        rx.icon("trash-2", size=14),
                        rx.text("Clear Logs"),
                        size="2",
                        class_name="clean-btn-pill",
                        on_click=ShopSenseState.clear_llm_audit_logs,
                    ),
                    spacing="2",
                ),
                width="100%",
                align="center",
                wrap="wrap",
            ),
            class_name="clean-panel",
            width="100%",
        ),
        rx.grid(
            metric_card("Total Tokens Consumed", ShopSenseState.llm_audit_total_tokens_str, ShopSenseState.llm_audit_tokens_delta),
            metric_card("Total Queries", ShopSenseState.llm_audit_calls_str, "Unified across all AI use cases"),
            metric_card("Avg Tokens / Query", ShopSenseState.llm_audit_avg_tokens_str, "Prompt + completion tokens"),
            columns=rx.breakpoints(initial="1", sm="3"),
            spacing="3",
            width="100%",
        ),
        rx.cond(
            ~ShopSenseState.llm_audit_has_data,
            rx.callout(
                "No LLM queries recorded yet. Ask a question in AI Chat or Product Q&A and click Refresh.",
                icon="info",
                color_scheme="blue",
                size="2",
            ),
            rx.box(
                rx.table.root(
                    rx.table.header(
                        rx.table.row(
                            rx.table.column_header_cell("Timestamp (IST)"),
                            rx.table.column_header_cell("Use Case"),
                            rx.table.column_header_cell("Query / Details"),
                            rx.table.column_header_cell("Prompt"),
                            rx.table.column_header_cell("Completion"),
                            rx.table.column_header_cell("Tokens Used"),
                        )
                    ),
                    rx.table.body(rx.foreach(ShopSenseState.llm_audit_recent_calls, _llm_call_row_fn)),
                    variant="ghost",
                    size="2",
                    width="100%",
                ),
                class_name="clean-table-wrap",
                width="100%",
            ),
        ),
        width="100%",
        spacing="4",
        align="start",
    )
