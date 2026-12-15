"""UI component builders for ShopSense AI (Reflex Metallic Silver & Sapphire Blue)."""

import reflex as rx

from .state import (
    AssistantMessage,
    AssistantOptionItem,
    CartLineItem,
    DetailQAMessage,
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
            rx.badge(status_text, color_scheme="amber", variant="soft", size="1"),
            rx.badge(status_text, color_scheme="blue", variant="soft", size="1"),
        ),
        rx.badge(status_text, color_scheme="red", variant="soft", size="1"),
    )


def _cart_line_row(line: CartLineItem) -> rx.Component:
    return rx.hstack(
        rx.image(src=line.image_src, width="42px", height="42px", object_fit="contain", border_radius="6px"),
        rx.vstack(
            rx.text(line.title, weight="bold", size="2", color="#1e2430"),
            rx.text(
                f"{line.qty} × {line.unit_price_str} = {line.line_total_str}",
                size="1",
                color="#5b6370",
            ),
            spacing="1",
            align="start",
            flex="1",
        ),
        rx.button(
            "Remove",
            size="1",
            class_name="metal-btn-chrome",
            on_click=lambda: ShopSenseState.remove_from_cart(line.sku_id),
        ),
        width="100%",
        align="center",
        spacing="2",
        padding_y="4px",
        border_bottom="1px solid #e2e6ed",
    )


def _pref_pill_item(cat: str) -> rx.Component:
    is_sel = ShopSenseState.preferred_categories.contains(cat)
    return rx.button(
        cat,
        size="1",
        class_name=rx.cond(is_sel, "metal-btn-primary", "metal-btn-chrome"),
        on_click=lambda: ShopSenseState.toggle_pref_category(cat),
    )


