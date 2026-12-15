"""Page 1: Bright Commercial E-Commerce Storefront (INR) & Embedded Conversational AI Widget."""

import html
from pathlib import Path
from typing import Any

import streamlit as st

from src.recommender_engine import (
    answer_product_question,
    answer_shopping_assistant,
    filter_skus_by_query,
    recommend_products,
)
from src.vector_store import (
    CATEGORIES,
    clear_shopper_history,
    compute_effective_price,
    format_inr,
    list_catalog_skus,
    record_retail_event,
    record_retail_feedback,
    record_shopper_signal,
)

_APP_ROOT = Path(__file__).resolve().parents[1]


def _resolve_image(image_ref: str) -> str:
    ref = (image_ref or "assets/electronics.svg").strip()
    if ref.startswith(("http://", "https://")):
        return ref
    candidate = _APP_ROOT / ref
    if candidate.is_file():
        return str(candidate)
    return str(_APP_ROOT / "assets" / "electronics.svg")


def _render_product_card(
    sku: dict[str, Any],
    pricing: dict[str, Any],
    card_key: str,
    btn_prefix: str,
    channel_source: str,
    viewed_ids: list[str],
    cart_ids: list[str],
    session_token: str,
    show_rationale: bool = False,
    show_feedback: bool = False,
) -> None:
    sid = sku["sku_id"]
    with st.container(border=True, height="stretch", gap="xxsmall", key=card_key):
        st.image(_resolve_image(sku.get("image_ref", "")), width="stretch", alt=sku["title"])
        title_txt = str(sku.get("title") or "")
        meta_txt = f"{sku.get('brand', '')} · {sku.get('rating', 4.5)}★"
        st.html(f'<div class="ss-card-title" title="{html.escape(title_txt)}">{html.escape(title_txt)}</div>')
        st.html(f'<div class="ss-card-meta">{html.escape(meta_txt)}</div>')

        with st.container(horizontal=True, gap="xxsmall"):
            if pricing["discount_pct"] > 0 and pricing["in_stock"]:
                st.badge(f"{pricing['discount_pct']}% OFF", color="orange")
            st.badge(
                pricing["stock_status"],
                color="red" if not pricing["in_stock"] else ("orange" if pricing["stock_qty"] <= 5 else "green"),
            )

        if pricing["discount_pct"] > 0:
            st.markdown(f"**{format_inr(pricing['final_price_inr'])}** ~~{format_inr(pricing['mrp_inr'])}~~")
        else:
            st.markdown(f"**{format_inr(pricing['final_price_inr'])}**")

        if show_rationale:
            rat_txt = str(sku.get("ai_rationale") or "")
            st.html(f'<div class="ss-card-rationale" title="{html.escape(rat_txt)}">{html.escape(rat_txt)}</div>')

        b1, b2 = st.columns([0.9, 1.1], gap="xxsmall")
        if b1.button("View", width="stretch", key=f"{btn_prefix}_view_{sid}"):
            viewed_ids.append(sid)
            if len(viewed_ids) > 20:
                del viewed_ids[:-20]
            record_shopper_signal("view", sid, session_token, category=sku.get("category", ""))
            record_retail_event("click", sid, sku.get("category", ""), channel_source, pricing["final_price_inr"], session_token)
            st.session_state["retail_detail_sku"] = sid
            st.session_state["retail_detail_channel"] = channel_source
            st.rerun()

        in_cart = sid in cart_ids
        cart_lbl = "Out" if not pricing["in_stock"] else ("In Cart" if in_cart else "Add")
        if b2.button(
            cart_lbl,
            type="primary" if (pricing["in_stock"] and not in_cart) else "secondary",
            width="stretch",
            disabled=(not pricing["in_stock"]) or in_cart,
            key=f"{btn_prefix}_cart_{sid}",
        ):
            cart_ids.append(sid)
            record_retail_event("add_to_cart", sid, sku.get("category", ""), channel_source, pricing["final_price_inr"], session_token)
            st.rerun()

        if show_feedback:
            fb = st.feedback("thumbs", key=f"{btn_prefix}_fb_{sid}")
            if fb is not None and not st.session_state.get(f"rec_fb_saved_{sid}"):
                record_retail_feedback(sid, int(fb), session_token)
                if int(fb) == 0:
                    disliked_list: list[str] = st.session_state.setdefault("retail_disliked_skus", [])
                    if sid not in disliked_list:
                        disliked_list.append(sid)
                    record_shopper_signal("dislike", sid, session_token, category=sku.get("category", ""))
                    st.session_state[f"rec_fb_saved_{sid}"] = True
                    st.rerun()
                st.session_state[f"rec_fb_saved_{sid}"] = True


