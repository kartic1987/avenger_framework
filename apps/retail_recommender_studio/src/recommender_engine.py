"""Personalized real-time product recommendation & conversational shopping engine (INR)."""

from collections import Counter
import logging
from pathlib import Path
import re
import sys
import time
from typing import Any

_PARENT_ROOT = Path(__file__).resolve().parents[3]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.llm import LLMClient
from .vector_store import (
    compute_effective_price,
    format_inr,
    list_catalog_skus,
    load_shopper_history,
    log_retail_event,
    query_catalog_skus,
)

_LLM_SINGLETON: LLMClient | None = None
_logger = logging.getLogger(__name__)


def _get_llm_client() -> LLMClient:
    global _LLM_SINGLETON
    if _LLM_SINGLETON is None:
        _LLM_SINGLETON = LLMClient()
    return _LLM_SINGLETON


_STOPWORDS = {
    "under", "below", "less", "than", "within", "max", "maximum", "min", "minimum",
    "budget", "above", "over", "more", "greater", "between", "upto", "up", "at",
    "least", "starting", "with", "for", "from", "by", "brand", "in", "on", "to",
    "of", "is", "are", "was", "were", "be", "been", "being", "am", "im",
    "re", "ve", "ll", "whats", "thats", "wheres",
    "my", "me", "us", "you", "your", "yours", "we", "our", "they", "them",
    "show", "find", "need", "want", "best", "good", "top", "nice", "great",
    "highest", "higest", "lowest", "most", "least", "valued", "rated", "rating",
    "reviewed", "reviews", "expensive", "costliest", "priciest", "costly",
    "cheapest", "cheap", "affordable", "popular", "trending", "biggest", "largest",
    "stock", "right", "now", "inr", "rs", "about", "anything", "something",
    "tell", "gear", "product", "products", "item", "items", "flash", "deal", "deals",
    "matching", "interests", "session", "suggest", "recommend", "recommendation",
    "recommendations", "looking", "look", "search", "please", "pls", "kindly",
    "can", "could", "would", "will", "should", "may", "might", "give", "get",
    "list", "any", "some", "have", "has", "had", "got", "do", "does", "did",
    "what", "which", "where", "who", "when", "how", "much", "many",
    "price", "cost", "available", "availability", "there", "here", "these",
    "those", "this", "that", "it", "its", "options", "option", "choices", "choice",
    "pair", "one", "ones", "help", "hi", "hello", "hey", "like", "prefer",
    "really", "very", "too", "also", "only", "just", "still", "already",
    "worth", "buying", "buy", "key", "specs", "value", "money", "active",
    "check", "regarding", "sell", "selling", "carry", "offer", "offers",
    "discount", "discounted", "sale", "the", "and", "or",
}


def _parse_inr_amount(raw_num: str, k_suffix: str | None = None) -> int | None:
    """Convert matched INR price strings like '10,000' or '10k' into integer rupees."""
    try:
        val = float(raw_num.replace(",", ""))
    except ValueError:
        return None
    if (k_suffix or "").lower() == "k":
        val *= 1000.0
    parsed = int(round(val))
    return parsed if parsed > 0 else None