def render_header() -> rx.Component:
    return rx.box(
        rx.html(
            f"""
            <div class="metal-ribbon">
                Winter Sale: Up to 25% OFF &mdash; {ShopSenseState.promo_count} Live Winter Deals Active &middot; Shop With AI Assistance
            </div>
            """
        ),
        rx.hstack(
            # Brand mark + title left
            rx.hstack(
                rx.box("S", class_name="metal-logo-mark"),
                rx.vstack(
                    rx.hstack(
                        rx.text("Shop", weight="bold", size="5", color="#1e2430", trim="both"),
                        rx.text("Sense", weight="bold", size="5", color="#2563eb", trim="both"),
                        rx.badge("AI", color_scheme="gray", variant="surface", size="1"),
                        spacing="1",
                        align="center",
                    ),
                    rx.text(
                        "Curated editorial storefront & AI shopping assistant",
                        size="1",
                        color="#5b6370",
                    ),
                    spacing="1",
                    align="start",
                ),
                spacing="3",
                align="center",
            ),
            rx.spacer(),
            # Cart + Profile (Customer only) + Stakeholder Toggle at extreme right
            rx.hstack(
                rx.cond(
                    ShopSenseState.is_customer,
                    rx.hstack(
                        rx.popover.root(
                            rx.popover.trigger(
                                rx.button(
                                    rx.icon("shopping-cart", size=15),
                                    rx.text(f"Cart ({ShopSenseState.cart_count}) · {ShopSenseState.cart_subtotal_str}"),
                                    size="2",
                                    class_name="metal-btn-chrome",
                                    height="38px",
                                )
                            ),
                            rx.popover.content(
                                rx.vstack(
                                    rx.text("Your Shopping Cart", weight="bold", size="3", color="#1e2430"),
                                    rx.cond(
                                        ShopSenseState.cart_count == 0,
                                        rx.text("Your cart is empty. Click Add on any product.", size="2", color="#5b6370"),
                                        rx.vstack(
                                            rx.foreach(ShopSenseState.cart_lines, _cart_line_row),
                                            rx.hstack(
                                                rx.text("Subtotal:", weight="bold", size="2"),
                                                rx.text(ShopSenseState.cart_subtotal_str, weight="bold", size="2", color="#2563eb"),
                                                spacing="2",
                                            ),
                                            rx.hstack(
                                                rx.button(
                                                    "Clear Cart",
                                                    size="2",
                                                    class_name="metal-btn-chrome",
                                                    flex="1",
                                                    on_click=ShopSenseState.clear_cart,
                                                ),
                                                rx.button(
                                                    "Checkout",
                                                    size="2",
                                                    class_name="metal-btn-primary",
                                                    flex="1",
                                                    on_click=ShopSenseState.checkout_cart,
                                                ),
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
                            ),
                        ),
                        rx.popover.root(
                            rx.popover.trigger(
                                rx.button(
                                    rx.icon("user", size=15),
                                    rx.text(f"Profile ({ShopSenseState.pref_count})"),
                                    size="2",
                                    class_name="metal-btn-chrome",
                                    height="38px",
                                )
                            ),
                            rx.popover.content(
                                rx.vstack(
                                    rx.text("My Shopping Interests", weight="bold", size="3", color="#1e2430"),
                                    rx.text("Categories I'm interested in", size="1", color="#5b6370"),
                                    rx.flex(
                                        rx.foreach(ShopSenseState.profile_categories, _pref_pill_item),
                                        wrap="wrap",
                                        gap="6px",
                                    ),
                                    rx.hstack(
                                        rx.text("Preferred max budget:", size="2", weight="medium"),
                                        rx.text(f"₹{ShopSenseState.budget_max_inr}", size="2", weight="bold", color="#2563eb"),
                                        spacing="2",
                                    ),
                                    rx.slider(
                                        default_value=[12000],
                                        min=1000,
                                        max=25000,
                                        step=500,
                                        width="100%",
                                        on_value_commit=ShopSenseState.set_budget_slider,
                                    ),
                                    width="310px",
                                    spacing="2",
                                ),
                            ),
                        ),
                        spacing="2",
                        align="center",
                    ),
                ),
                # Stakeholder view toggle (Customer | Ops Manager) at exact same height
                rx.hstack(
                    rx.button(
                        "Customer",
                        size="2",
                        height="38px",
                        class_name=rx.cond(ShopSenseState.is_customer, "metal-btn-primary", "metal-btn-chrome"),
                        on_click=lambda: ShopSenseState.set_active_role("Customer"),
                    ),
                    rx.button(
                        "Ops Manager",
                        size="2",
                        height="38px",
                        class_name=rx.cond(ShopSenseState.is_customer, "metal-btn-chrome", "metal-btn-primary"),
                        on_click=lambda: ShopSenseState.set_active_role("Ops Manager"),
                    ),
                    spacing="1",
                    align="center",
                ),
                spacing="3",
                align="center",
            ),
            class_name="metal-brand-row",
            width="100%",
            align="center",
        ),
        rx.cond(
            ShopSenseState.is_customer,
            rx.box(class_name="metal-bottom-bar"),
            rx.box(
                rx.button(
                    rx.hstack(rx.icon("bar-chart-3", size=16), rx.text("AI Performance & Uplift"), spacing="2", align="center"),
                    class_name=rx.cond(ShopSenseState.is_ops_uplift, "metal-nav-tab-active", "metal-nav-tab"),
                    on_click=lambda: ShopSenseState.set_ops_tab("uplift"),
                ),
                rx.button(
                    rx.hstack(rx.icon("package", size=16), rx.text("Inventory & Promos API"), spacing="2", align="center"),
                    class_name=rx.cond(ShopSenseState.is_ops_inventory, "metal-nav-tab-active", "metal-nav-tab"),
                    on_click=lambda: ShopSenseState.set_ops_tab("inventory"),
                ),
                class_name="metal-nav-strip",
            ),
        ),
        class_name="metal-header",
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
            ),
            rx.box(item.title, class_name="metal-card-title", width="100%"),
            rx.box(item.meta_line, class_name="metal-card-meta", width="100%"),
            rx.hstack(
                rx.cond(
                    item.short_discount_badge != "",
                    rx.badge(item.short_discount_badge, color_scheme="amber", variant="soft", size="1"),
                ),
                _stock_badge(item.in_stock, item.low_stock, item.stock_status),
                spacing="1",
                wrap="wrap",
            ),
            rx.hstack(
                rx.text(item.final_price_str, weight="bold", size="2", color="#1e2430"),
                rx.cond(
                    item.has_discount,
                    rx.text(item.mrp_str, size="1", color="#64748b", text_decoration="line-through"),
                ),
                spacing="2",
                align="baseline",
            ),
            rx.box(item.ai_rationale, class_name="metal-card-rationale", width="100%") if show_rationale else rx.fragment(),
            rx.hstack(
                rx.button(
                    "View",
                    size="1",
                    class_name="metal-btn-chrome",
                    flex="1",
                    on_click=lambda: ShopSenseState.view_product(item.sku_id, item.channel_source),
                ),
                rx.button(
                    item.cart_btn_label,
                    size="1",
                    class_name=rx.cond((item.in_stock) & (~item.in_cart), "metal-btn-primary", "metal-btn-chrome"),
                    disabled=(~item.in_stock) | item.in_cart,
                    flex="1.2",
                    on_click=lambda: ShopSenseState.add_to_cart(item.sku_id, item.channel_source),
                ),
                width="100%",
                spacing="2",
            ),
            rx.hstack(
                rx.button(
                    rx.icon("thumbs-up", size=13),
                    size="1",
                    variant="ghost",
                    color_scheme="gray",
                    on_click=lambda: ShopSenseState.give_feedback(item.sku_id, 1),
                ),
                rx.button(
                    rx.icon("thumbs-down", size=13),
                    size="1",
                    variant="ghost",
                    color_scheme="gray",
                    on_click=lambda: ShopSenseState.give_feedback(item.sku_id, 0),
                ),
                spacing="1",
            )
            if show_feedback
            else rx.fragment(),
            spacing="2",
            align="start",
            width="100%",
        ),
        class_name="metal-card",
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
                rx.text(opt.title, weight="bold", size="2", color="#1e2430"),
                rx.hstack(
                    rx.text(opt.final_price_str, weight="bold", size="2", color="#2563eb"),
                    rx.cond(
                        opt.has_discount,
                        rx.badge(f"{opt.discount_pct}% OFF", color_scheme="amber", variant="soft", size="1"),
                    ),
                    rx.text(opt.stock_status, size="1", color="#5b6370"),
                    spacing="2",
                    align="center",
                    wrap="wrap",
                ),
                rx.cond(
                    opt.ai_rationale != "",
                    rx.text(opt.ai_rationale, size="1", color="#5b6370"),
                ),
                spacing="1",
                align="start",
                flex="1",
            ),
            rx.button(
                rx.icon("shopping-cart", size=13),
                rx.cond(opt.in_cart, rx.text("In Cart"), rx.text("Add Cart")),
                size="1",
                class_name=rx.cond(opt.in_cart, "metal-btn-chrome", "metal-btn-primary"),
                disabled=opt.in_cart,
                on_click=lambda: ShopSenseState.add_to_cart(opt.sku_id, "AI Recommendation"),
            ),
            width="100%",
            align="center",
            spacing="2",
        ),
        class_name="metal-chat-option",
        width="100%",
    )