all_skus = list_catalog_skus()
sku_by_id = {s["sku_id"]: s for s in all_skus}
cart_ids: list[str] = st.session_state.setdefault("retail_cart_skus", [])
viewed_ids: list[str] = st.session_state.setdefault("retail_viewed_skus", [])

# Full-Screen Product Detail + Dedicated Right-Side Q&A View when a product's View button was clicked
active_detail_sid = st.session_state.get("retail_detail_sku")
if active_detail_sid and active_detail_sid in sku_by_id:
    detail_sku = sku_by_id[active_detail_sid]
    detail_pr = compute_effective_price(detail_sku)
    detail_channel = st.session_state.get("retail_detail_channel", "Standard Storefront")

    nav_back, nav_crumb = st.columns([1.1, 3.6], vertical_alignment="center")
    if nav_back.button("← Back to Storefront", type="secondary", width="stretch", key="retail_back_store"):
        st.session_state["retail_detail_sku"] = None
        st.rerun()
    nav_crumb.caption(f"Storefront / {detail_sku.get('category', '')} / **{detail_sku['title']}**")

    d_left, d_right = st.columns([1.3, 1.25], gap="large", vertical_alignment="top")
    with d_left:
        with st.container(border=True, gap="xxsmall", key="retail_detail_card"):
            st.image(_resolve_image(detail_sku.get("image_ref", "")), width="stretch", alt=detail_sku["title"])
            st.caption(
                f"SKU: `{active_detail_sid}` · {detail_sku.get('brand', '')} · "
                f"{detail_sku.get('rating', 4.5)}★ ({detail_sku.get('review_count', 0):,} reviews)"
            )
            st.markdown(f"**{detail_sku['title']}**")
            with st.container(horizontal=True, gap="xxsmall"):
                st.badge(detail_sku.get("category", ""), color="gray")
                if detail_pr["discount_pct"] > 0 and detail_pr["in_stock"]:
                    st.badge(f"{detail_pr['discount_pct']}% OFF {detail_sku.get('promo_label') or ''}".strip(), color="orange")
                st.badge(
                    detail_pr["stock_status"],
                    color="red" if not detail_pr["in_stock"] else ("orange" if detail_pr["stock_qty"] <= 5 else "green"),
                )

            if detail_pr["discount_pct"] > 0:
                st.markdown(
                    f"**{format_inr(detail_pr['final_price_inr'])}** · "
                    f"MRP ~~{format_inr(detail_pr['mrp_inr'])}~~ · Save **{format_inr(detail_pr['savings_inr'])}**"
                )
            else:
                st.markdown(f"**{format_inr(detail_pr['final_price_inr'])}**")

            st.caption(detail_sku.get("description", ""))
            if detail_sku.get("tags"):
                st.caption("Highlights: " + " · ".join(str(t) for t in detail_sku["tags"][:6]))

            already_in = active_detail_sid in cart_ids
            if st.button(
                "Out of Stock" if not detail_pr["in_stock"] else ("Added to Cart" if already_in else "Add to Cart"),
                type="primary" if (detail_pr["in_stock"] and not already_in) else "secondary",
                icon=":material/add_shopping_cart:",
                width="stretch",
                disabled=(not detail_pr["in_stock"]) or already_in,
                key=f"detail_add_cart_{active_detail_sid}",
            ):
                cart_ids.append(active_detail_sid)
                record_retail_event(
                    "add_to_cart",
                    active_detail_sid,
                    detail_sku.get("category", ""),
                    detail_channel,
                    detail_pr["final_price_inr"],
                    "ANON-SHOPPER",
                )
                st.rerun()

    with d_right:
        @st.fragment
        def _render_detail_qa_panel() -> None:
            with st.container(border=True, gap="xsmall", key="retail_detail_qa_panel"):
                st.markdown(f"**Ask About This Product** · {detail_sku['title']}")
                st.caption("Instant AI Q&A grounded in product specs, live stock & INR pricing.")

                quick_prod_qs = [
                    ("Key specs & fit", "Summarize key specs and who this is best suited for"),
                    ("INR deal value?", "Is the current INR price & discount good value?"),
                    ("Stock & highlights", "Check current stock availability and highlights"),
                ]
                picked_pq = None
                with st.container(border=True, key="retail_detail_quick_box", gap="xxsmall"):
                    q_cols = st.columns(len(quick_prod_qs), gap="xxsmall")
                    for q_idx, (q_label, pq) in enumerate(quick_prod_qs):
                        if q_cols[q_idx].button(q_label, width="stretch", key=f"detail_q_{active_detail_sid}_{q_idx}"):
                            picked_pq = pq

                all_chats: dict[str, list[dict[str, Any]]] = st.session_state.setdefault("retail_detail_chats", {})
                sku_msgs: list[dict[str, Any]] = all_chats.setdefault(active_detail_sid, [])

                chat_scroll = st.container(
                    height=270,
                    border=True,
                    autoscroll=True,
                    key=f"detail_chat_scroll_{active_detail_sid}",
                )
                with chat_scroll:
                    if not sku_msgs:
                        st.caption("Ask a question below or pick a quick prompt above — answers scroll here.")
                    for msg in sku_msgs:
                        with st.chat_message(msg["role"]):
                            st.markdown(msg["content"])
                            if msg["role"] == "assistant" and msg.get("mode"):
                                st.caption(f"{msg['mode']} · {msg.get('latency_ms', 0)} ms")

                typed_pq = st.chat_input(
                    f"Ask anything about {detail_sku['title']}...",
                    submit_mode="disable",
                    key=f"detail_chat_in_{active_detail_sid}",
                )
                active_pq = picked_pq or typed_pq
                if active_pq:
                    sku_msgs.append({"role": "user", "content": active_pq})
                    with chat_scroll:
                        with st.chat_message("user"):
                            st.markdown(active_pq)
                        with st.chat_message("assistant"):
                            with st.status(":shimmer[Checking product specs & live INR deal]", type="compact") as box:
                                ans = answer_product_question(active_pq, detail_sku, use_ai=True)
                                box.update(label="Answer ready", state="complete")
                            st.markdown(ans["reply"])
                    sku_msgs.append({
                        "role": "assistant",
                        "content": ans["reply"],
                        "mode": ans["mode"],
                        "latency_ms": ans["latency_ms"],
                    })
                    st.rerun(scope="fragment")

        _render_detail_qa_panel()

    st.stop()