def parse_search_constraints(
    query_text: str,
    known_brands: set[str] | None = None,
) -> dict[str, Any]:
    """Parse structured INR bounds, brand filters, SKU ID, and product tokens from natural queries."""
    raw = (query_text or "").strip()
    if not raw:
        return {
            "min_price_inr": None,
            "max_price_inr": None,
            "brand_filters": [],
            "brand_mode": "all",
            "sku_id_exact": None,
            "sort_intent": None,
            "tokens": [],
        }

    work = raw.lower()
    sku_match = re.fullmatch(r"sku-[a-z0-9-]+", work)
    if sku_match:
        return {
            "min_price_inr": None,
            "max_price_inr": None,
            "brand_filters": [],
            "brand_mode": "all",
            "sku_id_exact": work,
            "sort_intent": None,
            "tokens": [],
        }

    min_price: int | None = None
    max_price: int | None = None

    def _strip_range(m: re.Match[str]) -> str:
        nonlocal min_price, max_price
        lo = _parse_inr_amount(m.group(1), m.group(2))
        hi = _parse_inr_amount(m.group(3), m.group(4))
        if lo is not None and hi is not None:
            low_v, high_v = min(lo, hi), max(lo, hi)
            min_price = low_v if min_price is None else max(min_price, low_v)
            max_price = high_v if max_price is None else min(max_price, high_v)
        return " "

    work = re.sub(
        r"(?:between|from)\s+(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k)?\s*"
        r"(?:and|to|-)\s*(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k)?\b",
        _strip_range,
        work,
        flags=re.IGNORECASE,
    )

    def _strip_min(m: re.Match[str]) -> str:
        nonlocal min_price
        val = _parse_inr_amount(m.group(1), m.group(2))
        if val is not None:
            min_price = val if min_price is None else max(min_price, val)
        return " "

    work = re.sub(
        r"(?:above|over|more\s+than|greater\s+than|at\s*least|min(?:imum)?|starting\s+(?:at|from)|>=?)\s*"
        r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k)?\b",
        _strip_min,
        work,
        flags=re.IGNORECASE,
    )
    work = re.sub(
        r"\b(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k)?\s*\+",
        _strip_min,
        work,
        flags=re.IGNORECASE,
    )

    def _strip_max(m: re.Match[str]) -> str:
        nonlocal max_price
        val = _parse_inr_amount(m.group(1), m.group(2))
        if val is not None:
            max_price = val if max_price is None else min(max_price, val)
        return " "

    work = re.sub(
        r"(?:under|below|less\s+than|upto|up\s+to|within|max(?:imum)?|budget(?:\s+of)?|<=?)\s*"
        r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k)?\b",
        _strip_max,
        work,
        flags=re.IGNORECASE,
    )

    brand_filters: list[str] = []

    def _strip_explicit_brand(m: re.Match[str]) -> str:
        cand = m.group(1).strip().lower()
        if not cand.isdigit() and cand not in {"rs", "inr"} and cand not in _STOPWORDS:
            if cand not in brand_filters:
                brand_filters.append(cand)
            return " "
        return m.group(0)

    work = re.sub(
        r"\b(?:from|by|brand)\s+([a-z0-9][a-z0-9&-]{1,24})\b",
        _strip_explicit_brand,
        work,
        flags=re.IGNORECASE,
    )

    for b in sorted({str(x).strip().lower() for x in (known_brands or set()) if str(x).strip()}, key=len, reverse=True):
        if re.search(rf"\b{re.escape(b)}\b", work):
            if b not in brand_filters:
                brand_filters.append(b)
            work = re.sub(rf"\b{re.escape(b)}\b", " ", work)

    sort_intent: str | None = None
    if re.search(
        r"\b(?:highest|higest|top|best|most)\s+(?:rated|rating|reviewed|reviews|popular)\b"
        r"|\b(?:top[- ]?rated|highest[- ]?rated|best[- ]?rated|rated|rating|popular|trending)\b",
        work,
    ):
        sort_intent = "rating_desc"
    elif re.search(
        r"\b(?:cheapest|lowest\s+price[sd]?|least\s+expensive|most\s+affordable|lowest\s+cost)\b",
        work,
    ):
        sort_intent = "price_asc"
    elif re.search(
        r"\b(?:highest|higest|biggest|largest|max(?:imum)?|best|top)\s+(?:discount[s]?|offer[s]?|deal[s]?|saving[s]?|off)\b",
        work,
    ):
        sort_intent = "discount_desc"
    elif re.search(
        r"\b(?:highest|higest|max(?:imum)?|top|most)\s+(?:price[sd]?|valued?|costly|expensive|cost|premium)\b"
        r"|\b(?:expensive|costliest|priciest|costly|valued)\b",
        work,
    ):
        sort_intent = "price_desc"

    brand_mode = "any" if (len(brand_filters) > 1 and re.search(r"\bor\b", raw.lower())) else "all"
    raw_tokens = re.findall(r"[a-z0-9]{2,}", work)
    tokens = [
        tok for tok in dict.fromkeys(raw_tokens)
        if tok not in _STOPWORDS and not tok.isdigit() and not re.fullmatch(r"\d+k", tok)
    ]

    return {
        "min_price_inr": min_price,
        "max_price_inr": max_price,
        "brand_filters": brand_filters,
        "brand_mode": brand_mode,
        "sku_id_exact": None,
        "sort_intent": sort_intent,
        "tokens": tokens,
    }


