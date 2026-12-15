"""ShopSense AI — Commercial E-Commerce Storefront & Personalized Recommendation Studio (INR)."""

from collections import Counter
from pathlib import Path
import sys

import streamlit as st

_APP_ROOT = Path(__file__).resolve().parent
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from src.catalog_data import DEFAULT_INR_CATALOG
from src.vector_store import (
    CATEGORIES,
    compute_effective_price,
    format_inr,
    get_retail_db_stats,
    list_catalog_skus,
    load_shopper_history,
    record_retail_event,
    record_shopper_signal,
    save_catalog_skus,
)


def _resolve_hdr_image(image_ref: str) -> str:
    ref = (image_ref or "assets/electronics.svg").strip()
    if ref.startswith(("http://", "https://")):
        return ref
    candidate = _APP_ROOT / ref
    return str(candidate) if candidate.is_file() else str(_APP_ROOT / "assets" / "electronics.svg")

st.set_page_config(
    page_title="ShopSense AI — Personalized Retail Experience",
    page_icon=":material/shopping_bag:",
    layout="wide",
)

if "retail_active_role" not in st.session_state:
    st.session_state["retail_active_role"] = "Customer"
if "retail_pref_categories" not in st.session_state:
    st.session_state["retail_pref_categories"] = ["Footwear & Apparel", "Electronics"]
if "retail_budget_inr" not in st.session_state:
    st.session_state["retail_budget_inr"] = 12000
if "retail_viewed_skus" not in st.session_state:
    st.session_state["retail_viewed_skus"] = []
if "retail_recent_searches" not in st.session_state:
    st.session_state["retail_recent_searches"] = []
if "retail_purchased_skus" not in st.session_state:
    st.session_state["retail_purchased_skus"] = []
if "retail_disliked_skus" not in st.session_state:
    st.session_state["retail_disliked_skus"] = []
if "retail_memory_loaded" not in st.session_state:
    _saved_hist = load_shopper_history("ANON-SHOPPER")
    st.session_state["retail_viewed_skus"] = list(_saved_hist["viewed_skus"])
    st.session_state["retail_recent_searches"] = list(_saved_hist["recent_searches"])
    st.session_state["retail_purchased_skus"] = list(_saved_hist["past_purchases"])
    st.session_state["retail_disliked_skus"] = list(_saved_hist["disliked_skus"])
    st.session_state["retail_memory_loaded"] = True
if "retail_cart_skus" not in st.session_state:
    st.session_state["retail_cart_skus"] = []
if "retail_chat_history" not in st.session_state:
    st.session_state["retail_chat_history"] = []
if "retail_impressions_logged" not in st.session_state:
    st.session_state["retail_impressions_logged"] = False

# Mirror non-widget session values into widget keys so st.switch_page preserves selections
st.session_state["retail_role_ctrl"] = st.session_state["retail_active_role"]
st.session_state["retail_pref_ctrl"] = list(st.session_state["retail_pref_categories"])
st.session_state["retail_budget_ctrl"] = int(st.session_state["retail_budget_inr"])


def _sync_role() -> None:
    picked = st.session_state.get("retail_role_ctrl")
    if picked in ("Customer", "Ops Manager"):
        st.session_state["retail_active_role"] = picked


def _sync_prefs() -> None:
    st.session_state["retail_pref_categories"] = list(st.session_state.get("retail_pref_ctrl") or [])


def _sync_budget() -> None:
    st.session_state["retail_budget_inr"] = int(st.session_state.get("retail_budget_ctrl") or 12000)

# Seed Indian Retail INR catalog & initial baseline metrics on first boot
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

page_storefront = st.Page(
    "app_pages/1_storefront_and_assistant.py",
    title="SHOP ALL & AI PICKS",
    icon=":material/storefront:",
    help="Interactive e-commerce catalog in INR with real-time AI product recommendations and conversational shopping chat.",
)
page_inventory = st.Page(
    "app_pages/2_inventory_and_promos.py",
    title="Inventory & Promos API",
    icon=":material/inventory_2:",
    help="Toggle real-time SKU stock levels, flash promotions in INR, sync live DummyJSON retail API, or upload CSV/JSON catalogs.",
)
page_uplift = st.Page(
    "app_pages/3_marketing_analytics.py",
    title="AI Performance & Uplift",
    icon=":material/monitoring:",
    help="Measure click-through rates, AI vs. standard cart conversion uplift, INR promo revenue, and export executive PDF reports.",
)