# 1. Clean Storefront Search & Reset Toolbar (Cart & Profile live in the top header)
with st.container(border=True, key="retail_search_bar"):
    s1, s2 = st.columns([3.8, 0.85], vertical_alignment="bottom")
    search_kw = s1.text_input(
        "Search products, brands, or budget",
        placeholder="Search headphones, waterproof shoes, purifier, under ₹4,000...",
        key="retail_search_box",
    )
    if s2.button("Reset", icon=":material/restart_alt:", width="stretch", key="retail_reset_btn"):
        st.session_state["retail_cart_skus"] = []
        st.session_state["retail_viewed_skus"] = []
        st.session_state["retail_recent_searches"] = []
        st.session_state["retail_purchased_skus"] = []
        st.session_state["retail_disliked_skus"] = []
        st.session_state["retail_last_logged_search"] = ""
        st.session_state["retail_chat_history"] = []
        st.session_state["retail_detail_chats"] = {}
        st.session_state["retail_detail_sku"] = None
        st.session_state["retail_impressions_logged"] = False
        clear_shopper_history("ANON-SHOPPER")
        st.rerun()

_cleaned_kw = (search_kw or "").strip()
_recent_searches: list[str] = st.session_state.setdefault("retail_recent_searches", [])
if len(_cleaned_kw) >= 3 and _cleaned_kw != st.session_state.get("retail_last_logged_search"):
    if _cleaned_kw in _recent_searches:
        _recent_searches.remove(_cleaned_kw)
    _recent_searches.insert(0, _cleaned_kw)
    del _recent_searches[8:]
    st.session_state["retail_last_logged_search"] = _cleaned_kw
    record_shopper_signal("search", _cleaned_kw, "ANON-SHOPPER")