def extract_search_tokens(text: str) -> list[str]:
    """Extract meaningful product/feature query tokens (ignoring budget bounds and filler)."""
    return parse_search_constraints(text)["tokens"]


def _token_pattern(tok: str) -> str:
    """Build word-start pattern handling regular plurals without false substring matches like anc->resistance."""
    if tok.endswith("es") and len(tok) > 5:
        return rf"\b(?:{re.escape(tok)}|{re.escape(tok[:-1])}|{re.escape(tok[:-2])})"
    if tok.endswith("s") and not tok.endswith("ss") and len(tok) > 4:
        return rf"\b(?:{re.escape(tok)}|{re.escape(tok[:-1])})"
    return rf"\b{re.escape(tok)}"


def sku_token_matches(sku: dict[str, Any], tokens: list[str]) -> int:
    """Count word-start matches across SKU fields so short tokens like 'anc' don't match 'resistance'."""
    if not tokens:
        return 0
    blob = (
        f"{sku.get('sku_id', '')} {sku.get('title', '')} {sku.get('brand', '')} "
        f"{sku.get('category', '')} {sku.get('description', '')} {' '.join(sku.get('tags') or [])}"
    ).lower()
    return sum(1 for tok in tokens if re.search(_token_pattern(tok), blob))


def filter_skus_by_query(skus: list[dict[str, Any]], query_text: str) -> list[dict[str, Any]]:
    """Filter SKUs strictly by parsed INR price bounds, brand constraints, SKU ID, and product tokens."""
    known_brands = {str(s.get("brand") or "").strip().lower() for s in skus if s.get("brand")}
    constraints = parse_search_constraints(query_text, known_brands=known_brands)

    if constraints["sku_id_exact"]:
        target_sid = constraints["sku_id_exact"]
        return [s for s in skus if str(s.get("sku_id") or "").strip().lower() == target_sid]

    min_p = constraints["min_price_inr"]
    max_p = constraints["max_price_inr"]
    brand_filters = constraints["brand_filters"]
    brand_mode = constraints["brand_mode"]
    tokens = constraints["tokens"]

    if min_p is None and max_p is None and not brand_filters and not tokens:
        return skus

    matched: list[dict[str, Any]] = []
    for sku in skus:
        if min_p is not None or max_p is not None:
            eff_price = compute_effective_price(sku)["final_price_inr"]
            if min_p is not None and eff_price < min_p:
                continue
            if max_p is not None and eff_price > max_p:
                continue

        if brand_filters:
            sku_brand = str(sku.get("brand") or "").strip().lower()
            matcher = any if brand_mode == "any" else all
            if not matcher(bf == sku_brand or re.search(rf"\b{re.escape(bf)}\b", sku_brand) for bf in brand_filters):
                continue

        if tokens and sku_token_matches(sku, tokens) < len(tokens):
            continue

        matched.append(sku)

    return matched


def extract_budget_inr(text: str) -> int | None:
    """Extract upper INR price budget from shopper queries like 'under Rs 3,500' or 'below ₹5000'."""
    return parse_search_constraints(text)["max_price_inr"]