active_view = st.session_state["retail_active_role"]
pages = [page_storefront] if active_view == "Customer" else [page_uplift, page_inventory]

current_page = st.navigation(pages, position="hidden")

# Live cart & promo summary for the top brand bar
_all_skus = list_catalog_skus()
_sku_map = {s["sku_id"]: s for s in _all_skus}
_cart_ids: list[str] = st.session_state.get("retail_cart_skus", [])
_cart_inr = sum(compute_effective_price(_sku_map[sid])["final_price_inr"] for sid in _cart_ids if sid in _sku_map)
_promo_count = sum(1 for s in _all_skus if int(s.get("discount_pct") or 0) > 0 and int(s.get("stock_qty") or 0) > 0)
_pref_cats: list[str] = list(st.session_state.get("retail_pref_categories") or [])

with st.container(key="retail_ecom_header", gap=None):
    st.html(
        f"""
        <div class="ss-promo-ribbon">
            Winter Sale: Up to 25% OFF &mdash; {_promo_count} Live Winter Deals Active &middot; Shop With AI Assistance
        </div>
        """
    )

    with st.container(key="retail_brand_row", gap="small"):
        _logo_html = """
            <div class="ss-brand-left">
                <span class="ss-logo-mark">S</span>
                <div>
                    <div class="ss-logo-title">Shop<span class="ss-cyan">Sense</span><span class="ss-ai-pill">AI</span></div>
                    <div class="ss-logo-sub">Curated editorial storefront &amp; AI shopping assistant</div>
                </div>
            </div>
        """
        if active_view == "Customer":
            b_logo, b_cart, b_prof, b_role = st.columns([1.85, 1.15, 0.85, 1.5], vertical_alignment="center")
            b_logo.html(_logo_html)
            with b_cart:
                with st.popover(f"Cart ({len(_cart_ids)}) · {format_inr(_cart_inr)}", icon=":material/shopping_cart:", width="stretch"):
                    st.markdown("**Your Shopping Cart**")
                    if not _cart_ids:
                        st.caption("Your cart is empty. Click **Add** on any product to add items.")
                    else:
                        counts = Counter(_cart_ids)
                        for sid, qty in counts.items():
                            sku = _sku_map.get(sid)
                            if not sku:
                                continue
                            pr = compute_effective_price(sku)
                            ci, ct, cr = st.columns([0.65, 2.15, 0.8], vertical_alignment="center")
                            ci.image(_resolve_hdr_image(sku.get("image_ref", "")), width="stretch", alt=sku["title"])
                            ct.markdown(f"**{sku['title']}**\n\n{qty} × {format_inr(pr['final_price_inr'])} = **{format_inr(qty * pr['final_price_inr'])}**")
                            if cr.button("Remove", key=f"hdr_cart_rm_{sid}", width="stretch"):
                                st.session_state["retail_cart_skus"] = [x for x in _cart_ids if x != sid]
                                st.rerun()
                        st.markdown(f"**Subtotal:** {format_inr(_cart_inr)}")
                        ca, cb = st.columns(2, gap="small")
                        if ca.button("Clear Cart", width="stretch", key="hdr_cart_clear"):
                            st.session_state["retail_cart_skus"] = []
                            st.rerun()
                        if cb.button("Checkout", type="primary", width="stretch", key="hdr_cart_checkout"):
                            purchased_now = list(_cart_ids)
                            past_list: list[str] = st.session_state.setdefault("retail_purchased_skus", [])
                            for psid in purchased_now:
                                if psid not in past_list:
                                    past_list.append(psid)
                                record_shopper_signal("purchase", psid, "ANON-SHOPPER")
                            st.session_state["retail_cart_skus"] = []
                            st.toast("Demo checkout completed!", icon=":material/check_circle:")
                            st.rerun()
            with b_prof:
                with st.popover(f"Profile ({len(_pref_cats)})", icon=":material/account_circle:", width="stretch"):
                    st.markdown("**My Shopping Interests**")
                    st.pills(
                        "Categories I'm interested in",
                        options=list(CATEGORIES)[1:],
                        selection_mode="multi",
                        on_change=_sync_prefs,
                        key="retail_pref_ctrl",
                    )
                    st.slider(
                        "Preferred max budget (₹)",
                        min_value=1000,
                        max_value=25000,
                        step=500,
                        on_change=_sync_budget,
                        key="retail_budget_ctrl",
                    )
        else:
            b_logo, _b_spacer, b_role = st.columns([2.35, 1.5, 1.5], vertical_alignment="center")
            b_logo.html(_logo_html)

        with b_role:
            with st.container(key="retail_role_box"):
                st.segmented_control(
                    "Stakeholder View",
                    options=["Customer", "Ops Manager"],
                    selection_mode="single",
                    required=True,
                    width="stretch",
                    label_visibility="collapsed",
                    on_change=_sync_role,
                    key="retail_role_ctrl",
                )

    if len(pages) > 1:
        with st.container(key="retail_nav_strip", gap=None):
            nav_cols = st.columns(len(pages), gap=None)
            for idx, (col, p) in enumerate(zip(nav_cols, pages)):
                is_active = p.url_path == current_page.url_path
                tab_key = f"retail_tab_active_{idx}" if is_active else f"retail_tab_idle_{idx}"
                with col:
                    with st.container(key=tab_key):
                        if st.button(
                            p.title,
                            icon=p.icon,
                            width="stretch",
                            help=p.help,
                            key=f"retail_nav_btn_{idx}",
                        ):
                            if p.url_path == page_storefront.url_path:
                                st.session_state["retail_detail_sku"] = None
                            if not is_active:
                                st.switch_page(p)
                            else:
                                st.rerun()
    else:
        st.html('<div class="ss-header-bottom-border"></div>')