selected_pref_cats = list(st.session_state.get("retail_pref_categories") or [])
budget_cap = int(st.session_state.get("retail_budget_inr") or 12000)

anon_session = {
    "session_token": "ANON-SHOPPER",
    "gdpr_consent": True,
    "preferred_categories": selected_pref_cats,
    "budget_max_inr": budget_cap,
    "past_purchases": list(st.session_state.get("retail_purchased_skus") or []),
    "disliked_skus": list(st.session_state.get("retail_disliked_skus") or []),
    "viewed_skus": viewed_ids[-20:],
    "recent_searches": list(_recent_searches),
    "cart_skus": cart_ids,
    "history_hydrated": True,
    "anonymized_note": f"Interested in: {', '.join(selected_pref_cats)}" if selected_pref_cats else "Open exploration",
}

cat_pick = st.segmented_control(
    "Shop by category",
    options=list(CATEGORIES),
    default="All Categories",
    key="retail_cat_filter",
)

# Main Split: Storefront Product Showcase (Left) + Scrollable AI Shopping Assistant (Right)
store_col, right_col = st.columns([2.15, 1.15], gap="medium", vertical_alignment="top")

with store_col:
    # A. Personalized AI Picks Strip
    rec_bundle = recommend_products(
        anonymized_session=anon_session,
        query_text=search_kw or "",
        top_k=3,
        use_ai=False,
    )
    recs = rec_bundle["recommendations"]

    if not st.session_state.get("retail_impressions_logged") and recs:
        for r in recs:
            record_retail_event(
                "impression",
                r["sku_id"],
                r.get("category", "General"),
                "AI Recommendation",
                r["final_price_inr"],
                anon_session["session_token"],
            )
        st.session_state["retail_impressions_logged"] = True

    _has_activity = bool(viewed_ids or _recent_searches or (search_kw or "").strip())
    with st.container(border=True, gap="small", key="retail_ai_rec_box"):
        rh1, rh2 = st.columns([2.1, 1.3], vertical_alignment="center")
        if _has_activity:
            rh1.markdown("#### Welcome back · Picked for you")
            rh1.caption("Personalized from your recent views & searches, ranked by rating & INR savings")
        else:
            rh1.markdown("#### Curated for you")
            rh1.caption("Top-rated in-stock picks matched to your interests & best INR deals")
        with rh2:
            with st.container(horizontal=True, horizontal_alignment="right"):
                st.caption(f"{len(recs)} spotlight pick(s) · {rec_bundle['excluded_out_of_stock']} out-of-stock hidden")

        if not recs:
            if (search_kw or "").strip():
                st.info("No in-stock recommendations match your search constraints (product, brand, or INR price range).")
            else:
                st.info("No in-stock recommendations match your current filter. Adjust stock or promos in **Inventory & Promos API**.")
        else:
            rec_cols = st.columns(min(3, max(1, len(recs))), gap="small")
            for idx, (col, item) in enumerate(zip(rec_cols, recs)):
                with col:
                    _render_product_card(
                        sku=item,
                        pricing=item,
                        card_key=f"rec_card_{idx}",
                        btn_prefix=f"rec_{idx}",
                        channel_source="AI Recommendation",
                        viewed_ids=viewed_ids,
                        cart_ids=cart_ids,
                        session_token=anon_session["session_token"],
                        show_rationale=True,
                        show_feedback=True,
                    )

    # B. Compact Editorial Catalog Grid
    filtered = filter_skus_by_query(
        [s for s in all_skus if not cat_pick or cat_pick == "All Categories" or s.get("category") == cat_pick],
        search_kw or "",
    )
    st.markdown(f"**{cat_pick or 'All Categories'}** · :gray[{len(filtered)} product(s)]")
    if not filtered:
        st.info("No products match that product, brand, or INR price filter.")
    else:
        for row_start in range(0, min(len(filtered), 12), 3):
            row_items = filtered[row_start:row_start + 3]
            grid_cols = st.columns(3, gap="small")
            for col, sku in zip(grid_cols, row_items):
                pr = compute_effective_price(sku)
                with col:
                    _render_product_card(
                        sku=sku,
                        pricing=pr,
                        card_key=f"cat_card_{sku['sku_id']}",
                        btn_prefix="cat",
                        channel_source="Standard Storefront",
                        viewed_ids=viewed_ids,
                        cart_ids=cart_ids,
                        session_token=anon_session["session_token"],
                        show_rationale=False,
                        show_feedback=False,
                    )

