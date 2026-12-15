"""Executive Marketing Uplift & GDPR Compliance PDF Report Exporter (INR)."""

from pathlib import Path
import sys
from typing import Any

_PARENT_ROOT = Path(__file__).resolve().parents[2]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.reporting import build_pdf_report


def _pdf_rs(amount: float | int) -> str:
    # Standard PDF Helvetica font lacks Unicode Rupee symbol U+20B9; use clean Rs. label
    return f"Rs. {int(round(float(amount))):,}"


def export_retail_uplift_pdf(
    skus: list[dict[str, Any]],
    events: list[dict[str, Any]],
    feedback: list[dict[str, Any]],
) -> bytes:
    impressions = sum(1 for e in events if e.get("event_type") == "impression")
    clicks = sum(1 for e in events if e.get("event_type") == "click")
    ai_carts = sum(1 for e in events if e.get("event_type") == "add_to_cart" and e.get("channel_source") == "AI Recommendation")
    browse_carts = sum(1 for e in events if e.get("event_type") == "add_to_cart" and e.get("channel_source") != "AI Recommendation")
    ai_rev = sum(int(e.get("price_inr") or 0) for e in events if e.get("event_type") == "add_to_cart" and e.get("channel_source") == "AI Recommendation")

    ctr = round((clicks / impressions) * 100.0, 1) if impressions else 0.0
    conv = round(((ai_carts + browse_carts) / max(1, impressions)) * 100.0, 1) if impressions else 0.0
    pos_fb = sum(1 for f in feedback if int(f.get("rating", 0)) > 0)
    csat = f"{round(pos_fb / len(feedback) * 100.0, 1)}% ({len(feedback)})" if feedback else "No ratings yet"

    summary_items = [
        ("Active Catalog SKUs", f"{len(skus)} ({sum(1 for s in skus if int(s.get('stock_qty') or 0) > 0)} in stock)"),
        ("AI Recommendation CTR", f"{ctr}% ({clicks} clicks / {impressions} impressions)"),
        ("Cart Conversion Rate", f"{conv}% ({ai_carts} AI-assisted carts vs {browse_carts} standard)"),
        ("AI-Assisted Cart Value", _pdf_rs(ai_rev)),
        ("Customer Satisfaction", csat),
    ]

    promo_rows = [
        [
            s.get("sku_id", ""),
            s.get("title", "")[:45],
            s.get("category", ""),
            _pdf_rs(int(round(int(s.get("price_inr") or 0) * (1.0 - int(s.get("discount_pct") or 0) / 100.0)))),
            f"{s.get('discount_pct', 0)}% ({s.get('promo_label') or 'None'})",
            str(s.get("stock_qty", 0)),
        ]
        for s in skus[:20]
    ]

    return build_pdf_report(
        title="ShopSense AI — Retail Personalization & Uplift Report",
        subtitle="Real-Time Inventory, INR Promotional Performance & GDPR Compliance Summary",
        summary_items=summary_items,
        tables=[("Live Catalog Inventory & Promotional Snapshot (INR)", ["SKU", "Product", "Category", "Active Price", "Promo", "Stock"], promo_rows)],
        notice="All customer session metrics and audit logs are GDPR-anonymized prior to analytics persistence.",
    )