def _assistant_msg_item(msg: AssistantMessage) -> rx.Component:
    return rx.cond(
        msg.role == "user",
        rx.box(
            rx.text(msg.content, size="2", color="#ffffff", weight="medium"),
            background="linear-gradient(180deg, #3b82f6 0%, #2563eb 100%)",
            padding="0.5rem 0.75rem",
            border_radius="10px",
            align_self="flex-end",
            max_width="88%",
            box_shadow="0 2px 5px rgba(37, 99, 235, 0.22)",
        ),
        rx.vstack(
            rx.box(
                rx.markdown(msg.content),
                background="#f1f4f8",
                border="1px solid #cdd4df",
                padding="0.5rem 0.75rem",
                border_radius="10px",
                width="100%",
                font_size="0.87rem",
            ),
            rx.foreach(msg.options, _assistant_option_card),
            rx.cond(
                msg.mode_caption != "",
                rx.text(msg.mode_caption, size="1", color="#64748b"),
            ),
            spacing="2",
            align="start",
            width="100%",
        ),
    )


def _detail_msg_item(msg: DetailQAMessage) -> rx.Component:
    return rx.cond(
        msg.role == "user",
        rx.box(
            rx.text(msg.content, size="2", color="#ffffff", weight="medium"),
            background="linear-gradient(180deg, #3b82f6 0%, #2563eb 100%)",
            padding="0.48rem 0.72rem",
            border_radius="10px",
            align_self="flex-end",
            max_width="88%",
        ),
        rx.vstack(
            rx.box(
                rx.markdown(msg.content),
                background="#f1f4f8",
                border="1px solid #cdd4df",
                padding="0.48rem 0.72rem",
                border_radius="10px",
                width="100%",
                font_size="0.87rem",
            ),
            rx.cond(
                msg.mode_caption != "",
                rx.text(msg.mode_caption, size="1", color="#64748b"),
            ),
            spacing="1",
            align="start",
            width="100%",
        ),
    )


