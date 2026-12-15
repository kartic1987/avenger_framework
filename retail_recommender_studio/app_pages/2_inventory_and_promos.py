"""Page 2: Real-Time Inventory, Pricing/Promotion API Console & Catalog Sync."""

import pandas as pd
import streamlit as st

from src.catalog_data import DEFAULT_INR_CATALOG
from src.catalog_ingestion import parse_uploaded_catalog_files, sync_live_dummyjson_catalog
from src.vector_store import (
    CATEGORIES,
    apply_category_promo,
    compute_effective_price,
    format_inr,
    list_catalog_skus,
    log_retail_event,
    save_catalog_skus,
    update_sku_inventory_promo,
)

st.caption(
    "Simulate real-time inventory management and promotional pricing API updates, or sync live e-commerce feeds "
    "in INR (₹). Changes take effect immediately inside **Live Storefront & AI Assistant**."
)

skus = list_catalog_skus()

# 1. Real-Time Single SKU Inventory & Promo Control
c_left, c_right = st.columns(2, gap="medium")
with c_left:
    with st.container(border=True, key="ops_sku_api_box"):
        st.subheader("Real-time SKU stock & promo API", anchor=False, icon=":material/tune:")
        if not skus:
            st.info("Catalog is empty.")
        else:
            pick_sku = st.selectbox(
                "Select SKU to update",
                options=[s["sku_id"] for s in skus],
                format_func=lambda sid: next((f"{s['sku_id']} — {s['title']} ({format_inr(s['price_inr'])})" for s in skus if s["sku_id"] == sid), sid),
                key="api_sku_pick",
            )
            cur = next(s for s in skus if s["sku_id"] == pick_sku)
            u1, u2, u3 = st.columns(3)
            new_qty = int(u1.number_input("Stock qty (0 = Out of Stock)", min_value=0, max_value=500, value=int(cur.get("stock_qty") or 0), key=f"qty_{pick_sku}"))
            new_disc = int(u2.number_input("Discount %", min_value=0, max_value=80, value=int(cur.get("discount_pct") or 0), key=f"disc_{pick_sku}"))
            new_lbl = u3.text_input("Promo label", value=str(cur.get("promo_label") or ""), placeholder="Flash Sale", key=f"lbl_{pick_sku}")

            if st.button("Push live SKU API update", type="primary", icon=":material/sync:", width="stretch", key="api_push_sku"):
                update_sku_inventory_promo(pick_sku, stock_qty=new_qty, discount_pct=new_disc, promo_label=new_lbl)
                log_retail_event("INVENTORY_PROMO_API_UPDATE", "Platform Team", pick_sku, {"stock_qty": new_qty, "discount_pct": new_disc})
                st.success(f"Updated `{pick_sku}` -> Stock: {new_qty}, Discount: {new_disc}%.")
                st.rerun()

with c_right:
    with st.container(border=True, key="ops_promo_box"):
        st.subheader("Category-wide flash promotion", anchor=False, icon=":material/local_offer:")
        with st.form("promo_campaign_form", border=False):
            p_cat = st.selectbox("Target category", options=list(CATEGORIES)[1:], key="promo_cat_pick")
            p1, p2 = st.columns(2)
            p_disc = int(p1.number_input("Campaign discount %", min_value=0, max_value=70, value=25))
            p_name = p2.text_input("Campaign tag", value="Festive Flash Deal")
            if st.form_submit_button("Activate category promo", type="primary", icon=":material/campaign:", width="stretch"):
                cnt = apply_category_promo(p_cat, discount_pct=p_disc, promo_label=p_name)
                log_retail_event("PROMO_CAMPAIGN_APPLIED", "Marketing Manager", p_cat, {"discount_pct": p_disc, "skus_updated": cnt})
                st.success(f"Applied {p_disc}% '{p_name}' across {cnt} SKU(s) in {p_cat}.")
                st.rerun()

# 2. Catalog Sync (Live DummyJSON API or CSV/JSON/ZIP Upload)
with st.container(border=True, key="ops_sync_box"):
    st.subheader("Catalog ingestion & external API sync", anchor=False, icon=":material/cloud_sync:")
    sync_mode = st.segmented_control(
        "Catalog source",
        options=["Live Product API (DummyJSON -> INR)", "Upload CSV / JSON / ZIP", "Restore Curated INR Catalog"],
        default="Live Product API (DummyJSON -> INR)",
        key="retail_sync_mode",
    )

    if sync_mode == "Live Product API (DummyJSON -> INR)":
        a1, a2, a3 = st.columns([1.1, 1.3, 1.4], vertical_alignment="bottom")
        api_limit = int(a1.number_input("Max SKUs to fetch", min_value=6, max_value=60, value=24, key="dummy_limit"))
        replace_mode = a2.toggle("Replace existing catalog", value=False, key="dummy_replace")
        if a3.button("Sync live products (INR)", type="primary", icon=":material/travel_explore:", width="stretch", key="dummy_sync_btn"):
            with st.status("Fetching live products & converting prices to INR...", expanded=True) as box:
                try:
                    fetched = sync_live_dummyjson_catalog(limit=api_limit)
                    saved_n = save_catalog_skus(fetched, replace_existing=replace_mode)
                    log_retail_event("LIVE_CATALOG_SYNC", "Platform Team", "DummyJSON API", {"skus": saved_n})
                    box.update(label=f"Synced {saved_n} live products in INR", state="complete", expanded=False)
                    st.rerun()
                except Exception as exc:
                    box.update(label="Live API sync failed", state="error")
                    st.error(str(exc))

    elif sync_mode == "Upload CSV / JSON / ZIP":
        u_file, u_btn = st.columns([3.5, 1.3], vertical_alignment="bottom")
        up_files = u_file.file_uploader(
            "Upload product catalog (CSV, JSON, or ZIP)",
            type=["csv", "json", "zip"],
            accept_multiple_files=True,
            key="retail_cat_uploader",
        )
        if up_files and u_btn.button("Index uploaded catalog", type="primary", icon=":material/upload_file:", width="stretch", key="retail_upl_btn"):
            try:
                parsed = parse_uploaded_catalog_files(up_files)
                cnt = save_catalog_skus(parsed)
                log_retail_event("CATALOG_UPLOADED", "Platform Team", f"Upload({cnt})", {"skus": cnt})
                st.success(f"Indexed {cnt} SKU(s) into ChromaDB.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    else:
        if st.button("Reset to curated 12-SKU Indian INR catalog", type="primary", icon=":material/restore:", key="restore_inr_btn"):
            cnt = save_catalog_skus(DEFAULT_INR_CATALOG, replace_existing=True)
            log_retail_event("CATALOG_RESTORED", "Platform Team", "Default INR Catalog", {"skus": cnt})
            st.success(f"Restored {cnt} Indian INR SKUs.")
            st.rerun()

# 3. Live Inventory & Pricing Table
with st.container(border=True, key="ops_table_box"):
    st.markdown("**Live ChromaDB inventory & promotional pricing feed**")
    rows = []
    for s in skus:
        pr = compute_effective_price(s)
        rows.append({
            "SKU": s.get("sku_id"),
            "Product": s.get("title"),
            "Category": s.get("category"),
            "MRP": format_inr(pr["mrp_inr"]),
            "Discount %": f"{pr['discount_pct']}%",
            "Active Price": format_inr(pr["final_price_inr"]),
            "Promo": s.get("promo_label") or "—",
            "Stock Qty": pr["stock_qty"],
            "Availability": pr["stock_status"],
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True, alt="Real-time retail SKU inventory and INR promotional pricing table")