with right_col:
    @st.fragment
    def _render_shopping_chat_panel() -> None:
        with st.container(border=True, gap="xsmall", key="retail_chat_panel"):
            st.subheader("AI Shopping Assistant", anchor=False, icon=":material/support_agent:")
            st.caption("Ask about any product, INR budget picks, or live stock checks.")

            quick_qs = [
                "Show waterproof running gear under ₹4,000 in stock",
                "Suggest flash deals matching my interests",
                "Best ANC headphones under ₹12,000",
            ]
            picked_q = None
            with st.container(border=True, key="retail_quick_box", gap="xxsmall"):
                for idx, qq in enumerate(quick_qs):
                    if st.button(qq, width="stretch", key=f"retail_q_{idx}"):
                        picked_q = qq

            chat_msgs: list[dict] = st.session_state.setdefault("retail_chat_history", [])
            chat_scroll = st.container(
                height=390,
                border=True,
                autoscroll=True,
                key="retail_chat_scroll",
            )
            with chat_scroll:
                if not chat_msgs:
                    st.caption("Ask a question below or pick a quick prompt above — answers & Add Cart options scroll here.")
                for c_idx, msg in enumerate(chat_msgs):
                    with st.chat_message(msg["role"]):
                        st.markdown(msg["content"])
                        if msg["role"] == "assistant":
                            for p_idx, prod in enumerate(msg.get("products") or []):
                                sid = prod["sku_id"]
                                already = sid in cart_ids
                                with st.container(border=True, key=f"chat_opt_{c_idx}_{p_idx}_{sid}", gap="xxsmall"):
                                    oc1, oc2 = st.columns([2.15, 0.95], vertical_alignment="center", gap="small")
                                    with oc1:
                                        promo_tag = f" · :orange[{prod['discount_pct']}% OFF]" if prod.get("discount_pct", 0) > 0 else ""
                                        st.markdown(
                                            f"**{prod['title']}**\n\n"
                                            f"**{format_inr(prod['final_price_inr'])}**{promo_tag} · *{prod.get('stock_status', 'In Stock')}*"
                                        )
                                        if prod.get("ai_rationale"):
                                            st.caption(prod["ai_rationale"])
                                    with oc2:
                                        if st.button(
                                            "In Cart" if already else "Add Cart",
                                            type="primary" if not already else "secondary",
                                            icon=":material/add_shopping_cart:",
                                            width="stretch",
                                            disabled=already,
                                            key=f"chat_add_{c_idx}_{p_idx}_{sid}",
                                        ):
                                            cart_ids.append(sid)
                                            record_retail_event(
                                                "add_to_cart",
                                                sid,
                                                prod.get("category", ""),
                                                "AI Recommendation",
                                                prod["final_price_inr"],
                                                anon_session["session_token"],
                                            )
                                            st.rerun()
                            if msg.get("mode"):
                                st.caption(f"{msg['mode']} · {msg.get('latency_ms', 0)} ms")

            typed_q = st.chat_input(
                "Ask e.g. 'running shoes under ₹4000'...",
                submit_mode="disable",
                key="retail_chat_input",
            )
            active_q = picked_q or typed_q

            if active_q:
                chat_msgs.append({"role": "user", "content": active_q})
                with chat_scroll:
                    with st.chat_message("user"):
                        st.markdown(active_q)

                    with st.chat_message("assistant"):
                        with st.status(":shimmer[Checking live INR pricing & inventory]", type="compact") as box:
                            ans = answer_shopping_assistant(
                                question=active_q,
                                anonymized_session=anon_session,
                                use_ai=True,
                            )
                            box.update(label=f"Matched {len(ans['products'])} in-stock SKU(s)", state="complete")
                        st.markdown(ans["reply"])

                chat_msgs.append({
                    "role": "assistant",
                    "content": ans["reply"],
                    "products": ans["products"],
                    "mode": ans["mode"],
                    "latency_ms": ans["latency_ms"],
                })
                st.rerun(scope="fragment")

    _render_shopping_chat_panel()