def render_product_detail_view() -> rx.Component:
    d = ShopSenseState.detail_item
    return rx.vstack(
        rx.hstack(
            rx.button(
                rx.icon("arrow-left", size=15),
                rx.text("Back to Storefront"),
                size="2",
                class_name="metal-btn-chrome",
                on_click=ShopSenseState.close_product_detail,
            ),
            rx.text(f"Storefront / {d.category} / {d.title}", size="2", color="#4b5563", weight="medium"),
            width="100%",
            align="center",
            spacing="3",
        ),
        rx.grid(
            # Left Product Showcase Card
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
                    rx.text(d.rating_reviews_line, size="1", color="#5b6370"),
                    rx.text(d.title, weight="bold", size="4", color="#1e2430"),
                    rx.hstack(
                        rx.badge(d.category, color_scheme="gray", variant="soft", size="1"),
                        rx.cond(
                            d.promo_badge_text != "",
                            rx.badge(d.promo_badge_text, color_scheme="amber", variant="soft", size="1"),
                        ),
                        _stock_badge(d.in_stock, d.low_stock, d.stock_status),
                        spacing="1",
                        wrap="wrap",
                    ),
                    rx.hstack(
                        rx.text(d.final_price_str, weight="bold", size="4", color="#1e2430"),
                        rx.cond(
                            d.has_discount,
                            rx.hstack(
                                rx.text(f"MRP {d.mrp_str}", size="2", color="#64748b", text_decoration="line-through"),
                                rx.text(f"Save {d.savings_str}", size="2", weight="bold", color="#2563eb"),
                                spacing="2",
                            ),
                        ),
                        spacing="2",
                        align="baseline",
                    ),
                    rx.text(d.description, size="2", color="#374151"),
                    rx.cond(
                        d.highlights != "",
                        rx.text(f"Highlights: {d.highlights}", size="1", color="#5b6370"),
                    ),
                    rx.button(
                        rx.icon("shopping-cart", size=16),
                        rx.cond(~d.in_stock, rx.text("Out of Stock"), rx.cond(d.in_cart, rx.text("Already in Cart"), rx.text("Add to Cart"))),
                        size="2",
                        width="100%",
                        class_name=rx.cond(d.in_stock & (~d.in_cart), "metal-btn-primary", "metal-btn-chrome"),
                        disabled=(~d.in_stock) | d.in_cart,
                        on_click=lambda: ShopSenseState.add_to_cart(d.sku_id, d.channel_source),
                    ),
                    spacing="2",
                    align="start",
                    width="100%",
                ),
                class_name="metal-panel",
                border_top="3px solid #3b424d",
            ),
            # Right Product Q&A Panel (Fixed scrollable chat area)
            rx.box(
                rx.vstack(
                    rx.text(f"Ask About This Product · {d.title}", weight="bold", size="3", color="#1e2430"),
                    rx.text("Instant AI Q&A grounded in product specs, live stock & INR pricing.", size="1", color="#5b6370"),
                    rx.box(
                        rx.grid(
                            rx.button(
                                "Key specs & fit",
                                size="1",
                                class_name="metal-btn-chrome",
                                width="100%",
                                on_click=lambda: ShopSenseState.ask_detail_question("Summarize key specs and who this is best suited for"),
                            ),
                            rx.button(
                                "INR deal value?",
                                size="1",
                                class_name="metal-btn-chrome",
                                width="100%",
                                on_click=lambda: ShopSenseState.ask_detail_question("Is the current INR price & discount good value?"),
                            ),
                            rx.button(
                                "Stock & highlights",
                                size="1",
                                class_name="metal-btn-chrome",
                                width="100%",
                                on_click=lambda: ShopSenseState.ask_detail_question("Check current stock availability and highlights"),
                            ),
                            columns="3",
                            spacing="2",
                            width="100%",
                        ),
                        class_name="metal-quick-tray",
                        width="100%",
                    ),
                    rx.scroll_area(
                        rx.vstack(
                            rx.cond(
                                ShopSenseState.detail_messages.length() == 0,
                                rx.text("Ask a question below or pick a quick prompt above — answers scroll here.", size="1", color="#64748b"),
                                rx.foreach(ShopSenseState.detail_messages, _detail_msg_item),
                            ),
                            rx.cond(
                                ShopSenseState.detail_busy,
                                rx.hstack(rx.spinner(size="1"), rx.text("Checking product specs & live INR deal...", size="2", color="#2563eb"), spacing="2"),
                            ),
                            spacing="2",
                            width="100%",
                        ),
                        height="270px",
                        type="always",
                        scrollbars="vertical",
                        class_name="metal-scroll-box",
                        width="100%",
                    ),
                    rx.form(
                        rx.hstack(
                            rx.input(
                                placeholder=f"Ask anything about {d.title}...",
                                value=ShopSenseState.detail_input,
                                on_change=ShopSenseState.set_detail_input,
                                flex="1",
                                size="2",
                            ),
                            rx.button(
                                rx.icon("send", size=14),
                                rx.text("Ask"),
                                type="submit",
                                size="2",
                                class_name="metal-btn-primary",
                                disabled=ShopSenseState.detail_busy,
                            ),
                            width="100%",
                            spacing="2",
                        ),
                        on_submit=lambda _fd: ShopSenseState.ask_detail_question(""),
                        width="100%",
                    ),
                    spacing="2",
                    width="100%",
                ),
                class_name="metal-assistant-panel",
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
        class_name=rx.cond(is_active, "metal-btn-primary", "metal-btn-chrome"),
        on_click=lambda: ShopSenseState.set_selected_category(cat),
    )


