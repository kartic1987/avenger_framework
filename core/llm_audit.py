"""Persistent cross-studio LLM token usage audit ledger backed by ChromaDB."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any
import uuid

from core.vector_db import (
    COLLECTION_AUDIT_EVENTS,
    delete_records,
    get_records,
    upsert_records,
)

MODULE_LLM_USAGE = "llm_token_usage"
IST_TZ = timezone(timedelta(hours=5, minutes=30))


def format_timestamp_ist(ts_str: str) -> str:
    """Convert an ISO timestamp string (UTC or offset-aware) into formatted IST."""
    raw = (ts_str or "").strip()
    if not raw:
        return "—"
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(IST_TZ).strftime("%Y-%m-%d %H:%M:%S IST")
    except Exception:
        return raw

STUDIO_LABELS: dict[str, str] = {
    "retail_recommender_studio": "ShopSense Retail",
    "legacy_doc_studio": "Legacy Doc Studio",
    "research_insight_studio": "Research Insight Studio",
    "core": "Core Runtime",
}


def estimate_tokens(text: str) -> int:
    """Fast heuristic token count (~4 chars/token) when provider usage metadata is unavailable."""
    cleaned = (text or "").strip()
    if not cleaned:
        return 0
    return max(1, (len(cleaned) + 3) // 4)


def format_studio_label(studio: str) -> str:
    key = (studio or "core").strip()
    return STUDIO_LABELS.get(key, key.replace("_", " ").title())


def record_llm_usage(
    use_case: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int | None = None,
    studio: str = "core",
    latency_ms: float = 0.0,
    token_source: str = "usage_metadata",
    status: str = "LIVE",
    prompt_preview: str = "",
    query_detail: str = "",
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Persist an LLM token usage audit event to ChromaDB."""
    p_tok = max(0, int(prompt_tokens or 0))
    c_tok = max(0, int(completion_tokens or 0))
    t_tok = max(p_tok + c_tok, int(total_tokens)) if total_tokens is not None else (p_tok + c_tok)
    uc_name = (use_case or "General LLM Call").strip() or "General LLM Call"
    st_name = (studio or "core").strip() or "core"
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    detail_txt = (query_detail or prompt_preview or "").strip().replace("\n", " ")[:220]

    record = {
        "event_id": f"tok-{uuid.uuid4().hex[:12]}",
        "timestamp_utc": ts,
        "timestamp_ist": format_timestamp_ist(ts),
        "module": MODULE_LLM_USAGE,
        "use_case": uc_name,
        "studio": st_name,
        "model": str(model or "unknown"),
        "prompt_tokens": p_tok,
        "completion_tokens": c_tok,
        "total_tokens": t_tok,
        "latency_ms": round(float(latency_ms or 0.0), 1),
        "token_source": str(token_source or "usage_metadata"),
        "status": str(status or "LIVE"),
        "query_detail": detail_txt,
        "prompt_preview": (prompt_preview or "").strip()[:140],
    }

    upsert_records(
        COLLECTION_AUDIT_EVENTS,
        ids=[record["event_id"]],
        documents=[json.dumps(record, ensure_ascii=False)],
        metadatas=[
            {
                "module": MODULE_LLM_USAGE,
                "studio": st_name,
                "use_case": uc_name,
                "model": record["model"],
                "status": record["status"],
                "timestamp_utc": ts,
            }
        ],
        texts_to_embed=[f"{uc_name} {st_name} {record['model']} {record['status']}"],
        prefer_gemini=False,
        base_dir=base_dir,
    )
    return record


