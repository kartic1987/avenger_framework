"""Reflex application state for ShopSense AI (INR Commercial Storefront & Ops Console)."""

import asyncio
from collections import Counter
from pathlib import Path
import sys
from typing import Any

import pydantic
import reflex as rx

_STUDIO_ROOT = Path(__file__).resolve().parents[1]
_FRAMEWORK_ROOT = Path(__file__).resolve().parents[3]
for _p in (str(_FRAMEWORK_ROOT), str(_STUDIO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.llm_audit import clear_llm_usage, format_timestamp_ist, summarize_llm_usage

from src.catalog_data import DEFAULT_INR_CATALOG
from src.catalog_ingestion import parse_uploaded_catalog_files, sync_live_dummyjson_catalog
from src.exporter import export_retail_uplift_pdf
from src.recommender_engine import (
    answer_product_question,
    answer_shopping_assistant,
    filter_skus_by_query,
    recommend_products,
)
from src.vector_store import (
    CATEGORIES,
    apply_category_promo,
    clear_shopper_history,
    compute_effective_price,
    format_inr,
    get_retail_db_stats,
    list_catalog_skus,
    list_retail_events,
    list_retail_feedback,
    load_shopper_history,
    record_retail_event,
    record_retail_feedback,
    record_shopper_signal,
    save_catalog_skus,
    update_sku_inventory_promo,
)


class _UploadedMemFile:
    """Adapter exposing .name and .getvalue() for parse_uploaded_catalog_files."""

    def __init__(self, name: str, data: bytes):
        self.name = name
        self._data = data

    def getvalue(self) -> bytes:
        return self._data


class ProductCardItem(pydantic.BaseModel):
    sku_id: str = ""
    title: str = ""
    brand: str = ""
    meta_line: str = ""
    rating_reviews_line: str = ""
    category: str = ""
    description: str = ""
    highlights: str = ""
    image_src: str = "/electronics.svg"
    rating_str: str = "4.5"
    review_count_str: str = "0"
    mrp_str: str = "₹0"
    final_price_str: str = "₹0"
    savings_str: str = "₹0"
    final_price_inr: int = 0
    discount_pct: int = 0
    has_discount: bool = False
    promo_badge_text: str = ""
    short_discount_badge: str = ""
    stock_qty: int = 0
    stock_status: str = "In Stock"
    stock_badge_scheme: str = "indigo"
    in_stock: bool = True
    low_stock: bool = False
    in_cart: bool = False
    cart_btn_label: str = "Add"
    ai_rationale: str = ""
    channel_source: str = "Standard Storefront"


class CartLineItem(pydantic.BaseModel):
    sku_id: str = ""
    title: str = ""
    image_src: str = "/electronics.svg"
    qty: int = 1
    unit_price_str: str = "₹0"
    line_total_str: str = "₹0"


class AssistantOptionItem(pydantic.BaseModel):
    sku_id: str = ""
    title: str = ""
    final_price_str: str = "₹0"
    final_price_inr: int = 0
    category: str = ""
    discount_pct: int = 0
    has_discount: bool = False
    stock_status: str = "In Stock"
    ai_rationale: str = ""
    in_cart: bool = False


class AssistantMessage(pydantic.BaseModel):
    role: str = "assistant"
    content: str = ""
    mode_caption: str = ""
    options: list[AssistantOptionItem] = []


class DetailQAMessage(pydantic.BaseModel):
    role: str = "assistant"
    content: str = ""
    mode_caption: str = ""


class OpsInventoryRow(pydantic.BaseModel):
    sku_id: str = ""
    title: str = ""
    category: str = ""
    mrp_str: str = ""
    discount_str: str = ""
    active_price_str: str = ""
    promo_label: str = "—"
    stock_qty: int = 0
    stock_status: str = ""


class OpsEventRow(pydantic.BaseModel):
    event_type: str = ""
    sku_id: str = ""
    category: str = ""
    channel_source: str = ""
    price_str: str = ""
    session_token: str = ""
    timestamp_utc: str = ""


class LLMAuditCallRow(pydantic.BaseModel):
    timestamp_ist: str = ""
    use_case: str = ""
    query_detail: str = ""
    prompt_tokens_str: str = "0"
    completion_tokens_str: str = "0"
    total_tokens_str: str = "0"


def _resolve_img_src(image_ref: str) -> str:
    ref = (image_ref or "assets/electronics.svg").strip()
    if ref.startswith(("http://", "https://", "/")):
        return ref
    return f"/{Path(ref).name}"


def _build_card_item(
    sku: dict[str, Any],
    cart_set: set[str],
    channel_source: str,
    pricing_override: dict[str, Any] | None = None,
) -> ProductCardItem:
    pr = pricing_override or compute_effective_price(sku)
    sid = str(sku.get("sku_id") or "")
    in_cart = sid in cart_set
    in_stock = bool(pr.get("in_stock"))
    disc = int(pr.get("discount_pct") or 0)
    promo_lbl = str(sku.get("promo_label") or "").strip()
    promo_badge = f"{disc}% OFF {promo_lbl}".strip() if (disc > 0 and in_stock) else ""
    tags = sku.get("tags") or []
    brand = str(sku.get("brand") or "")
    rating_s = f"{float(sku.get('rating') or 4.5):.1f}"
    rev_s = f"{int(sku.get('review_count') or 0):,}"
    stock_qty = int(pr["stock_qty"])
    stock_scheme = "red" if not in_stock else ("amber" if stock_qty <= 5 else "indigo")
    return ProductCardItem(
        sku_id=sid,
        title=str(sku.get("title") or ""),
        brand=brand,
        meta_line=f"{brand} · {rating_s}★",
        rating_reviews_line=f"SKU: {sid} · {brand} · {rating_s}★ ({rev_s} reviews)",
        category=str(sku.get("category") or ""),
        description=str(sku.get("description") or ""),
        highlights=" · ".join(str(t) for t in tags[:6]),
        image_src=_resolve_img_src(str(sku.get("image_ref") or "")),
        rating_str=rating_s,
        review_count_str=rev_s,
        mrp_str=format_inr(pr["mrp_inr"]),
        final_price_str=format_inr(pr["final_price_inr"]),
        savings_str=format_inr(pr["savings_inr"]),
        final_price_inr=int(pr["final_price_inr"]),
        discount_pct=disc,
        has_discount=disc > 0,
        promo_badge_text=promo_badge,
        short_discount_badge=f"{disc}% OFF" if (disc > 0 and in_stock) else "",
        stock_qty=stock_qty,
        stock_status=str(pr["stock_status"]),
        stock_badge_scheme=stock_scheme,
        in_stock=in_stock,
        low_stock=bool(in_stock and stock_qty <= 5),
        in_cart=in_cart,
        cart_btn_label="Out" if not in_stock else ("In Cart" if in_cart else "Add"),
        ai_rationale=str(sku.get("ai_rationale") or ""),
        channel_source=channel_source,
    )


def _scroll_chat_script(container_id: str):
    """Scroll a chat container smoothly to the newest bottom message across render frames."""
    return rx.call_script(
        f"(function(){{var run=function(){{var el=document.getElementById('{container_id}');"
        f"if(el){{el.scrollTop=el.scrollHeight;}}}};run();requestAnimationFrame(run);setTimeout(run,60);setTimeout(run,180);}})();"
    )


class ShopSenseState(rx.State):
    """Unified reactive state for Customer Storefront, Product Q&A, and Ops Console."""

    # Stakeholder & navigation
    active_role: str = "Customer"
    ops_tab: str = "uplift"  # "uplift" | "inventory"

    # Session & personalization
    memory_loaded: bool = False
    impressions_logged: bool = False
    cart_skus: list[str] = []
    viewed_skus: list[str] = []
    recent_searches: list[str] = []
    purchased_skus: list[str] = []
    disliked_skus: list[str] = []
    preferred_categories: list[str] = ["Footwear & Apparel", "Electronics"]
    budget_max_inr: int = 12000

    # Storefront filter & product detail
    search_query: str = ""
    last_logged_search: str = ""
    selected_category: str = "All Categories"
    detail_sku_id: str = ""
    detail_channel: str = "Standard Storefront"

    # Spotlight & catalog view data
    promo_count: int = 0
    excluded_out_of_stock: int = 0
    spotlight_items: list[ProductCardItem] = []
    catalog_items: list[ProductCardItem] = []

    # Assistant & detail Q&A state
    assistant_input: str = ""
    assistant_busy: bool = False
    assistant_open: bool = False
    assistant_fullscreen: bool = False
    assistant_messages: list[AssistantMessage] = []
    detail_input: str = ""
    detail_busy: bool = False
    detail_chats: dict[str, list[dict[str, str]]] = {}

    # Ops analytics
    ctr_str: str = "0.0%"
    ctr_delta: str = "0 clicks / 0 views"
    ai_conv_str: str = "0.0%"
    ai_conv_delta: str = "0 AI vs 0 standard carts"
    ai_cart_inr_str: str = "₹0"
    active_promo_skus_delta: str = "0 active promo SKUs"
    csat_str: str = "—"
    csat_delta: str = "0 rating(s) recorded"
    funnel_chart_data: list[dict[str, Any]] = []
    category_chart_data: list[dict[str, Any]] = []
    recent_events: list[OpsEventRow] = []

    # Ops inventory & sync controls
    inventory_rows: list[OpsInventoryRow] = []
    api_sku_options: list[str] = []
    api_selected_sku: str = ""
    api_stock_qty: str = "0"
    api_discount_pct: str = "0"
    api_promo_label: str = ""

    promo_category: str = "Electronics"
    promo_discount_pct: str = "25"
    promo_campaign_tag: str = "Festive Flash Deal"

    sync_mode: str = "Live Product API (DummyJSON -> INR)"
    dummy_limit: str = "24"
    dummy_replace: bool = False
    ops_busy: bool = False

    # LLM Token Audit screen state
    llm_audit_total_tokens_str: str = "0"
    llm_audit_tokens_delta: str = "Prompt: 0 · Completion: 0"
    llm_audit_calls_str: str = "0"
    llm_audit_avg_tokens_str: str = "0"
    llm_audit_has_data: bool = False
    llm_audit_recent_calls: list[LLMAuditCallRow] = []

    @rx.var
    def is_customer(self) -> bool:
        return self.active_role == "Customer"

    @rx.var
    def is_ops_manager(self) -> bool:
        return self.active_role == "Ops Manager"

    @rx.var
    def is_llm_audit(self) -> bool:
        return self.active_role == "LLM Audit"

    @rx.var
    def is_ops_uplift(self) -> bool:
        return self.active_role == "Ops Manager" and self.ops_tab == "uplift"

    @rx.var
    def is_ops_inventory(self) -> bool:
        return self.active_role == "Ops Manager" and self.ops_tab == "inventory"

    @rx.var
    def has_detail_open(self) -> bool:
        return bool(self.detail_sku_id)

    @rx.var
    def has_activity(self) -> bool:
        return bool(self.viewed_skus or self.recent_searches or self.search_query.strip())

    @rx.var
    def cart_count(self) -> int:
        return len(self.cart_skus)

    @rx.var
    def pref_count(self) -> int:
        return len(self.preferred_categories)

    @rx.var
    def cart_subtotal_str(self) -> str:
        skus = {s["sku_id"]: s for s in list_catalog_skus()}
        total = sum(compute_effective_price(skus[sid])["final_price_inr"] for sid in self.cart_skus if sid in skus)
        return format_inr(total)

    @rx.var
    def cart_lines(self) -> list[CartLineItem]:
        if not self.cart_skus:
            return []
        sku_map = {s["sku_id"]: s for s in list_catalog_skus()}
        counts = Counter(self.cart_skus)
        out: list[CartLineItem] = []
        for sid, qty in counts.items():
            sku = sku_map.get(sid)
            if not sku:
                continue
            pr = compute_effective_price(sku)
            unit_p = int(pr["final_price_inr"])
            out.append(
                CartLineItem(
                    sku_id=sid,
                    title=str(sku.get("title") or ""),
                    image_src=_resolve_img_src(str(sku.get("image_ref") or "")),
                    qty=int(qty),
                    unit_price_str=format_inr(unit_p),
                    line_total_str=format_inr(qty * unit_p),
                )
            )
        return out

    @rx.var
    def detail_item(self) -> ProductCardItem:
        if not self.detail_sku_id:
            return ProductCardItem()
        sku_map = {s["sku_id"]: s for s in list_catalog_skus()}
        sku = sku_map.get(self.detail_sku_id)
        if not sku:
            return ProductCardItem()
        return _build_card_item(sku, set(self.cart_skus), self.detail_channel)

    @rx.var
    def detail_messages(self) -> list[DetailQAMessage]:
        raw_list = self.detail_chats.get(self.detail_sku_id, [])
        return [
            DetailQAMessage(
                role=str(m.get("role") or "assistant"),
                content=str(m.get("content") or ""),
                mode_caption=str(m.get("mode_caption") or ""),
            )
            for m in raw_list
        ]

    @rx.var
    def spotlight_count(self) -> int:
        return len(self.spotlight_items)

    @rx.var
    def catalog_count(self) -> int:
        return len(self.catalog_items)

    @rx.var
    def available_categories(self) -> list[str]:
        return list(CATEGORIES)

    @rx.var
    def profile_categories(self) -> list[str]:
        return list(CATEGORIES)[1:]

    def _anonymized_session(self) -> dict[str, Any]:
        pref_str = ", ".join(self.preferred_categories)
        return {
            "session_token": "ANON-SHOPPER",
            "gdpr_consent": True,
            "preferred_categories": list(self.preferred_categories),
            "budget_max_inr": int(self.budget_max_inr),
            "past_purchases": list(self.purchased_skus),
            "disliked_skus": list(self.disliked_skus),
            "viewed_skus": list(self.viewed_skus)[-20:],
            "recent_searches": list(self.recent_searches),
            "cart_skus": list(self.cart_skus),
            "history_hydrated": True,
            "anonymized_note": f"Interested in: {pref_str}" if pref_str else "Open exploration",
        }

    def _ensure_seeded(self) -> None:
        stats = get_retail_db_stats()
        if stats["skus"] == 0:
            save_catalog_skus(DEFAULT_INR_CATALOG)
        if stats["events"] == 0:
            for sid, cat, price in (
                ("SKU-FW-201", "Footwear & Apparel", 2799),
                ("SKU-EL-101", "Electronics", 3749),
                ("SKU-EL-102", "Fitness & Wearables", 4399),
                ("SKU-AC-401", "Travel & Accessories", 1799),
            ):
                record_retail_event("impression", sid, cat, "AI Recommendation", price, "ANON-4210")
            record_retail_event("click", "SKU-FW-201", "Footwear & Apparel", "AI Recommendation", 2799, "ANON-4210")
            record_retail_event("add_to_cart", "SKU-FW-201", "Footwear & Apparel", "AI Recommendation", 2799, "ANON-4210")
            record_retail_event("impression", "SKU-HM-302", "Home & Living", "Standard Storefront", 1444, "ANON-4210")

    def _refresh_storefront(self) -> None:
        all_skus = list_catalog_skus()
        cart_set = set(self.cart_skus)
        self.promo_count = sum(
            1 for s in all_skus if int(s.get("discount_pct") or 0) > 0 and int(s.get("stock_qty") or 0) > 0
        )

        rec_bundle = recommend_products(
            anonymized_session=self._anonymized_session(),
            query_text=self.search_query or "",
            top_k=3,
            use_ai=False,
        )
        self.excluded_out_of_stock = int(rec_bundle["excluded_out_of_stock"])
        recs = rec_bundle["recommendations"]
        self.spotlight_items = [
            _build_card_item(item, cart_set, "AI Recommendation", pricing_override=item) for item in recs
        ]

        if not self.impressions_logged and recs:
            for r in recs:
                record_retail_event(
                    "impression",
                    r["sku_id"],
                    r.get("category", "General"),
                    "AI Recommendation",
                    r["final_price_inr"],
                    "ANON-SHOPPER",
                )
            self.impressions_logged = True

        cat_scoped = [
            s
            for s in all_skus
            if not self.selected_category or self.selected_category == "All Categories" or s.get("category") == self.selected_category
        ]
        filtered = filter_skus_by_query(cat_scoped, self.search_query or "")
        self.catalog_items = [
            _build_card_item(s, cart_set, "Standard Storefront") for s in filtered[:12]
        ]

        # Refresh assistant option cart flags
        updated_msgs: list[AssistantMessage] = []
        for msg in self.assistant_messages:
            if msg.role == "assistant" and msg.options:
                new_opts = [
                    opt.model_copy(update={"in_cart": opt.sku_id in cart_set})
                    for opt in msg.options
                ]
                updated_msgs.append(msg.model_copy(update={"options": new_opts}))
            else:
                updated_msgs.append(msg)
        self.assistant_messages = updated_msgs

    def _refresh_ops(self) -> None:
        skus = list_catalog_skus()
        events = list_retail_events()
        feedback = list_retail_feedback()

        impressions = sum(1 for e in events if e.get("event_type") == "impression")
        clicks = sum(1 for e in events if e.get("event_type") == "click")
        ai_carts = sum(
            1 for e in events if e.get("event_type") == "add_to_cart" and e.get("channel_source") == "AI Recommendation"
        )
        std_carts = sum(
            1 for e in events if e.get("event_type") == "add_to_cart" and e.get("channel_source") != "AI Recommendation"
        )
        ai_cart_inr = sum(
            int(e.get("price_inr") or 0)
            for e in events
            if e.get("event_type") == "add_to_cart" and e.get("channel_source") == "AI Recommendation"
        )

        ctr_pct = round((clicks / max(1, impressions)) * 100.0, 1) if impressions else 0.0
        ai_conv_pct = round((ai_carts / max(1, impressions)) * 100.0, 1) if impressions else 0.0
        pos_fb = sum(1 for f in feedback if int(f.get("rating", 0)) > 0)
        promo_active = sum(1 for s in skus if int(s.get("discount_pct") or 0) > 0)

        self.ctr_str = f"{ctr_pct}%"
        self.ctr_delta = f"{clicks} clicks / {impressions} views"
        self.ai_conv_str = f"{ai_conv_pct}%"
        self.ai_conv_delta = f"{ai_carts} AI vs {std_carts} standard carts"
        self.ai_cart_inr_str = format_inr(ai_cart_inr)
        self.active_promo_skus_delta = f"{promo_active} active promo SKUs"
        self.csat_str = f"{round(pos_fb / len(feedback) * 100.0, 0):.0f}%" if feedback else "—"
        self.csat_delta = f"{len(feedback)} rating(s) recorded"

        self.funnel_chart_data = [
            {"name": "AI Impressions", "value": impressions},
            {"name": "Product Views", "value": clicks},
            {"name": "AI Cart Adds", "value": ai_carts},
            {"name": "Std Cart Adds", "value": std_carts},
        ]
        cat_counts = Counter(str(e.get("category") or "General") for e in events)
        self.category_chart_data = [{"name": k, "value": int(v)} for k, v in cat_counts.items()]
        self.recent_events = [
            OpsEventRow(
                event_type=str(e.get("event_type") or ""),
                sku_id=str(e.get("sku_id") or ""),
                category=str(e.get("category") or ""),
                channel_source=str(e.get("channel_source") or ""),
                price_str=format_inr(e.get("price_inr") or 0),
                session_token=str(e.get("session_token") or ""),
                timestamp_utc=str(e.get("timestamp_utc") or ""),
            )
            for e in events[:20]
        ]

        inv_rows: list[OpsInventoryRow] = []
        sku_opts: list[str] = []
        for s in skus:
            pr = compute_effective_price(s)
            sid = str(s.get("sku_id") or "")
            sku_opts.append(sid)
            inv_rows.append(
                OpsInventoryRow(
                    sku_id=sid,
                    title=str(s.get("title") or ""),
                    category=str(s.get("category") or ""),
                    mrp_str=format_inr(pr["mrp_inr"]),
                    discount_str=f"{pr['discount_pct']}%",
                    active_price_str=format_inr(pr["final_price_inr"]),
                    promo_label=str(s.get("promo_label") or "—"),
                    stock_qty=int(pr["stock_qty"]),
                    stock_status=str(pr["stock_status"]),
                )
            )
        self.inventory_rows = inv_rows
        self.api_sku_options = sku_opts
        if skus and (not self.api_selected_sku or self.api_selected_sku not in sku_opts):
            first = skus[0]
            self.api_selected_sku = str(first.get("sku_id") or "")
            self.api_stock_qty = str(int(first.get("stock_qty") or 0))
            self.api_discount_pct = str(int(first.get("discount_pct") or 0))
            self.api_promo_label = str(first.get("promo_label") or "")

    def _refresh_llm_audit(self) -> None:
        summary = summarize_llm_usage(studio=None)
        self.llm_audit_total_tokens_str = f"{summary['total_tokens']:,}"
        self.llm_audit_tokens_delta = f"Prompt: {summary['prompt_tokens']:,} · Completion: {summary['completion_tokens']:,}"
        self.llm_audit_calls_str = f"{summary['total_calls']:,}"
        self.llm_audit_avg_tokens_str = f"{summary['avg_tokens_per_call']:,}"
        self.llm_audit_has_data = bool(summary["total_calls"] > 0)
        self.llm_audit_recent_calls = [
            LLMAuditCallRow(
                timestamp_ist=format_timestamp_ist(str(c.get("timestamp_utc") or c.get("timestamp_ist") or "")),
                use_case=str(c.get("use_case") or ""),
                query_detail=str(c.get("query_detail") or c.get("prompt_preview") or "—"),
                prompt_tokens_str=f"{int(c.get('prompt_tokens') or 0):,}",
                completion_tokens_str=f"{int(c.get('completion_tokens') or 0):,}",
                total_tokens_str=f"{int(c.get('total_tokens') or 0):,}",
            )
            for c in summary["recent_calls"]
        ]

    @rx.event
    def init_app(self) -> None:
        self._ensure_seeded()
        if not self.memory_loaded:
            hist = load_shopper_history("ANON-SHOPPER")
            self.viewed_skus = list(hist["viewed_skus"])
            self.recent_searches = list(hist["recent_searches"])
            self.purchased_skus = list(hist["past_purchases"])
            self.disliked_skus = list(hist["disliked_skus"])
            self.memory_loaded = True
        self._refresh_storefront()
        self._refresh_ops()
        self._refresh_llm_audit()

    @rx.event
    def set_active_role(self, role: str) -> None:
        if role in ("Customer", "Ops Manager", "LLM Audit"):
            self.active_role = role
            if role == "Customer":
                self.detail_sku_id = ""
                self._refresh_storefront()
            elif role == "LLM Audit":
                self.assistant_open = False
                self._refresh_llm_audit()
            else:
                self.assistant_open = False
                self._refresh_ops()

    @rx.event
    def refresh_llm_audit(self) -> None:
        self._refresh_llm_audit()

    @rx.event
    def clear_llm_audit_logs(self):
        removed = clear_llm_usage(studio=None)
        self._refresh_llm_audit()
        return rx.toast.info(f"Cleared {removed} LLM token audit record(s).")

    @rx.event
    def set_ops_tab(self, tab: str) -> None:
        if tab in ("uplift", "inventory"):
            self.ops_tab = tab
            self._refresh_ops()

    @rx.event
    def set_search_query(self, val: str) -> None:
        self.search_query = val
        self._refresh_storefront()

    @rx.event
    def submit_search(self) -> None:
        cleaned = (self.search_query or "").strip()
        if len(cleaned) >= 3 and cleaned != self.last_logged_search:
            searches = [x for x in self.recent_searches if x != cleaned]
            searches.insert(0, cleaned)
            self.recent_searches = searches[:8]
            self.last_logged_search = cleaned
            record_shopper_signal("search", cleaned, "ANON-SHOPPER")
        self._refresh_storefront()

    @rx.event
    def set_selected_category(self, category: str) -> None:
        self.selected_category = category or "All Categories"
        self._refresh_storefront()

    @rx.event
    def toggle_pref_category(self, category: str) -> None:
        cur = list(self.preferred_categories)
        if category in cur:
            cur.remove(category)
        else:
            cur.append(category)
        self.preferred_categories = cur
        self._refresh_storefront()

    @rx.event
    def set_budget_slider(self, values: list[int | float]) -> None:
        if values:
            self.budget_max_inr = int(values[0])
            self._refresh_storefront()

    @rx.event
    def reset_session(self):
        self.cart_skus = []
        self.viewed_skus = []
        self.recent_searches = []
        self.purchased_skus = []
        self.disliked_skus = []
        self.search_query = ""
        self.last_logged_search = ""
        self.assistant_messages = []
        self.detail_chats = {}
        self.detail_sku_id = ""
        self.impressions_logged = False
        clear_shopper_history("ANON-SHOPPER")
        self._refresh_storefront()
        return rx.toast.info("Session cleared — cold-start recommendations restored.")

    @rx.event
    def view_product(self, sku_id: str, channel_source: str) -> None:
        sku_map = {s["sku_id"]: s for s in list_catalog_skus()}
        sku = sku_map.get(sku_id)
        if not sku:
            return
        pr = compute_effective_price(sku)
        views = list(self.viewed_skus) + [sku_id]
        self.viewed_skus = views[-20:]
        record_shopper_signal("view", sku_id, "ANON-SHOPPER", category=str(sku.get("category") or ""))
        record_retail_event("click", sku_id, str(sku.get("category") or ""), channel_source, pr["final_price_inr"], "ANON-SHOPPER")
        self.detail_sku_id = sku_id
        self.detail_channel = channel_source

    @rx.event
    def close_product_detail(self) -> None:
        self.detail_sku_id = ""
        self._refresh_storefront()

    @rx.event
    def add_to_cart(self, sku_id: str, channel_source: str):
        if sku_id in self.cart_skus:
            return
        sku_map = {s["sku_id"]: s for s in list_catalog_skus()}
        sku = sku_map.get(sku_id)
        if not sku:
            return
        pr = compute_effective_price(sku)
        if not pr["in_stock"]:
            return
        self.cart_skus = list(self.cart_skus) + [sku_id]
        record_retail_event(
            "add_to_cart",
            sku_id,
            str(sku.get("category") or ""),
            channel_source,
            pr["final_price_inr"],
            "ANON-SHOPPER",
        )
        self._refresh_storefront()
        return rx.toast.success(f"Added {sku['title']} to cart")

    @rx.event
    def remove_from_cart(self, sku_id: str) -> None:
        self.cart_skus = [x for x in self.cart_skus if x != sku_id]
        self._refresh_storefront()

    @rx.event
    def clear_cart(self) -> None:
        self.cart_skus = []
        self._refresh_storefront()

    @rx.event
    def checkout_cart(self):
        if not self.cart_skus:
            return
        past = list(self.purchased_skus)
        for psid in self.cart_skus:
            if psid not in past:
                past.append(psid)
            record_shopper_signal("purchase", psid, "ANON-SHOPPER")
        self.purchased_skus = past
        self.cart_skus = []
        self._refresh_storefront()
        return rx.toast.success("Demo checkout completed!")

    @rx.event
    def give_feedback(self, sku_id: str, rating: int):
        record_retail_feedback(sku_id, int(rating), "ANON-SHOPPER")
        if int(rating) == 0:
            disliked = list(self.disliked_skus)
            if sku_id not in disliked:
                disliked.append(sku_id)
            self.disliked_skus = disliked
            record_shopper_signal("dislike", sku_id, "ANON-SHOPPER")
            self._refresh_storefront()
            return rx.toast.info("Feedback recorded — updating recommendations.")
        return rx.toast.success("Thanks for your feedback!")

    @rx.event
    def set_assistant_input(self, val: str) -> None:
        self.assistant_input = val

    @rx.event
    def open_assistant(self):
        self.assistant_open = True
        return _scroll_chat_script("shopsense-chat-scroll")

    @rx.event
    def toggle_assistant(self):
        self.assistant_open = not self.assistant_open
        if self.assistant_open:
            return _scroll_chat_script("shopsense-chat-scroll")
        self.assistant_fullscreen = False

    @rx.event
    def close_assistant(self) -> None:
        self.assistant_open = False
        self.assistant_fullscreen = False

    @rx.event
    def toggle_assistant_fullscreen(self):
        self.assistant_fullscreen = not self.assistant_fullscreen
        return _scroll_chat_script("shopsense-chat-scroll")

    @rx.event
    def clear_assistant_chat(self) -> None:
        self.assistant_messages = []

    @rx.event
    def clear_detail_chat(self) -> None:
        if self.detail_sku_id and self.detail_sku_id in self.detail_chats:
            chats = dict(self.detail_chats)
            chats.pop(self.detail_sku_id, None)
            self.detail_chats = chats

    @rx.event
    async def ask_assistant(self, prompt_text: str = ""):
        q = (prompt_text or self.assistant_input or "").strip()
        if not q or self.assistant_busy:
            return
        self.assistant_input = ""
        self.assistant_busy = True
        msgs = list(self.assistant_messages)
        msgs.append(AssistantMessage(role="user", content=q))
        self.assistant_messages = msgs
        yield
        yield _scroll_chat_script("shopsense-chat-scroll")

        try:
            ans = await asyncio.to_thread(
                answer_shopping_assistant,
                q,
                self._anonymized_session(),
                True,
            )
            cart_set = set(self.cart_skus)
            opts = [
                AssistantOptionItem(
                    sku_id=str(p["sku_id"]),
                    title=str(p["title"]),
                    final_price_str=format_inr(p["final_price_inr"]),
                    final_price_inr=int(p["final_price_inr"]),
                    category=str(p.get("category") or ""),
                    discount_pct=int(p.get("discount_pct") or 0),
                    has_discount=int(p.get("discount_pct") or 0) > 0,
                    stock_status=str(p.get("stock_status") or "In Stock"),
                    ai_rationale=str(p.get("ai_rationale") or ""),
                    in_cart=str(p["sku_id"]) in cart_set,
                )
                for p in (ans.get("products") or [])
            ]
            msgs = list(self.assistant_messages)
            msgs.append(
                AssistantMessage(
                    role="assistant",
                    content=str(ans["reply"]),
                    mode_caption=f"{ans['mode']} · {ans['latency_ms']} ms",
                    options=opts,
                )
            )
            self.assistant_messages = msgs
        finally:
            self.assistant_busy = False
        yield _scroll_chat_script("shopsense-chat-scroll")

    @rx.event
    def set_detail_input(self, val: str) -> None:
        self.detail_input = val

    @rx.event
    async def ask_detail_question(self, prompt_text: str = ""):
        sid = self.detail_sku_id
        q = (prompt_text or self.detail_input or "").strip()
        if not sid or not q or self.detail_busy:
            return
        sku_map = {s["sku_id"]: s for s in list_catalog_skus()}
        sku = sku_map.get(sid)
        if not sku:
            return

        self.detail_input = ""
        self.detail_busy = True
        chats = dict(self.detail_chats)
        sku_msgs = list(chats.get(sid, []))
        sku_msgs.append({"role": "user", "content": q, "mode_caption": ""})
        chats[sid] = sku_msgs
        self.detail_chats = chats
        yield
        yield _scroll_chat_script("shopsense-detail-chat-scroll")

        try:
            ans = await asyncio.to_thread(answer_product_question, q, sku, True)
            chats = dict(self.detail_chats)
            sku_msgs = list(chats.get(sid, []))
            sku_msgs.append(
                {
                    "role": "assistant",
                    "content": str(ans["reply"]),
                    "mode_caption": f"{ans['mode']} · {ans['latency_ms']} ms",
                }
            )
            chats[sid] = sku_msgs
            self.detail_chats = chats
        finally:
            self.detail_busy = False
        yield _scroll_chat_script("shopsense-detail-chat-scroll")

    @rx.event
    def download_uplift_pdf(self):
        skus = list_catalog_skus()
        events = list_retail_events()
        feedback = list_retail_feedback()
        pdf_bytes = export_retail_uplift_pdf(skus, events, feedback)
        return rx.download(
            data=pdf_bytes,
            filename="shopsense_retail_uplift_report.pdf",
            mime_type="application/pdf",
        )

    @rx.event
    def select_api_sku(self, sid: str) -> None:
        self.api_selected_sku = sid
        sku_map = {s["sku_id"]: s for s in list_catalog_skus()}
        cur = sku_map.get(sid)
        if cur:
            self.api_stock_qty = str(int(cur.get("stock_qty") or 0))
            self.api_discount_pct = str(int(cur.get("discount_pct") or 0))
            self.api_promo_label = str(cur.get("promo_label") or "")

    @rx.event
    def set_api_stock_qty(self, val: str) -> None:
        self.api_stock_qty = val

    @rx.event
    def set_api_discount_pct(self, val: str) -> None:
        self.api_discount_pct = val

    @rx.event
    def set_api_promo_label(self, val: str) -> None:
        self.api_promo_label = val

    @rx.event
    def push_sku_update(self):
        if not self.api_selected_sku:
            return
        try:
            qty = max(0, min(500, int(self.api_stock_qty or 0)))
            disc = max(0, min(80, int(self.api_discount_pct or 0)))
        except ValueError:
            return rx.toast.error("Stock qty and Discount % must be numbers.")
        update_sku_inventory_promo(
            self.api_selected_sku,
            stock_qty=qty,
            discount_pct=disc,
            promo_label=self.api_promo_label,
        )
        from src.vector_store import log_retail_event

        log_retail_event("INVENTORY_PROMO_API_UPDATE", "Platform Team", self.api_selected_sku, {"stock_qty": qty, "discount_pct": disc})
        self._refresh_storefront()
        self._refresh_ops()
        return rx.toast.success(f"Updated {self.api_selected_sku} -> Stock: {qty}, Discount: {disc}%")

    @rx.event
    def set_promo_category(self, val: str) -> None:
        self.promo_category = val

    @rx.event
    def set_promo_discount_pct(self, val: str) -> None:
        self.promo_discount_pct = val

    @rx.event
    def set_promo_campaign_tag(self, val: str) -> None:
        self.promo_campaign_tag = val

    @rx.event
    def apply_promo_campaign(self):
        try:
            disc = max(0, min(70, int(self.promo_discount_pct or 0)))
        except ValueError:
            return rx.toast.error("Campaign discount % must be a number.")
        cnt = apply_category_promo(self.promo_category, discount_pct=disc, promo_label=self.promo_campaign_tag)
        from src.vector_store import log_retail_event

        log_retail_event("PROMO_CAMPAIGN_APPLIED", "Marketing Manager", self.promo_category, {"discount_pct": disc, "skus_updated": cnt})
        self._refresh_storefront()
        self._refresh_ops()
        return rx.toast.success(f"Applied {disc}% '{self.promo_campaign_tag}' across {cnt} SKU(s) in {self.promo_category}.")

    @rx.event
    def set_sync_mode(self, mode: str) -> None:
        self.sync_mode = mode

    @rx.event
    def set_dummy_limit(self, val: str) -> None:
        self.dummy_limit = val

    @rx.event
    def set_dummy_replace(self, val: bool) -> None:
        self.dummy_replace = bool(val)

    @rx.event
    async def sync_live_api(self):
        if self.ops_busy:
            return
        try:
            limit = max(6, min(60, int(self.dummy_limit or 24)))
        except ValueError:
            yield rx.toast.error("Max SKUs must be an integer between 6 and 60.")
            return
        self.ops_busy = True
        yield
        try:
            fetched = await asyncio.to_thread(sync_live_dummyjson_catalog, limit)
            saved_n = await asyncio.to_thread(save_catalog_skus, fetched, self.dummy_replace)
            from src.vector_store import log_retail_event

            log_retail_event("LIVE_CATALOG_SYNC", "Platform Team", "DummyJSON API", {"skus": saved_n})
            self._refresh_storefront()
            self._refresh_ops()
            yield rx.toast.success(f"Synced {saved_n} live products in INR")
        except Exception as exc:
            yield rx.toast.error(f"Live API sync failed: {exc}")
        finally:
            self.ops_busy = False

    @rx.event
    async def handle_catalog_upload(self, files: list[rx.UploadFile]):
        if not files:
            return
        self.ops_busy = True
        yield
        try:
            wrapped = []
            for uf in files:
                content = await uf.read()
                wrapped.append(_UploadedMemFile(name=uf.filename or "upload.csv", data=content))
            parsed = parse_uploaded_catalog_files(wrapped)
            cnt = save_catalog_skus(parsed)
            from src.vector_store import log_retail_event

            log_retail_event("CATALOG_UPLOADED", "Platform Team", f"Upload({cnt})", {"skus": cnt})
            self._refresh_storefront()
            self._refresh_ops()
            yield rx.toast.success(f"Indexed {cnt} SKU(s) into ChromaDB.")
        except Exception as exc:
            yield rx.toast.error(f"Catalog upload failed: {exc}")
        finally:
            self.ops_busy = False

    @rx.event
    def restore_curated_catalog(self):
        cnt = save_catalog_skus(DEFAULT_INR_CATALOG, replace_existing=True)
        from src.vector_store import log_retail_event

        log_retail_event("CATALOG_RESTORED", "Platform Team", "Default INR Catalog", {"skus": cnt})
        self._refresh_storefront()
        self._refresh_ops()
        return rx.toast.success(f"Restored {cnt} Indian INR SKUs.")