def render_storefront_view() -> rx.Component:
    return rx.vstack(
        # 1. Search & Reset Toolbar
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
                    rx.button(
                        rx.icon("search", size=14),
                        rx.text("Search"),
                        type="submit",
                        size="2",
                        class_name="metal-btn-primary",
                    ),
                    rx.button(
                        rx.icon("rotate-ccw", size=14),
                        rx.text("Reset"),
                        type="button",
                        size="2",
                        class_name="metal-btn-chrome",
                        on_click=ShopSenseState.reset_session,
                    ),
                    width="100%",
                    spacing="2",
                    align="center",
                ),
                on_submit=lambda _fd: ShopSenseState.submit_search(),
                width="100%",
            ),
            class_name="metal-panel",
            width="100%",
        ),
        # 2. Category Selector Pills
        rx.flex(
            rx.foreach(ShopSenseState.available_categories, _category_tab_btn),
            wrap="wrap",
            gap="6px",
            width="100%",
        ),
        # 3. Main Split: Storefront Showcase (Left) + Scrollable AI Shopping Assistant (Right)
        rx.grid(
            # Left Column (~65%)
            rx.vstack(
                # A. 3-Product Editorial Spotlight Card
                rx.box(
                    rx.vstack(
                        rx.hstack(
                            rx.vstack(
                                rx.cond(
                                    ShopSenseState.has_activity,
                                    rx.text("Welcome back · Picked for you", weight="bold", size="4", color="#1e2430"),
                                    rx.text("Curated for you", weight="bold", size="4", color="#1e2430"),
                                ),
                                rx.cond(
                                    ShopSenseState.has_activity,
                                    rx.text(
                                        "Personalized from your recent views & searches, ranked by rating & INR savings",
                                        size="1",
                                        color="#5b6370",
                                    ),
                                    rx.text(
                                        "Top-rated in-stock picks matched to your interests & best INR deals",
                                        size="1",
                                        color="#5b6370",
                                    ),
                                ),
                                spacing="1",
                                align="start",
                            ),
                            rx.spacer(),
                            rx.text(
                                f"{ShopSenseState.spotlight_count} spotlight pick(s) · {ShopSenseState.excluded_out_of_stock} out-of-stock hidden",
                                size="1",
                                color="#5b6370",
                            ),
                            width="100%",
                            align="center",
                        ),
                        rx.cond(
                            ShopSenseState.spotlight_count == 0,
                            rx.callout(
                                "No in-stock recommendations match your current search constraints (product, brand, or INR price range).",
                                icon="info",
                                color_scheme="blue",
                                size="1",
                            ),
                            rx.grid(
                                rx.foreach(ShopSenseState.spotlight_items, _spotlight_card_fn),
                                columns=rx.breakpoints(initial="1", sm="2", md="3"),
                                spacing="3",
                                width="100%",
                            ),
                        ),
                        spacing="3",
                        width="100%",
                    ),
                    class_name="metal-spotlight",
                    width="100%",
                ),
                # B. Catalog Grid Header + 3-column Product Grid
                rx.hstack(
                    rx.text(ShopSenseState.selected_category, weight="bold", size="3", color="#1e2430"),
                    rx.text(f"· {ShopSenseState.catalog_count} product(s)", size="2", color="#5b6370"),
                    spacing="2",
                    align="baseline",
                ),
                rx.cond(
                    ShopSenseState.catalog_count == 0,
                    rx.callout(
                        "No products match that product, brand, or INR price filter.",
                        icon="info",
                        color_scheme="blue",
                        size="1",
                    ),
                    rx.grid(
                        rx.foreach(ShopSenseState.catalog_items, _catalog_card_fn),
                        columns=rx.breakpoints(initial="1", sm="2", md="3"),
                        spacing="3",
                        width="100%",
                    ),
                ),
                spacing="3",
                width="100%",
            ),
            # Right Column (~35%): Self-Scrolling AI Shopping Assistant
            rx.box(
                rx.vstack(
                    rx.hstack(
                        rx.icon("sparkles", size=18, color="#2563eb"),
                        rx.text("AI Shopping Assistant", weight="bold", size="4", color="#1e2430"),
                        spacing="2",
                        align="center",
                    ),
                    rx.text("Ask about any product, INR budget picks, or live stock checks.", size="1", color="#5b6370"),
                    rx.box(
                        rx.vstack(
                            rx.button(
                                "Show waterproof running gear under ₹4,000 in stock",
                                size="1",
                                width="100%",
                                class_name="metal-btn-chrome",
                                on_click=lambda: ShopSenseState.ask_assistant("Show waterproof running gear under ₹4,000 in stock"),
                            ),
                            rx.button(
                                "Suggest flash deals matching my interests",
                                size="1",
                                width="100%",
                                class_name="metal-btn-chrome",
                                on_click=lambda: ShopSenseState.ask_assistant("Suggest flash deals matching my interests"),
                            ),
                            rx.button(
                                "Best ANC headphones under ₹12,000",
                                size="1",
                                width="100%",
                                class_name="metal-btn-chrome",
                                on_click=lambda: ShopSenseState.ask_assistant("Best ANC headphones under ₹12,000"),
                            ),
                            spacing="1",
                            width="100%",
                        ),
                        class_name="metal-quick-tray",
                        width="100%",
                    ),
                    rx.scroll_area(
                        rx.vstack(
                            rx.cond(
                                ShopSenseState.assistant_messages.length() == 0,
                                rx.text(
                                    "Ask a question below or pick a quick prompt above — answers & Add Cart options scroll here.",
                                    size="1",
                                    color="#64748b",
                                ),
                                rx.foreach(ShopSenseState.assistant_messages, _assistant_msg_item),
                            ),
                            rx.cond(
                                ShopSenseState.assistant_busy,
                                rx.hstack(rx.spinner(size="1"), rx.text("Checking live INR pricing & inventory...", size="2", color="#2563eb"), spacing="2"),
                            ),
                            spacing="2",
                            width="100%",
                        ),
                        height="390px",
                        type="always",
                        scrollbars="vertical",
                        class_name="metal-scroll-box",
                        width="100%",
                    ),
                    rx.form(
                        rx.hstack(
                            rx.input(
                                placeholder="Ask e.g. 'running shoes under ₹4000'...",
                                value=ShopSenseState.assistant_input,
                                on_change=ShopSenseState.set_assistant_input,
                                flex="1",
                                size="2",
                            ),
                            rx.button(
                                rx.icon("send", size=14),
                                rx.text("Ask"),
                                type="submit",
                                size="2",
                                class_name="metal-btn-primary",
                                disabled=ShopSenseState.assistant_busy,
                            ),
                            width="100%",
                            spacing="2",
                        ),
                        on_submit=lambda _fd: ShopSenseState.ask_assistant(""),
                        width="100%",
                    ),
                    spacing="2",
                    width="100%",
                ),
                class_name="metal-assistant-panel",
                width="100%",
            ),
            columns=rx.breakpoints(initial="1", lg="2fr 1.08fr"),
            spacing="4",
            width="100%",
            align_items="start",
        ),
        width="100%",
        spacing="3",
    )