st.html(
    """
    <style>
    /* Global Brushed Metallic Silver & Fresh Green UI Kit */
    button[data-testid="stBaseButton-primary"],
    button[data-testid="stBaseButton-primaryFormSubmit"] {
        background: linear-gradient(180deg, #83cd3d 0%, #5da824 52%, #478617 100%);
        border: 1px solid #3c7212;
        color: #ffffff;
        font-weight: 600;
        box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.42), 0 2px 5px -1px rgba(31, 41, 55, 0.22);
        text-shadow: 0 -1px 0 rgba(0, 0, 0, 0.22);
    }
    button[data-testid="stBaseButton-primary"]:hover,
    button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
        background: linear-gradient(180deg, #91da4b 0%, #68b72a 52%, #509619 100%);
        border-color: #34650f;
        color: #ffffff;
    }
    button[data-testid="stBaseButton-secondary"],
    [data-testid="stPopover"] > button {
        background: linear-gradient(180deg, #ffffff 0%, #eef0f4 54%, #dce0e6 100%);
        border: 1px solid #aeb5c0;
        color: #262b33;
        font-weight: 600;
        box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.92), 0 1px 3px rgba(31, 41, 55, 0.10);
    }
    button[data-testid="stBaseButton-secondary"]:hover,
    [data-testid="stPopover"] > button:hover {
        background: linear-gradient(180deg, #ffffff 0%, #f4f6f9 54%, #e3e7ed 100%);
        border-color: #5da824;
        color: #1f242d;
    }
    button[data-testid="stBaseButton-segmented_control"],
    button[data-testid="stBaseButton-pills"] {
        background: linear-gradient(180deg, #ffffff 0%, #eff1f4 55%, #dfe3e9 100%);
        border-color: #aeb5c0;
        color: #2c313a;
        box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.88);
    }
    button[data-testid="stBaseButton-segmented_controlActive"],
    button[data-testid="stBaseButton-pillsActive"] {
        background: linear-gradient(180deg, #83cd3d 0%, #5da824 52%, #478617 100%);
        border-color: #3c7212;
        color: #ffffff;
        font-weight: 600;
        box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.40);
    }
    [data-testid="stTextInput"] input,
    [data-testid="stNumberInput"] input,
    [data-testid="stSelectbox"] > div > div {
        background: linear-gradient(180deg, #f8f9fb 0%, #ffffff 100%);
        border: 1px solid #b5bcc7;
        box-shadow: inset 0 1px 2px rgba(31, 41, 55, 0.08);
    }
    .st-key-retail_ecom_header {
        background: linear-gradient(180deg, #ffffff 0%, #f1f3f6 100%);
        border: 1px solid #b5bcc7;
        border-radius: 0.7rem;
        overflow: hidden;
        margin-bottom: 0.9rem;
        box-shadow: inset 0 1px 0 #ffffff, 0 4px 12px -4px rgba(31, 41, 55, 0.16);
    }
    .ss-promo-ribbon {
        background: linear-gradient(180deg, #525760 0%, #3b3f47 55%, #2c2f36 100%);
        color: #f3f5f8;
        text-align: center;
        font-size: 0.78rem;
        font-weight: 600;
        letter-spacing: 0.02em;
        padding: 0.4rem 1rem;
        border-bottom: 1px solid #23262c;
        text-shadow: 0 -1px 0 rgba(0, 0, 0, 0.45);
    }
    .st-key-retail_brand_row {
        background: linear-gradient(180deg, #ffffff 0%, #eef0f4 100%);
        padding: 0.55rem 1.25rem;
    }
    .st-key-retail_brand_row [data-testid="stElementContainer"] {
        margin-bottom: 0;
    }
    .st-key-retail_brand_row [data-testid="stPopover"] > button {
        min-height: 2.45rem;
        height: 2.45rem;
        white-space: nowrap;
        padding-top: 0;
        padding-bottom: 0;
    }
    .st-key-retail_role_box [data-baseweb="button-group"] {
        height: 2.45rem;
        align-items: stretch;
    }
    .st-key-retail_role_box [data-baseweb="button-group"] button,
    .st-key-retail_role_box [data-testid="stBaseButton-segmented_control"],
    .st-key-retail_role_box [data-testid="stBaseButton-segmented_controlActive"] {
        min-height: 2.45rem;
        height: 2.45rem;
        white-space: nowrap;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        padding-top: 0;
        padding-bottom: 0;
    }
    .ss-header-bottom-border {
        height: 4px;
        width: 100%;
        background: linear-gradient(90deg, #4b515c 0%, #7cc639 50%, #4b515c 100%);
    }
    .ss-brand-left {
        display: flex;
        align-items: center;
        gap: 0.7rem;
    }
    .ss-logo-mark {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 2.2rem;
        height: 2.2rem;
        border-radius: 0.5rem;
        background: linear-gradient(180deg, #83cd3d 0%, #589f22 55%, #447f16 100%);
        border: 1px solid #3c7212;
        color: #ffffff;
        font-size: 1.1rem;
        font-weight: 800;
        box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.45), 0 2px 4px rgba(31, 41, 55, 0.22);
        text-shadow: 0 -1px 0 rgba(0, 0, 0, 0.28);
    }
    .ss-logo-title {
        font-size: 1.4rem;
        font-weight: 800;
        color: #262b33;
        letter-spacing: -0.03em;
        line-height: 1.15;
    }
    .ss-cyan {
        color: #4e921b;
    }
    .ss-ai-pill {
        display: inline-block;
        margin-left: 0.35rem;
        padding: 0.08rem 0.44rem;
        font-size: 0.68rem;
        font-weight: 700;
        vertical-align: middle;
        border-radius: 0.3rem;
        background: linear-gradient(180deg, #ffffff 0%, #e4e7ec 100%);
        color: #2b303a;
        border: 1px solid #aeb5c0;
        box-shadow: inset 0 1px 0 #ffffff;
    }
    .ss-logo-sub {
        font-size: 0.76rem;
        color: #5b616d;
        font-weight: 500;
        margin-top: 0.06rem;
    }
    .ss-brand-right {
        display: flex;
        align-items: center;
        gap: 0.65rem;
    }
    .ss-ssl-pill {
        background: linear-gradient(180deg, #82cb3c 0%, #589f22 100%);
        color: #ffffff;
        font-size: 0.72rem;
        font-weight: 700;
        padding: 0.28rem 0.6rem;
        border-radius: 0.3rem;
        letter-spacing: 0.03em;
    }
    .ss-cart-pill {
        background: linear-gradient(180deg, #ffffff 0%, #e6e9ef 100%);
        color: #1f242d;
        border: 1px solid #b8bec8;
        font-size: 0.84rem;
        font-weight: 700;
        padding: 0.35rem 0.8rem;
        border-radius: 0.35rem;
    }
    .st-key-retail_nav_strip {
        background: linear-gradient(180deg, #4b515c 0%, #373b43 100%);
        padding: 0;
        border-top: 1px solid #636975;
    }
    .st-key-retail_nav_strip [class*="st-key-retail_tab_idle_"] button {
        background: linear-gradient(180deg, #4e545f 0%, #383c44 100%);
        color: #e5e7eb;
        border: none;
        border-right: 1px solid rgba(255, 255, 255, 0.14);
        border-radius: 0;
        font-weight: 600;
        padding-top: 0.6rem;
        padding-bottom: 0.6rem;
        box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.12);
        transition: background 0.15s ease;
    }
    .st-key-retail_nav_strip [class*="st-key-retail_tab_idle_"] button:hover {
        background: linear-gradient(180deg, #5c6370 0%, #434852 100%);
        color: #ffffff;
    }
    .st-key-retail_nav_strip [class*="st-key-retail_tab_active_"] button {
        background: linear-gradient(180deg, #83cd3d 0%, #5da824 54%, #478617 100%);
        color: #ffffff;
        border: none;
        border-right: 1px solid #3c7212;
        border-radius: 0;
        font-weight: 700;
        padding-top: 0.6rem;
        padding-bottom: 0.6rem;
        box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.40);
        text-shadow: 0 -1px 0 rgba(0, 0, 0, 0.25);
    }
    .st-key-retail_nav_strip [class*="st-key-retail_tab_active_"] button:hover {
        background: linear-gradient(180deg, #91da4b 0%, #67b62b 54%, #509619 100%);
        color: #ffffff;
    }
    .st-key-retail_search_bar {
        background: linear-gradient(180deg, #ffffff 0%, #f1f3f6 100%);
        border: 1px solid #b8bec8;
        border-radius: 0.65rem;
        box-shadow: inset 0 1px 0 #ffffff, 0 2px 6px -2px rgba(31, 41, 55, 0.10);
    }
    .st-key-retail_ai_rec_box {
        background: linear-gradient(180deg, #f8f9fb 0%, #e6e9ef 100%);
        border: 1px solid #b5bcc7;
        border-top: 3px solid #5da824;
        border-radius: 0.75rem;
        padding: 0.75rem 0.9rem;
        box-shadow: inset 0 1px 0 #ffffff, 0 4px 12px -5px rgba(31, 41, 55, 0.14);
    }
    [class*="st-key-rec_card_"] {
        background: linear-gradient(180deg, #ffffff 0%, #f4f6f9 100%);
        border: 1px solid #bfc5cf;
        border-radius: 0.6rem;
        padding: 0.45rem 0.6rem;
        box-shadow: inset 0 1px 0 #ffffff, 0 2px 8px -3px rgba(31, 41, 55, 0.12);
        transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }
    [class*="st-key-rec_card_"]:hover {
        border-color: #5da824;
        box-shadow: inset 0 1px 0 #ffffff, 0 6px 14px -5px rgba(78, 146, 27, 0.25);
    }
    [class*="st-key-rec_card_"] [data-testid="stImage"] {
        height: 78px;
        display: flex;
        align-items: center;
        justify-content: center;
        overflow: hidden;
    }
    [class*="st-key-rec_card_"] [data-testid="stImage"] img {
        max-height: 74px;
        width: auto;
        max-width: 100%;
        object-fit: contain;
        margin: 0 auto;
        display: block;
    }
    [class*="st-key-cat_card_"] {
        background: linear-gradient(180deg, #ffffff 0%, #f4f6f9 100%);
        border: 1px solid #bfc5cf;
        border-radius: 0.6rem;
        padding: 0.5rem 0.65rem;
        box-shadow: inset 0 1px 0 #ffffff, 0 2px 8px -3px rgba(31, 41, 55, 0.10);
        transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }
    [class*="st-key-cat_card_"] [data-testid="stImage"] {
        height: 96px;
        display: flex;
        align-items: center;
        justify-content: center;
        overflow: hidden;
    }
    [class*="st-key-cat_card_"] [data-testid="stImage"] img {
        max-height: 92px;
        width: auto;
        max-width: 100%;
        object-fit: contain;
        margin: 0 auto;
        display: block;
    }
    .ss-card-title {
        font-size: 0.92rem;
        font-weight: 700;
        color: #1f242d;
        line-height: 1.32;
        height: 2.64em;
        display: -webkit-box;
        -webkit-line-clamp: 2;
        -webkit-box-orient: vertical;
        overflow: hidden;
    }
    .ss-card-meta {
        font-size: 0.78rem;
        color: #5b616d;
        line-height: 1.3;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .ss-card-rationale {
        font-size: 0.78rem;
        color: #5b616d;
        line-height: 1.3;
        height: 2.6em;
        display: -webkit-box;
        -webkit-line-clamp: 2;
        -webkit-box-orient: vertical;
        overflow: hidden;
    }
    [class*="st-key-cat_card_"]:hover {
        border-color: #5da824;
        box-shadow: inset 0 1px 0 #ffffff, 0 6px 14px -5px rgba(78, 146, 27, 0.22);
    }
    .st-key-retail_chat_panel {
        background: linear-gradient(180deg, #ffffff 0%, #f3f5f8 100%);
        border: 1px solid #b5bcc7;
        border-top: 3px solid #5da824;
        border-radius: 0.7rem;
        box-shadow: inset 0 1px 0 #ffffff, 0 4px 12px -5px rgba(31, 41, 55, 0.14);
    }
    .st-key-retail_quick_box {
        background: linear-gradient(180deg, #eff1f4 0%, #e4e7ec 100%);
        border: 1px solid #c1c7d0;
        border-radius: 0.55rem;
        padding: 0.45rem 0.6rem;
        box-shadow: inset 0 1px 2px rgba(31, 41, 55, 0.06);
    }
    [class*="st-key-chat_opt_"] {
        background: linear-gradient(180deg, #ffffff 0%, #f1f3f6 100%);
        border: 1px solid #bfc5cf;
        border-left: 3px solid #5da824;
        border-radius: 0.5rem;
        padding: 0.45rem 0.6rem;
        box-shadow: inset 0 1px 0 #ffffff, 0 2px 5px -2px rgba(31, 41, 55, 0.08);
    }
    .st-key-retail_detail_card {
        background: linear-gradient(180deg, #ffffff 0%, #f3f5f8 100%);
        border: 1px solid #b5bcc7;
        border-top: 3px solid #4b515c;
        border-radius: 0.7rem;
        box-shadow: inset 0 1px 0 #ffffff, 0 4px 14px -5px rgba(31, 41, 55, 0.14);
        padding: 0.65rem 0.85rem;
    }
    .st-key-retail_detail_card img {
        max-height: 155px;
        width: auto;
        max-width: 100%;
        object-fit: contain;
        margin: 0 auto;
        display: block;
    }
    .st-key-retail_detail_qa_panel {
        background: linear-gradient(180deg, #ffffff 0%, #f3f5f8 100%);
        border: 1px solid #b5bcc7;
        border-top: 3px solid #5da824;
        border-radius: 0.7rem;
        box-shadow: inset 0 1px 0 #ffffff, 0 4px 14px -5px rgba(31, 41, 55, 0.14);
        padding: 0.65rem 0.85rem;
    }
    .st-key-retail_chat_scroll,
    [class*="st-key-detail_chat_scroll_"] {
        background: #ffffff;
        border-color: #c1c7d0;
        box-shadow: inset 0 1px 3px rgba(31, 41, 55, 0.06);
    }
    .st-key-retail_chat_scroll ::-webkit-scrollbar,
    [class*="st-key-detail_chat_scroll_"] ::-webkit-scrollbar {
        width: 9px;
    }
    .st-key-retail_chat_scroll ::-webkit-scrollbar-track,
    [class*="st-key-detail_chat_scroll_"] ::-webkit-scrollbar-track {
        background: #e5e8ed;
        border-radius: 6px;
    }
    .st-key-retail_chat_scroll ::-webkit-scrollbar-thumb,
    [class*="st-key-detail_chat_scroll_"] ::-webkit-scrollbar-thumb {
        background: linear-gradient(90deg, #cfd4dc 0%, #aeb5c0 100%);
        border: 1px solid #9aa2af;
        border-radius: 6px;
    }
    .st-key-retail_chat_scroll ::-webkit-scrollbar-thumb:hover,
    [class*="st-key-detail_chat_scroll_"] ::-webkit-scrollbar-thumb:hover {
        background: linear-gradient(90deg, #83cd3d 0%, #5da824 100%);
        border-color: #3c7212;
    }
    [class*="st-key-ops_"] {
        background: linear-gradient(180deg, #ffffff 0%, #f3f5f8 100%);
        border: 1px solid #b5bcc7;
        border-top: 3px solid #4b515c;
        border-radius: 0.7rem;
        padding: 0.75rem 0.95rem;
        box-shadow: inset 0 1px 0 #ffffff, 0 3px 10px -4px rgba(31, 41, 55, 0.12);
    }
    [data-testid="stMetric"] {
        background: linear-gradient(180deg, #ffffff 0%, #f1f3f6 100%);
        border: 1px solid #b5bcc7;
        border-left: 3px solid #5da824;
        border-radius: 0.65rem;
        box-shadow: inset 0 1px 0 #ffffff, 0 2px 8px -3px rgba(31, 41, 55, 0.10);
    }
    [data-testid="stDataFrame"] {
        border: 1px solid #aeb5c0;
        border-radius: 0.55rem;
        overflow: hidden;
        box-shadow: 0 2px 6px -2px rgba(31, 41, 55, 0.08);
    }
    </style>
    """
)

current_page.run()
