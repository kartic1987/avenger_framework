"""Page 3: Marketing Analytics, CTR / Conversion Uplift & INR Revenue Impact."""

from collections import Counter

import pandas as pd
import streamlit as st

from src.exporter import export_retail_uplift_pdf
from src.vector_store import (
    format_inr,
    list_catalog_skus,
    list_retail_events,
    list_retail_feedback,
)

skus = list_catalog_skus()
events = list_retail_events()
feedback = list_retail_feedback()

h_cap, h_dl = st.columns([3.0, 1.0], vertical_alignment="bottom")
h_cap.caption(
    "Track live recommendation click-through rate (CTR), AI-assisted cart conversion uplift, INR promo revenue, "
    "and customer satisfaction directly from ChromaDB interaction logs."
)
with h_dl:
    with st.container(horizontal=True, horizontal_alignment="right"):
        st.download_button(
            "Download Uplift PDF",
            data=export_retail_uplift_pdf(skus, events, feedback),
            file_name="shopsense_retail_uplift_report.pdf",
            mime="application/pdf",
            icon=":material/picture_as_pdf:",
            key="retail_dl_uplift_pdf",
        )

impressions = sum(1 for e in events if e.get("event_type") == "impression")
clicks = sum(1 for e in events if e.get("event_type") == "click")
ai_carts = sum(1 for e in events if e.get("event_type") == "add_to_cart" and e.get("channel_source") == "AI Recommendation")
std_carts = sum(1 for e in events if e.get("event_type") == "add_to_cart" and e.get("channel_source") != "AI Recommendation")
ai_cart_inr = sum(int(e.get("price_inr") or 0) for e in events if e.get("event_type") == "add_to_cart" and e.get("channel_source") == "AI Recommendation")

ctr_pct = round((clicks / max(1, impressions)) * 100.0, 1) if impressions else 0.0
ai_conv_pct = round((ai_carts / max(1, impressions)) * 100.0, 1) if impressions else 0.0
pos_fb = sum(1 for f in feedback if int(f.get("rating", 0)) > 0)
csat_str = f"{round(pos_fb / len(feedback) * 100.0, 0):.0f}%" if feedback else "—"

with st.grid(4, gap="medium"):
    st.metric("Recommendation CTR", f"{ctr_pct}%", delta=f"{clicks} clicks / {impressions} views", border=True, height="stretch")
    st.metric("AI cart conversion", f"{ai_conv_pct}%", delta=f"{ai_carts} AI vs {std_carts} standard carts", border=True, height="stretch")
    st.metric("AI-assisted cart value", format_inr(ai_cart_inr), delta=f"{sum(1 for s in skus if int(s.get('discount_pct') or 0) > 0)} active promo SKUs", border=True, height="stretch")
    st.metric("Customer satisfaction", csat_str, delta=f"{len(feedback)} rating(s) recorded", border=True, height="stretch")

c1, c2 = st.columns(2)
with c1:
    with st.container(border=True, key="ops_chart_funnel"):
        st.markdown("**Engagement funnel (Impressions → Clicks → Cart Adds)**")
        funnel_df = pd.DataFrame([
            {"Stage": "AI Impressions", "Count": impressions},
            {"Stage": "Product Views", "Count": clicks},
            {"Stage": "AI Cart Adds", "Count": ai_carts},
            {"Stage": "Standard Cart Adds", "Count": std_carts},
        ])
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis"},
                "dataset": {"source": funnel_df},
                "xAxis": {"type": "category"},
                "yAxis": {"type": "value", "minInterval": 1},
                "series": [{"type": "bar", "encode": {"x": "Stage", "y": "Count"}, "itemStyle": {"borderRadius": [6, 6, 0, 0]}}],
            },
            height=270,
            alt="Bar chart comparing recommendation impressions, product clicks, AI-assisted cart additions, and standard cart additions",
        )

with c2:
    with st.container(border=True, key="ops_chart_cat"):
        st.markdown("**Engagement by product category**")
        cat_counts = Counter(e.get("category", "General") for e in events)
        cat_df = pd.DataFrame([{"Category": k, "Events": v} for k, v in cat_counts.items()])
        if not cat_df.empty:
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "item"},
                    "dataset": {"source": cat_df},
                    "series": [
                        {
                            "type": "pie",
                            "radius": ["42%", "72%"],
                            "encode": {"itemName": "Category", "value": "Events"},
                            "label": {"formatter": "{b}: {c}"},
                        }
                    ],
                },
                height=270,
                alt="Donut chart showing shopper engagement across retail product categories",
            )
        else:
            st.caption("Interact with products in **Live Storefront & AI Assistant** to populate category engagement.")

with st.container(border=True, key="ops_events_box"):
    st.markdown("**Recent customer engagement & feedback events**")
    if events:
        ev_df = pd.DataFrame([
            {
                "Event": e.get("event_type"),
                "SKU": e.get("sku_id"),
                "Category": e.get("category"),
                "Source": e.get("channel_source"),
                "Price": format_inr(e.get("price_inr") or 0),
                "Session Token": e.get("session_token"),
                "Timestamp": e.get("timestamp_utc"),
            }
            for e in events[:20]
        ])
        st.dataframe(ev_df, hide_index=True, alt="Recent anonymized shopper impression, click, and cart conversion events in INR")
    else:
        st.caption("No events logged yet.")