def _metric_box(label: str, value: rx.Var[str], delta: rx.Var[str]) -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.text(label, size="1", weight="medium", color="#5b6370"),
            rx.text(value, size="6", weight="bold", color="#1e2430"),
            rx.text(delta, size="1", color="#2563eb", weight="medium"),
            spacing="1",
            align="start",
        ),
        class_name="metal-metric-card",
        width="100%",
    )


def _event_row_fn(ev: OpsEventRow) -> rx.Component:
    return rx.table.row(
        rx.table.cell(ev.event_type),
        rx.table.cell(ev.sku_id),
        rx.table.cell(ev.category),
        rx.table.cell(ev.channel_source),
        rx.table.cell(ev.price_str),
        rx.table.cell(ev.session_token),
        rx.table.cell(ev.timestamp_utc),
    )


def render_ops_uplift_view() -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.text(
                "Track live recommendation click-through rate (CTR), AI-assisted cart conversion uplift, INR promo revenue, and customer satisfaction directly from ChromaDB logs.",
                size="2",
                color="#4b5563",
                flex="1",
            ),
            rx.button(
                rx.icon("file-text", size=15),
                rx.text("Download Uplift PDF"),
                size="2",
                class_name="metal-btn-primary",
                on_click=ShopSenseState.download_uplift_pdf,
            ),
            width="100%",
            align="center",
            spacing="3",
        ),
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
            rx.box(
                rx.vstack(
                    rx.text("Engagement funnel (Impressions → Clicks → Cart Adds)", weight="bold", size="3", color="#1e2430"),
                    rx.recharts.bar_chart(
                        rx.recharts.bar(data_key="value", fill="#2563eb", radius=[6, 6, 0, 0]),
                        rx.recharts.x_axis(data_key="name"),
                        rx.recharts.y_axis(),
                        rx.recharts.cartesian_grid(stroke_dasharray="3 3", stroke="#cbd5e1"),
                        rx.recharts.graphing_tooltip(),
                        data=ShopSenseState.funnel_chart_data,
                        width="100%",
                        height=260,
                    ),
                    spacing="2",
                    width="100%",
                ),
                class_name="metal-panel",
            ),
            rx.box(
                rx.vstack(
                    rx.text("Engagement by product category", weight="bold", size="3", color="#1e2430"),
                    rx.recharts.pie_chart(
                        rx.recharts.pie(
                            data=ShopSenseState.category_chart_data,
                            data_key="value",
                            name_key="name",
                            cx="50%",
                            cy="50%",
                            inner_radius=55,
                            outer_radius=90,
                            fill="#2563eb",
                            label=True,
                        ),
                        rx.recharts.graphing_tooltip(),
                        width="100%",
                        height=260,
                    ),
                    spacing="2",
                    width="100%",
                ),
                class_name="metal-panel",
            ),
            columns=rx.breakpoints(initial="1", md="2"),
            spacing="3",
            width="100%",
        ),
        rx.box(
            rx.vstack(
                rx.text("Recent customer engagement & feedback events", weight="bold", size="3", color="#1e2430"),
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
                    variant="surface",
                    size="1",
                    width="100%",
                ),
                spacing="2",
                width="100%",
            ),
            class_name="metal-panel",
            width="100%",
        ),
        width="100%",
        spacing="3",
    )