def list_llm_usage_events(
    studio: str | None = None,
    use_case: str | None = None,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Return persisted LLM token usage events ordered newest first."""
    res = get_records(
        COLLECTION_AUDIT_EVENTS,
        where={"module": MODULE_LLM_USAGE},
        include=["documents"],
        base_dir=base_dir,
    )
    events: list[dict[str, Any]] = []
    studio_f = (studio or "").strip()
    uc_f = (use_case or "").strip()
    for doc_txt in res.get("documents") or []:
        if not doc_txt:
            continue
        try:
            ev = json.loads(doc_txt)
        except Exception:
            continue
        if studio_f and studio_f != "All Studios" and ev.get("studio") != studio_f:
            continue
        if uc_f and ev.get("use_case") != uc_f:
            continue
        events.append(ev)
    events.sort(key=lambda item: item.get("timestamp_utc", ""), reverse=True)
    return events


def summarize_llm_usage(
    studio: str | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Aggregate LLM token counts, averages, chart series, and recent calls per use case."""
    events = list_llm_usage_events(studio=studio, base_dir=base_dir)
    total_calls = len(events)
    live_calls = sum(1 for e in events if e.get("status") == "LIVE")
    estimated_calls = sum(1 for e in events if e.get("token_source") != "usage_metadata")
    total_prompt = sum(int(e.get("prompt_tokens") or 0) for e in events)
    total_completion = sum(int(e.get("completion_tokens") or 0) for e in events)
    total_tokens = sum(int(e.get("total_tokens") or 0) for e in events)
    avg_tokens = round(total_tokens / total_calls) if total_calls else 0
    avg_latency = round(sum(float(e.get("latency_ms") or 0.0) for e in events) / total_calls, 1) if total_calls else 0.0

    grouped: dict[tuple[str, str], dict[str, Any]] = defaultdict(
        lambda: {
            "use_case": "",
            "studio": "",
            "calls": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "latency_sum": 0.0,
            "last_model": "",
            "last_used_utc": "",
        }
    )
    for ev in events:
        uc = str(ev.get("use_case") or "General LLM Call")
        st = str(ev.get("studio") or "core")
        bucket = grouped[(uc, st)]
        bucket["use_case"] = uc
        bucket["studio"] = st
        bucket["calls"] += 1
        bucket["prompt_tokens"] += int(ev.get("prompt_tokens") or 0)
        bucket["completion_tokens"] += int(ev.get("completion_tokens") or 0)
        bucket["total_tokens"] += int(ev.get("total_tokens") or 0)
        bucket["latency_sum"] += float(ev.get("latency_ms") or 0.0)
        ts = str(ev.get("timestamp_utc") or "")
        if ts >= bucket["last_used_utc"]:
            bucket["last_used_utc"] = ts
            bucket["last_model"] = str(ev.get("model") or "")

    by_use_case: list[dict[str, Any]] = []
    for bucket in grouped.values():
        calls = bucket["calls"]
        tot = bucket["total_tokens"]
        by_use_case.append(
            {
                "use_case": bucket["use_case"],
                "studio": bucket["studio"],
                "studio_label": format_studio_label(bucket["studio"]),
                "calls": calls,
                "prompt_tokens": bucket["prompt_tokens"],
                "completion_tokens": bucket["completion_tokens"],
                "total_tokens": tot,
                "avg_tokens": round(tot / calls) if calls else 0,
                "avg_latency_ms": round(bucket["latency_sum"] / calls, 1) if calls else 0.0,
                "share_pct": round((tot / total_tokens) * 100.0, 1) if total_tokens else 0.0,
                "last_model": bucket["last_model"],
                "last_used_utc": bucket["last_used_utc"],
            }
        )
    by_use_case.sort(key=lambda item: (item["total_tokens"], item["calls"]), reverse=True)

    # Combine across studios if the same use_case label appears cleanly for chart readability
    uc_chart_totals: dict[str, int] = defaultdict(int)
    for row in by_use_case:
        uc_chart_totals[row["use_case"]] += int(row["total_tokens"])
    chart_data = [
        {"name": name, "value": val}
        for name, val in sorted(uc_chart_totals.items(), key=lambda kv: kv[1], reverse=True)
    ]

    top_use_case = by_use_case[0]["use_case"] if by_use_case else "—"

    return {
        "total_calls": total_calls,
        "live_calls": live_calls,
        "estimated_calls": estimated_calls,
        "prompt_tokens": total_prompt,
        "completion_tokens": total_completion,
        "total_tokens": total_tokens,
        "avg_tokens_per_call": avg_tokens,
        "avg_latency_ms": avg_latency,
        "top_use_case": top_use_case,
        "by_use_case": by_use_case,
        "chart_data": chart_data,
        "recent_calls": events[:50],
    }


def clear_llm_usage(
    studio: str | None = None,
    base_dir: Path | None = None,
) -> int:
    """Clear persisted LLM token audit records."""
    studio_f = (studio or "").strip()
    if studio_f and studio_f != "All Studios":
        where: dict[str, Any] = {"$and": [{"module": MODULE_LLM_USAGE}, {"studio": studio_f}]}
    else:
        where = {"module": MODULE_LLM_USAGE}
    return delete_records(COLLECTION_AUDIT_EVENTS, where=where, base_dir=base_dir)
