"""Live external retail API sync (DummyJSON -> INR) & CSV/JSON/ZIP catalog ingestion."""

import csv
import io
import json
from pathlib import Path, PurePosixPath
from typing import Any
import urllib.error
import urllib.request
import uuid
import zipfile

_CAT_MAP = {
    "smartphones": ("Electronics", "assets/electronics.svg"),
    "laptops": ("Electronics", "assets/electronics.svg"),
    "mobile-accessories": ("Electronics", "assets/electronics.svg"),
    "tablets": ("Electronics", "assets/electronics.svg"),
    "mens-shoes": ("Footwear & Apparel", "assets/footwear.svg"),
    "womens-shoes": ("Footwear & Apparel", "assets/footwear.svg"),
    "mens-shirts": ("Footwear & Apparel", "assets/footwear.svg"),
    "womens-dresses": ("Footwear & Apparel", "assets/footwear.svg"),
    "sports-accessories": ("Fitness & Wearables", "assets/fitness.svg"),
    "mens-watches": ("Fitness & Wearables", "assets/fitness.svg"),
    "womens-watches": ("Fitness & Wearables", "assets/fitness.svg"),
    "home-decoration": ("Home & Living", "assets/home.svg"),
    "furniture": ("Home & Living", "assets/home.svg"),
    "kitchen-accessories": ("Home & Living", "assets/home.svg"),
    "womens-bags": ("Travel & Accessories", "assets/accessories.svg"),
    "sunglasses": ("Travel & Accessories", "assets/accessories.svg"),
}


def _usd_to_inr_retail(usd_price: float) -> int:
    inr = max(299, int(round((float(usd_price) * 85.0) / 50.0) * 50) - 1)
    return inr


def sync_live_dummyjson_catalog(limit: int = 24) -> list[dict[str, Any]]:
    """Fetch live e-commerce SKUs with photos/ratings from DummyJSON API and normalize to INR."""
    url = f"https://dummyjson.com/products?limit={max(6, min(60, int(limit)))}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ShopSenseAI/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
        raise RuntimeError(f"Could not reach live product API: {exc}") from exc

    raw_products = payload.get("products") or []
    if not raw_products:
        raise ValueError("Live product API returned zero SKUs.")

    catalog: list[dict[str, Any]] = []
    for item in raw_products:
        raw_cat = str(item.get("category", "general")).lower()
        norm_cat, fallback_img = _CAT_MAP.get(raw_cat, ("Home & Living", "assets/home.svg"))
        disc = int(round(float(item.get("discountPercentage") or 0.0)))
        disc = max(0, min(50, disc))
        promo_label = "Live API Deal" if disc >= 12 else ("Saver Offer" if disc >= 5 else "")
        img_url = str(item.get("thumbnail") or (item.get("images") or [""])[0] or fallback_img)
        tags = list(dict.fromkeys([raw_cat, norm_cat.lower()] + [str(t).lower() for t in (item.get("tags") or [])]))
        catalog.append({
            "sku_id": f"LIVE-{item.get('id', uuid.uuid4().hex[:5])}",
            "title": str(item.get("title", "Product"))[:90],
            "brand": str(item.get("brand") or "Global Retail"),
            "category": norm_cat,
            "description": str(item.get("description", ""))[:320],
            "price_inr": _usd_to_inr_retail(float(item.get("price") or 29.99)),
            "discount_pct": disc,
            "promo_label": promo_label,
            "stock_qty": max(0, int(item.get("stock") or 0)),
            "rating": round(float(item.get("rating") or 4.3), 1),
            "review_count": max(25, len(item.get("reviews") or []) * 45 + 120),
            "image_ref": img_url,
            "tags": tags,
        })
    return catalog


def _parse_catalog_bytes(filename: str, data: bytes) -> list[dict[str, Any]]:
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        reader = csv.DictReader(io.StringIO(data.decode("utf-8", errors="replace")))
        rows = list(reader)
    elif ext == ".json":
        raw = json.loads(data.decode("utf-8", errors="replace"))
        rows = raw if isinstance(raw, list) else (raw.get("products") or [raw])
    else:
        return []

    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = str(row.get("title") or row.get("name") or "").strip()
        if not title:
            continue
        price_val = row.get("price_inr") or row.get("price") or 1499
        cat = str(row.get("category") or "Electronics").strip()
        fallback_img = {
            "Electronics": "assets/electronics.svg",
            "Footwear & Apparel": "assets/footwear.svg",
            "Home & Living": "assets/home.svg",
            "Fitness & Wearables": "assets/fitness.svg",
            "Travel & Accessories": "assets/accessories.svg",
        }.get(cat, "assets/electronics.svg")
        raw_tags = row.get("tags") or ""
        tags = (
            [t.strip().lower() for t in raw_tags.split(",") if t.strip()]
            if isinstance(raw_tags, str)
            else [str(t).lower() for t in raw_tags]
        )
        out.append({
            "sku_id": str(row.get("sku_id") or f"UPL-{uuid.uuid4().hex[:6].upper()}"),
            "title": title[:95],
            "brand": str(row.get("brand") or "Partner Brand"),
            "category": cat,
            "description": str(row.get("description") or title)[:320],
            "price_inr": max(99, int(float(price_val))),
            "discount_pct": max(0, min(80, int(float(row.get("discount_pct") or 0)))),
            "promo_label": str(row.get("promo_label") or ""),
            "stock_qty": max(0, int(float(row.get("stock_qty") or 10))),
            "rating": round(float(row.get("rating") or 4.5), 1),
            "review_count": int(float(row.get("review_count") or 100)),
            "image_ref": str(row.get("image_ref") or row.get("thumbnail") or fallback_img),
            "tags": tags or [cat.lower()],
        })
    return out


def parse_uploaded_catalog_files(uploaded_files: list[Any]) -> list[dict[str, Any]]:
    """Parse uploaded CSV, JSON, or ZIP retail product feeds with Zip-Slip protection."""
    parsed: list[dict[str, Any]] = []
    for uf in uploaded_files:
        name = uf.name
        data = uf.getvalue()
        if Path(name).suffix.lower() == ".zip":
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    rel_parts = [p for p in PurePosixPath(info.filename.replace("\\", "/")).parts if p not in ("", ".")]
                    if not rel_parts or ".." in rel_parts or ":" in rel_parts[0]:
                        raise ValueError(f"Unsafe ZIP entry path rejected: {info.filename}")
                    if Path(rel_parts[-1]).suffix.lower() in {".csv", ".json"}:
                        parsed.extend(_parse_catalog_bytes(rel_parts[-1], zf.read(info)))
        else:
            parsed.extend(_parse_catalog_bytes(name, data))

    if not parsed:
        raise ValueError("No valid SKU rows found in the uploaded CSV/JSON/ZIP files.")
    return parsed