def _inventory_row_fn(row: OpsInventoryRow) -> rx.Component:
    return rx.table.row(
        rx.table.cell(row.sku_id),
        rx.table.cell(row.title),
        rx.table.cell(row.category),
        rx.table.cell(row.mrp_str),
        rx.table.cell(row.discount_str),
        rx.table.cell(row.active_price_str),
        rx.table.cell(row.promo_label),
        rx.table.cell(row.stock_qty),
        rx.table.cell(row.stock_status),
    )


def render_ops_inventory_view() -> rx.Component:
    return rx.vstack(
        rx.text(
            "Simulate real-time inventory management and promotional pricing API updates, or sync live e-commerce feeds in INR (₹).",
            size="2",
            color="#4b5563",
        ),
        rx.grid(
            # Left: Single SKU Update
            rx.box(
                rx.vstack(
                    rx.hstack(rx.icon("sliders-horizontal", size=16), rx.text("Real-time SKU stock & promo API", weight="bold", size="3"), spacing="2", align="center"),
                    rx.select(
                        ShopSenseState.api_sku_options,
                        value=ShopSenseState.api_selected_sku,
                        on_change=ShopSenseState.select_api_sku,
                        width="100%",
                    ),
                    rx.grid(
                        rx.vstack(
                            rx.text("Stock qty (0 = Out)", size="1", color="#5b6370"),
                            rx.input(value=ShopSenseState.api_stock_qty, on_change=ShopSenseState.set_api_stock_qty, width="100%"),
                            spacing="1",
                        ),
                        rx.vstack(
                            rx.text("Discount %", size="1", color="#5b6370"),
                            rx.input(value=ShopSenseState.api_discount_pct, on_change=ShopSenseState.set_api_discount_pct, width="100%"),
                            spacing="1",
                        ),
                        rx.vstack(
                            rx.text("Promo label", size="1", color="#5b6370"),
                            rx.input(value=ShopSenseState.api_promo_label, on_change=ShopSenseState.set_api_promo_label, placeholder="Flash Sale", width="100%"),
                            spacing="1",
                        ),
                        columns="3",
                        spacing="2",
                        width="100%",
                    ),
                    rx.button(
                        rx.icon("refresh-cw", size=14),
                        rx.text("Push live SKU API update"),
                        width="100%",
                        size="2",
                        class_name="metal-btn-primary",
                        on_click=ShopSenseState.push_sku_update,
                    ),
                    spacing="2",
                    width="100%",
                ),
                class_name="metal-panel",
            ),
            # Right: Category Flash Promo
            rx.box(
                rx.vstack(
                    rx.hstack(rx.icon("tag", size=16), rx.text("Category-wide flash promotion", weight="bold", size="3"), spacing="2", align="center"),
                    rx.select(
                        ShopSenseState.profile_categories,
                        value=ShopSenseState.promo_category,
                        on_change=ShopSenseState.set_promo_category,
                        width="100%",
                    ),
                    rx.grid(
                        rx.vstack(
                            rx.text("Campaign discount %", size="1", color="#5b6370"),
                            rx.input(value=ShopSenseState.promo_discount_pct, on_change=ShopSenseState.set_promo_discount_pct, width="100%"),
                            spacing="1",
                        ),
                        rx.vstack(
                            rx.text("Campaign tag", size="1", color="#5b6370"),
                            rx.input(value=ShopSenseState.promo_campaign_tag, on_change=ShopSenseState.set_promo_campaign_tag, width="100%"),
                            spacing="1",
                        ),
                        columns="2",
                        spacing="2",
                        width="100%",
                    ),
                    rx.button(
                        rx.icon("sparkles", size=14),
                        rx.text("Activate category promo"),
                        width="100%",
                        size="2",
                        class_name="metal-btn-primary",
                        on_click=ShopSenseState.apply_promo_campaign,
                    ),
                    spacing="2",
                    width="100%",
                ),
                class_name="metal-panel",
            ),
            columns=rx.breakpoints(initial="1", md="2"),
            spacing="3",
            width="100%",
        ),
        # 2. Catalog Sync Console
        rx.box(
            rx.vstack(
                rx.text("Catalog ingestion & external API sync", weight="bold", size="3", color="#1e2430"),
                rx.hstack(
                    rx.button(
                        "Live Product API (DummyJSON -> INR)",
                        size="1",
                        class_name=rx.cond(ShopSenseState.sync_mode == "Live Product API (DummyJSON -> INR)", "metal-btn-primary", "metal-btn-chrome"),
                        on_click=lambda: ShopSenseState.set_sync_mode("Live Product API (DummyJSON -> INR)"),
                    ),
                    rx.button(
                        "Upload CSV / JSON / ZIP",
                        size="1",
                        class_name=rx.cond(ShopSenseState.sync_mode == "Upload CSV / JSON / ZIP", "metal-btn-primary", "metal-btn-chrome"),
                        on_click=lambda: ShopSenseState.set_sync_mode("Upload CSV / JSON / ZIP"),
                    ),
                    rx.button(
                        "Restore Curated INR Catalog",
                        size="1",
                        class_name=rx.cond(ShopSenseState.sync_mode == "Restore Curated INR Catalog", "metal-btn-primary", "metal-btn-chrome"),
                        on_click=lambda: ShopSenseState.set_sync_mode("Restore Curated INR Catalog"),
                    ),
                    wrap="wrap",
                    spacing="2",
                ),
                rx.cond(
                    ShopSenseState.sync_mode == "Live Product API (DummyJSON -> INR)",
                    rx.hstack(
                        rx.vstack(
                            rx.text("Max SKUs", size="1", color="#5b6370"),
                            rx.input(value=ShopSenseState.dummy_limit, on_change=ShopSenseState.set_dummy_limit, width="110px"),
                            spacing="1",
                        ),
                        rx.checkbox(
                            "Replace existing catalog",
                            checked=ShopSenseState.dummy_replace,
                            on_change=ShopSenseState.set_dummy_replace,
                        ),
                        rx.button(
                            rx.cond(ShopSenseState.ops_busy, rx.spinner(size="1"), rx.icon("refresh-cw", size=14)),
                            rx.text("Sync live products (INR)"),
                            size="2",
                            class_name="metal-btn-primary",
                            disabled=ShopSenseState.ops_busy,
                            on_click=ShopSenseState.sync_live_api,
                        ),
                        spacing="3",
                        align="end",
                        wrap="wrap",
                    ),
                    rx.cond(
                        ShopSenseState.sync_mode == "Upload CSV / JSON / ZIP",
                        rx.vstack(
                            rx.upload(
                                rx.vstack(
                                    rx.icon("upload", size=18),
                                    rx.text("Drop CSV / JSON / ZIP files here or click to select", size="2", color="#4b5563"),
                                    align="center",
                                    spacing="1",
                                ),
                                id="retail_cat_upload",
                                accept={".csv": ["text/csv"], ".json": ["application/json"], ".zip": ["application/zip"]},
                                multiple=True,
                                border="1px dashed #94a3b8",
                                padding="1rem",
                                border_radius="8px",
                                width="100%",
                            ),
                            rx.button(
                                "Index uploaded catalog",
                                size="2",
                                class_name="metal-btn-primary",
                                on_click=ShopSenseState.handle_catalog_upload(rx.upload_files(upload_id="retail_cat_upload")),
                            ),
                            spacing="2",
                            width="100%",
                        ),
                        rx.button(
                            "Reset to curated 12-SKU Indian INR catalog",
                            size="2",
                            class_name="metal-btn-primary",
                            on_click=ShopSenseState.restore_curated_catalog,
                        ),
                    ),
                ),
                spacing="3",
                width="100%",
            ),
            class_name="metal-panel",
            width="100%",
        ),
        # 3. Live Inventory Table
        rx.box(
            rx.vstack(
                rx.text("Live ChromaDB inventory & promotional pricing feed", weight="bold", size="3", color="#1e2430"),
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
                    variant="surface",
                    size="1",
                    width="100%",
                ),
                spacing="2",
                width="100%",
            ),
            class_name="metal-panel",
            width="100%",
        ),
        width="100%",
        spacing="3",
    )