def recommend_products(
    anonymized_session: dict[str, Any],
    query_text: str = "",
    top_k: int = 4,
    use_ai: bool = False,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Rank in-stock products using anonymized session context, live stock, and active promos."""
    t0 = time.perf_counter()
    all_skus = list_catalog_skus(base_dir=base_dir)
    sku_lookup = {s["sku_id"]: s for s in all_skus}
    known_brands = {str(s.get("brand") or "").strip().lower() for s in all_skus if s.get("brand")}

    viewed_ids = list(anonymized_session.get("viewed_skus") or [])
    cart_ids = set(anonymized_session.get("cart_skus") or [])
    past_ids = set(anonymized_session.get("past_purchases") or [])
    disliked_ids = set(anonymized_session.get("disliked_skus") or [])
    pref_cats = set(anonymized_session.get("preferred_categories") or [])
    recent_searches = list(anonymized_session.get("recent_searches") or [])

    session_token = str(anonymized_session.get("session_token") or "")
    gdpr_consent = bool(anonymized_session.get("gdpr_consent", True))
    if gdpr_consent and session_token and not anonymized_session.get("history_hydrated"):
        persisted = load_shopper_history(session_token, base_dir=base_dir)
        if not viewed_ids:
            viewed_ids = persisted["viewed_skus"]
        if not recent_searches:
            recent_searches = persisted["recent_searches"]
        past_ids |= set(persisted["past_purchases"])
        disliked_ids |= set(persisted["disliked_skus"])

    constraints = parse_search_constraints(query_text, known_brands=known_brands)
    sort_intent = constraints.get("sort_intent")
    max_budget = constraints["max_price_inr"] or int(anonymized_session.get("budget_max_inr") or 100000)

    has_active_query = bool(query_text.strip())
    has_behavior = has_active_query or bool(viewed_ids) or bool(recent_searches)

    # Extract keyword/brand intent from recent searches (used when search bar is empty / on next visit)
    recent_search_tokens: list[str] = []
    recent_search_brands: set[str] = set()
    for rq in recent_searches[:3]:
        rc = parse_search_constraints(rq, known_brands=known_brands)
        for tok in rc["tokens"]:
            if tok not in recent_search_tokens:
                recent_search_tokens.append(tok)
        recent_search_brands.update(rc["brand_filters"])

    # Build semantic context string strictly from anonymized signals
    recent_unique_views = list(dict.fromkeys(reversed(viewed_ids)))[:3]
    context_parts: list[str] = []
    if has_active_query:
        context_parts.append(query_text.strip())
    elif recent_searches:
        context_parts.extend(recent_searches[:2])
    for sid in recent_unique_views + list(cart_ids)[:2]:
        ref = sku_lookup.get(sid)
        if ref:
            context_parts.append(f"{ref.get('title', '')} {ref.get('category', '')} {' '.join(ref.get('tags') or [])}")
    if pref_cats and not has_behavior:
        context_parts.append("Preferred categories: " + ", ".join(sorted(pref_cats)))
    if anonymized_session.get("anonymized_note") and not has_behavior:
        context_parts.append(str(anonymized_session["anonymized_note"]))

    semantic_query = " | ".join(p for p in context_parts if p).strip() or "popular wireless running home deals"
    sem_hits = query_catalog_skus(semantic_query, top_k=min(24, max(8, len(all_skus))), base_dir=base_dir)
    sem_map = {h["sku_id"]: float(h.get("similarity", 0.0)) for h in sem_hits}

    q_tokens = constraints["tokens"]
    view_counts = Counter(viewed_ids)
    viewed_cat_counts = Counter(sku_lookup[sid]["category"] for sid in viewed_ids if sid in sku_lookup)
    latest_viewed_sid = viewed_ids[-1] if viewed_ids else None

    excluded_out_of_stock = 0
    in_stock_eligible: list[dict[str, Any]] = []
    for sku in all_skus:
        pricing = compute_effective_price(sku)
        if not pricing["in_stock"]:
            excluded_out_of_stock += 1
            continue
        if sku["sku_id"] in cart_ids:
            continue
        in_stock_eligible.append(sku)

    filtered_skus = filter_skus_by_query(in_stock_eligible, query_text) if has_active_query else in_stock_eligible
    eligible = [(sku, compute_effective_price(sku)) for sku in filtered_skus]

    scored: list[tuple[float, dict[str, Any], str]] = []
    for sku, pricing in eligible:
        sid = sku["sku_id"]
        final_price = pricing["final_price_inr"]
        rating = float(sku.get("rating") or 0.0)
        discount_pct = int(pricing["discount_pct"] or 0)
        score = sem_map.get(sid, 0.0) * 3.0 if has_behavior else 0.0
        reasons: list[str] = []

        if has_active_query and (
            sid.lower() in query_text.lower() or (sku.get("title") and sku["title"].lower() in query_text.lower())
        ):
            score += 6.0
            reasons.append("Selected product")

        kw_matches = sku_token_matches(sku, q_tokens)
        if kw_matches:
            score += kw_matches * 2.0
            reasons.append("Matches search intent")

        # When browsing or returning (empty search box), honor live/recent views & searches first
        if not has_active_query and has_behavior:
            view_cnt = view_counts.get(sid, 0)
            if view_cnt > 0 and sid not in past_ids and sid not in disliked_ids:
                recency_bonus = 0.8 if sid == latest_viewed_sid else 0.0
                score += 2.6 + recency_bonus + min(1.2, max(0, view_cnt - 1) * 0.4)
                reasons.append(f"Viewed {view_cnt}x recently" if view_cnt >= 2 else "Viewed recently")

            cat_views = viewed_cat_counts.get(sku.get("category", ""), 0)
            if cat_views > 0 and sid not in view_counts:
                score += min(3.8, 2.8 + cat_views * 0.4)
                reasons.append("Similar to viewed items")
            elif cat_views > 0:
                score += min(1.4, cat_views * 0.4)

            if recent_search_tokens:
                rs_matches = sku_token_matches(sku, recent_search_tokens)
                if rs_matches > 0:
                    score += min(4.2, rs_matches * 2.1)
                    reasons.append("From recent searches")
            sku_brand = str(sku.get("brand") or "").strip().lower()
            if recent_search_brands and sku_brand in recent_search_brands:
                score += 1.6
                if "From recent searches" not in reasons:
                    reasons.append("Matches searched brand")

        # Cold-start: rank strictly by Profile Interests + Highest Rating + Highest Discount
        if sku.get("category") in pref_cats:
            score += 0.5 if has_behavior else 5.0
            if not has_behavior:
                reasons.append(f"Matches your {sku.get('category')} interest")

        # Rating & discount always carry strong weight for same/similar & cold-start ranking
        score += rating * 1.4
        if discount_pct > 0:
            score += min(3.5, discount_pct / 8.0)
            promo_txt = sku.get("promo_label") or "Active Promo"
            reasons.append(f"{discount_pct}% {promo_txt}")

        if final_price <= max_budget:
            score += 0.5
        else:
            score -= 0.4

        if pricing["stock_qty"] <= 5:
            reasons.append(f"Low stock ({pricing['stock_qty']} left)")

        if sid in past_ids:
            score -= 4.5
        if sid in disliked_ids:
            score -= 5.0

        if sort_intent == "price_desc":
            reasons.insert(0, f"Highest INR value ({format_inr(final_price)})")
        elif sort_intent == "price_asc":
            reasons.insert(0, f"Lowest INR price ({format_inr(final_price)})")
        elif sort_intent == "rating_desc":
            reasons.insert(0, f"Top-rated ({rating:.1f}★)")
        elif sort_intent == "discount_desc" and discount_pct > 0:
            reasons.insert(0, f"{discount_pct}% OFF")

        rationale = " · ".join(reasons[:3]) if reasons else f"Top-rated in {sku.get('category')} ({sku.get('rating')}★)"
        scored.append((score, {**sku, **pricing, "ai_rationale": rationale}, rationale))

    if sort_intent == "price_desc":
        scored.sort(key=lambda item: (int(item[1].get("final_price_inr", 0)), float(item[1].get("rating", 0.0)), item[0]), reverse=True)
    elif sort_intent == "price_asc":
        scored.sort(key=lambda item: (-int(item[1].get("final_price_inr", 0)), float(item[1].get("rating", 0.0)), item[0]), reverse=True)
    elif sort_intent == "rating_desc":
        scored.sort(key=lambda item: (float(item[1].get("rating", 0.0)), int(item[1].get("review_count", 0)), item[0]), reverse=True)
    elif sort_intent == "discount_desc":
        scored.sort(key=lambda item: (int(item[1].get("discount_pct", 0)), float(item[1].get("rating", 0.0)), item[0]), reverse=True)
    else:
        scored.sort(key=lambda item: (item[0], float(item[1].get("rating", 0.0)), item[1].get("discount_pct", 0)), reverse=True)
    picks = [item[1] for item in scored[:top_k]]
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    log_retail_event(
        action="RECOMMENDATION_GENERATED",
        actor_role=str(anonymized_session.get("session_token", "ANON-GUEST")),
        target=",".join(p["sku_id"] for p in picks) or "NONE",
        details={
            "gdpr_consent": bool(anonymized_session.get("gdpr_consent", True)),
            "excluded_out_of_stock": excluded_out_of_stock,
            "promos_highlighted": sum(1 for p in picks if p.get("discount_pct", 0) > 0),
            "budget_cap_inr": max_budget,
            "latency_ms": elapsed_ms,
        },
        base_dir=base_dir,
    )

    return {
        "recommendations": picks,
        "excluded_out_of_stock": excluded_out_of_stock,
        "latency_ms": elapsed_ms,
        "budget_cap_inr": max_budget,
    }


def answer_shopping_assistant(
    question: str,
    anonymized_session: dict[str, Any],
    use_ai: bool = True,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Conversational shopping assistant grounded strictly in real-time inventory & INR pricing."""
    rec_bundle = recommend_products(
        anonymized_session=anonymized_session,
        query_text=question,
        top_k=4,
        use_ai=use_ai,
        base_dir=base_dir,
    )
    picks = rec_bundle["recommendations"]
    if not picks:
        return {
            "reply": (
                "No in-stock products matched those exact budget/inventory constraints right now. "
                "Try relaxing your price limit or check **Inventory, Pricing & Catalog API**."
            ),
            "products": [],
            "mode": "Live Inventory Filter (0 matches)",
            "latency_ms": rec_bundle["latency_ms"],
        }

    mode = "ChromaDB + Live Inventory/Promo Engine"
    if use_ai:
        try:
            client = _get_llm_client()
            if client.is_live:
                sku_lines = "\n".join(
                    f"- {p['sku_id']} | {p['title']} ({p.get('brand', '')}) | {p['category']} | Price: {format_inr(p['final_price_inr'])} "
                    f"(MRP {format_inr(p['mrp_inr'])}, {p['discount_pct']}% off {p.get('promo_label', '')}) | "
                    f"Stock: {p['stock_status']} | Rating: {p.get('rating', 4.5)}★ | Specs: {p.get('description', '')}"
                    for p in picks
                )
                prompt = (
                    f"Anonymized Session: {anonymized_session.get('session_token')} | "
                    f"Viewed: {anonymized_session.get('viewed_skus')} | Cart: {anonymized_session.get('cart_skus')}\n"
                    f"Shopper Question: {question}\n\n"
                    f"Live In-Stock Catalog Matches (INR):\n{sku_lines}\n\n"
                    "Give a concise 2-3 sentence answer directly addressing the shopper's question using INR (₹) pricing, "
                    "specs, and active deals from above. Do NOT repeat a long bullet list of SKUs because the UI already "
                    "renders individual product cards with Add-to-Cart buttons directly beneath your reply."
                )
                ai_reply = client.generate(
                    prompt,
                    system_instruction=(
                        "You are ShopSense AI, an embedded retail shopping assistant. Cite only SKUs, specs, INR prices, "
                        "and live stock statuses present in the context."
                    ),
                    use_case="AI Shopping Assistant",
                    studio="retail_recommender_studio",
                    query_summary=question,
                )
                if ai_reply and "DEMO MODE" not in ai_reply:
                    return {
                        "reply": ai_reply,
                        "products": picks,
                        "mode": f"ChromaDB + Gemini AI ({client.model})",
                        "latency_ms": rec_bundle["latency_ms"],
                    }
        except Exception as exc:
            _logger.warning("AI Shopping Assistant LLM fallback triggered: %s", exc)

    min_price = min(p["final_price_inr"] for p in picks)
    return {
        "reply": (
            f"Found **{len(picks)}** in-stock match(es) starting at **{format_inr(min_price)}** "
            f"(excluded `{rec_bundle['excluded_out_of_stock']}` out-of-stock SKU(s)). Pick an option below:"
        ),
        "products": picks,
        "mode": mode,
        "latency_ms": rec_bundle["latency_ms"],
    }


def answer_product_question(
    question: str,
    sku: dict[str, Any],
    use_ai: bool = True,
) -> dict[str, Any]:
    """Answer any shopper question strictly grounded in a single viewed product's details & live INR pricing."""
    t0 = time.perf_counter()
    pricing = compute_effective_price(sku)
    mode = "Product Catalog Grounding"

    if use_ai:
        try:
            client = _get_llm_client()
            if client.is_live:
                prompt = (
                    f"Product: {sku.get('title')} (SKU: {sku.get('sku_id')})\n"
                    f"Brand: {sku.get('brand', '')} | Category: {sku.get('category', '')}\n"
                    f"Active INR Price: {format_inr(pricing['final_price_inr'])} "
                    f"(MRP {format_inr(pricing['mrp_inr'])}, {pricing['discount_pct']}% off {sku.get('promo_label', '')})\n"
                    f"Availability: {pricing['stock_status']}\n"
                    f"Rating: {sku.get('rating', 4.5)} stars ({sku.get('review_count', 0)} reviews)\n"
                    f"Description: {sku.get('description', '')}\n"
                    f"Tags: {', '.join(sku.get('tags') or [])}\n\n"
                    f"Customer Question: {question}\n\n"
                    "Answer the customer's question concisely (2-4 sentences) using the verified product facts above. "
                    "Evaluate practical suitability honestly (for example, road running shoes vs trekking trails) based on its listed category and design, "
                    "include live INR (₹) pricing or stock only if relevant, and never invent unlisted hardware/material specs."
                )
                ai_reply = client.generate(
                    prompt,
                    system_instruction=(
                        "You are ShopSense AI, a helpful product specialist. Give practical buying guidance grounded in listed product facts without inventing specs."
                    ),
                    use_case="Product Detail Q&A",
                    studio="retail_recommender_studio",
                    query_summary=f"{sku.get('title', sku.get('sku_id', ''))}: {question}",
                )
                if ai_reply and "DEMO MODE" not in ai_reply:
                    return {
                        "reply": ai_reply,
                        "mode": f"Product AI ({client.model})",
                        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                    }
        except Exception as exc:
            _logger.warning("Product Detail Q&A LLM fallback triggered: %s", exc)

    promo_str = (
        f" currently **{pricing['discount_pct']}% OFF** ({format_inr(pricing['final_price_inr'])} vs MRP {format_inr(pricing['mrp_inr'])})"
        if pricing["discount_pct"] > 0
        else f" priced at **{format_inr(pricing['final_price_inr'])}**"
    )
    return {
        "reply": (
            f"**{sku.get('title')}** (*{sku.get('brand', '')}*, {sku.get('rating', 4.5)}★) is{promo_str} and **{pricing['stock_status']}**. "
            f"{sku.get('description', '')}"
        ),
        "mode": mode,
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }
