"""ChromaDB vector persistence for retail catalog, live CTR/cart events, feedback & GDPR audit logs."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any
import uuid

_PARENT_ROOT = Path(__file__).resolve().parents[2]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.audit import AuditLogger, read_audit_events
from core.vector_db import (
    collection_count,
    delete_records,
    get_records,
    query_semantic,
    release_chroma_client,
    upsert_records,
)

COLLECTION_RETAIL_CATALOG = "retail_catalog"
COLLECTION_RETAIL_EVENTS = "retail_events"
COLLECTION_RETAIL_FEEDBACK = "retail_feedback"
COLLECTION_RETAIL_MEMORY = "retail_session_memory"

CATEGORIES = (
    "All Categories",
    "Electronics",
    "Footwear & Apparel",
    "Home & Living",
    "Fitness & Wearables",
    "Travel & Accessories",
)


def format_inr(amount: float | int) -> str:
    """Format an integer/float price cleanly using the Indian Rupee symbol."""
    val = int(round(float(amount)))
    return f"₹{val:,}"


def compute_effective_price(sku: dict[str, Any]) -> dict[str, Any]:
    """Compute real-time discounted INR price, savings, and live stock status."""
    mrp = max(1, int(sku.get("price_inr") or 999))
    disc = max(0, min(85, int(sku.get("discount_pct") or 0)))
    final_price = max(1, int(round(mrp * (1.0 - disc / 100.0))))
    stock = max(0, int(sku.get("stock_qty") or 0))
    if stock == 0:
        stock_status = "Out of Stock"
    elif stock <= 5:
        stock_status = f"Low Stock ({stock} left)"
    else:
        stock_status = f"In Stock ({stock})"
    return {
        "mrp_inr": mrp,
        "discount_pct": disc,
        "final_price_inr": final_price,
        "savings_inr": mrp - final_price,
        "stock_qty": stock,
        "stock_status": stock_status,
        "in_stock": stock > 0,
    }


def save_catalog_skus(
    skus: list[dict[str, Any]],
    replace_existing: bool = False,
    base_dir: Path | None = None,
    prefer_gemini: bool = False,
) -> int:
    if replace_existing:
        delete_records(COLLECTION_RETAIL_CATALOG, base_dir=base_dir)
    if not skus:
        return 0

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    ids: list[str] = []
    docs: list[str] = []
    metas: list[dict[str, Any]] = []
    embeds: list[str] = []

    for sku in skus:
        sid = str(sku.get("sku_id") or f"SKU-{uuid.uuid4().hex[:6].upper()}")
        record = {
            **sku,
            "sku_id": sid,
            "updated_at_utc": now,
        }
        ids.append(sid)
        docs.append(json.dumps(record, ensure_ascii=False))
        tags_str = ", ".join(record.get("tags") or [])
        embeds.append(
            f"{record.get('title', '')} | {record.get('brand', '')} | {record.get('category', '')}\n"
            f"{record.get('description', '')}\nTags: {tags_str}"
        )
        metas.append({
            "sku_id": sid,
            "category": str(record.get("category", "Electronics")),
            "brand": str(record.get("brand", "")),
            "stock_qty": int(record.get("stock_qty") or 0),
            "discount_pct": int(record.get("discount_pct") or 0),
        })

    upsert_records(
        COLLECTION_RETAIL_CATALOG,
        ids=ids,
        documents=docs,
        metadatas=metas,
        texts_to_embed=embeds,
        prefer_gemini=prefer_gemini,
        base_dir=base_dir,
    )
    return len(ids)


def list_catalog_skus(
    category: str | None = None,
    in_stock_only: bool = False,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    where = {"category": category} if (category and category != "All Categories") else None
    res = get_records(COLLECTION_RETAIL_CATALOG, where=where, include=["documents"], base_dir=base_dir)
    out: list[dict[str, Any]] = []
    for raw in res.get("documents") or []:
        if not raw:
            continue
        try:
            sku = json.loads(raw)
        except Exception:
            continue
        if in_stock_only and int(sku.get("stock_qty") or 0) <= 0:
            continue
        out.append(sku)
    out.sort(key=lambda x: (int(x.get("stock_qty") or 0) > 0, int(x.get("discount_pct") or 0), float(x.get("rating") or 0.0)), reverse=True)
    return out


def update_sku_inventory_promo(
    sku_id: str,
    stock_qty: int | None = None,
    discount_pct: int | None = None,
    promo_label: str | None = None,
    base_dir: Path | None = None,
) -> bool:
    res = get_records(COLLECTION_RETAIL_CATALOG, ids=[sku_id], include=["documents"], base_dir=base_dir)
    docs = res.get("documents") or []
    if not docs:
        return False
    sku = json.loads(docs[0])
    if stock_qty is not None:
        sku["stock_qty"] = max(0, int(stock_qty))
    if discount_pct is not None:
        sku["discount_pct"] = max(0, min(85, int(discount_pct)))
    if promo_label is not None:
        sku["promo_label"] = promo_label.strip()
    save_catalog_skus([sku], base_dir=base_dir)
    return True


def apply_category_promo(
    category: str,
    discount_pct: int,
    promo_label: str,
    base_dir: Path | None = None,
) -> int:
    skus = list_catalog_skus(category=category, base_dir=base_dir)
    if not skus:
        return 0
    updated = [{**s, "discount_pct": max(0, min(85, int(discount_pct))), "promo_label": promo_label.strip()} for s in skus]
    return save_catalog_skus(updated, base_dir=base_dir)


def query_catalog_skus(
    query: str,
    top_k: int = 8,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    if not (query or "").strip():
        return []
    hits = query_semantic(
        COLLECTION_RETAIL_CATALOG,
        query_text=query,
        top_k=top_k,
        prefer_gemini=False,
        base_dir=base_dir,
    )
    out: list[dict[str, Any]] = []
    for h in hits:
        try:
            sku = json.loads(h.get("text", "{}"))
        except Exception:
            continue
        out.append({**sku, "similarity": float(h.get("similarity", 0.0))})
    return out


def record_retail_event(
    event_type: str,
    sku_id: str,
    category: str,
    channel_source: str,
    price_inr: int,
    session_token: str,
    base_dir: Path | None = None,
) -> str:
    """Persist impression/click/add_to_cart analytics events into ChromaDB."""
    eid = f"rev-{uuid.uuid4().hex[:10]}"
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = {
        "event_id": eid,
        "event_type": event_type,
        "sku_id": sku_id,
        "category": category,
        "channel_source": channel_source,
        "price_inr": int(price_inr),
        "session_token": session_token,
        "timestamp_utc": now,
    }
    upsert_records(
        COLLECTION_RETAIL_EVENTS,
        ids=[eid],
        documents=[json.dumps(payload, ensure_ascii=False)],
        metadatas=[{
            "event_type": event_type,
            "category": category,
            "channel_source": channel_source,
            "sku_id": sku_id,
        }],
        texts_to_embed=[f"{event_type} {sku_id} {category} {channel_source}"],
        base_dir=base_dir,
    )
    return eid


def list_retail_events(base_dir: Path | None = None) -> list[dict[str, Any]]:
    res = get_records(COLLECTION_RETAIL_EVENTS, include=["documents"], base_dir=base_dir)
    out: list[dict[str, Any]] = []
    for raw in res.get("documents") or []:
        if not raw:
            continue
        try:
            out.append(json.loads(raw))
        except Exception:
            continue
    out.sort(key=lambda x: x.get("timestamp_utc", ""), reverse=True)
    return out


def record_retail_feedback(
    sku_id: str,
    rating: int,
    session_token: str,
    comment: str = "",
    base_dir: Path | None = None,
) -> str:
    fid = f"rfb-{uuid.uuid4().hex[:10]}"
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = {
        "feedback_id": fid,
        "sku_id": sku_id,
        "rating": int(rating),
        "session_token": session_token,
        "comment": (comment or "").strip(),
        "timestamp_utc": now,
    }
    upsert_records(
        COLLECTION_RETAIL_FEEDBACK,
        ids=[fid],
        documents=[json.dumps(payload, ensure_ascii=False)],
        metadatas=[{"sku_id": sku_id, "rating": int(rating), "session_token": session_token}],
        texts_to_embed=[f"sku={sku_id} rating={rating} {comment}"],
        base_dir=base_dir,
    )
    return fid


def list_retail_feedback(base_dir: Path | None = None) -> list[dict[str, Any]]:
    res = get_records(COLLECTION_RETAIL_FEEDBACK, include=["documents"], base_dir=base_dir)
    out: list[dict[str, Any]] = []
    for raw in res.get("documents") or []:
        if not raw:
            continue
        try:
            out.append(json.loads(raw))
        except Exception:
            continue
    out.sort(key=lambda x: x.get("timestamp_utc", ""), reverse=True)
    return out


def record_shopper_signal(
    signal_type: str,
    value: str,
    session_token: str,
    category: str = "",
    base_dir: Path | None = None,
) -> str:
    """Persist anonymized shopper signals (view, search, purchase, dislike) for cross-visit continuity."""
    cleaned_val = (value or "").strip()
    if not cleaned_val:
        return ""
    sig_id = f"sig-{uuid.uuid4().hex[:10]}"
    now = datetime.now(timezone.utc).isoformat()
    payload = {
        "signal_id": sig_id,
        "signal_type": signal_type,
        "value": cleaned_val,
        "category": (category or "").strip(),
        "session_token": session_token,
        "timestamp_utc": now,
    }
    upsert_records(
        COLLECTION_RETAIL_MEMORY,
        ids=[sig_id],
        documents=[json.dumps(payload, ensure_ascii=False)],
        metadatas=[{"session_token": session_token, "signal_type": signal_type}],
        texts_to_embed=[f"{signal_type} {cleaned_val} {category}"],
        base_dir=base_dir,
    )
    return sig_id


def load_shopper_history(
    session_token: str,
    limit: int = 30,
    base_dir: Path | None = None,
) -> dict[str, list[str]]:
    """Load recent anonymized views, searches, purchases, and dislikes for a returning shopper."""
    if not session_token:
        return {"viewed_skus": [], "recent_searches": [], "past_purchases": [], "disliked_skus": []}
    res = get_records(
        COLLECTION_RETAIL_MEMORY,
        where={"session_token": session_token},
        include=["documents"],
        base_dir=base_dir,
    )
    rows: list[dict[str, Any]] = []
    for raw in res.get("documents") or []:
        if not raw:
            continue
        try:
            rows.append(json.loads(raw))
        except Exception:
            continue
    rows.sort(key=lambda x: x.get("timestamp_utc", ""), reverse=True)
    rows = rows[:limit]

    viewed_desc: list[str] = []
    recent_searches: list[str] = []
    past_purchases: list[str] = []
    disliked_skus: list[str] = []
    for row in rows:
        stype = row.get("signal_type")
        val = str(row.get("value") or "").strip()
        if not val:
            continue
        if stype == "view" and len(viewed_desc) < 20:
            viewed_desc.append(val)
        elif stype == "search" and val not in recent_searches and len(recent_searches) < 8:
            recent_searches.append(val)
        elif stype == "purchase" and val not in past_purchases:
            past_purchases.append(val)
        elif stype == "dislike" and val not in disliked_skus:
            disliked_skus.append(val)

    return {
        "viewed_skus": list(reversed(viewed_desc)),
        "recent_searches": recent_searches,
        "past_purchases": past_purchases,
        "disliked_skus": disliked_skus,
    }


def clear_shopper_history(session_token: str, base_dir: Path | None = None) -> int:
    """Clear persisted behavioral signals for the given anonymized shopper session."""
    if not session_token:
        return 0
    return delete_records(COLLECTION_RETAIL_MEMORY, where={"session_token": session_token}, base_dir=base_dir)


def log_retail_event(
    action: str,
    actor_role: str,
    target: str,
    details: dict[str, Any] | None = None,
    base_dir: Path | None = None,
) -> None:
    log_path = (base_dir / "retail_recommender_studio.jsonl") if base_dir is not None else None
    AuditLogger(module="retail_recommender_studio", log_path=log_path).record(
        action=action,
        actor_role=actor_role,
        target=target,
        details=details or {},
    )


def list_retail_audit_events(base_dir: Path | None = None) -> list[dict[str, Any]]:
    return read_audit_events(module="retail_recommender_studio", log_dir=base_dir)


def get_retail_db_stats(base_dir: Path | None = None) -> dict[str, int]:
    return {
        "skus": collection_count(COLLECTION_RETAIL_CATALOG, base_dir=base_dir),
        "events": collection_count(COLLECTION_RETAIL_EVENTS, base_dir=base_dir),
        "feedback": collection_count(COLLECTION_RETAIL_FEEDBACK, base_dir=base_dir),
    }


__all__ = [
    "CATEGORIES",
    "COLLECTION_RETAIL_CATALOG",
    "COLLECTION_RETAIL_EVENTS",
    "COLLECTION_RETAIL_FEEDBACK",
    "COLLECTION_RETAIL_MEMORY",
    "apply_category_promo",
    "clear_shopper_history",
    "compute_effective_price",
    "format_inr",
    "get_retail_db_stats",
    "list_catalog_skus",
    "list_retail_audit_events",
    "list_retail_events",
    "list_retail_feedback",
    "load_shopper_history",
    "log_retail_event",
    "query_catalog_skus",
    "record_retail_event",
    "record_retail_feedback",
    "record_shopper_signal",
    "release_chroma_client",
    "save_catalog_skus",
    "update_sku_inventory_promo",
]
