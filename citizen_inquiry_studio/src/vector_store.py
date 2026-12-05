"""ChromaDB vector persistence for municipal KB, CRM cases, feedback & audit logs via core.vector_db."""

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

COLLECTION_CIVIC_KB = "civic_kb"
COLLECTION_CIVIC_CASES = "civic_cases"
COLLECTION_CIVIC_FEEDBACK = "civic_feedback"

DEPARTMENTS = ("All Departments", "Social Services", "Housing", "Permits", "General Citizen Services")


def save_kb_articles(
    articles: list[dict[str, Any]],
    base_dir: Path | None = None,
    prefer_gemini: bool = False,
) -> int:
    """Index structured/unstructured municipal KB articles into ChromaDB."""
    if not articles:
        return 0
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    ids: list[str] = []
    docs: list[str] = []
    metas: list[dict[str, Any]] = []
    embeds: list[str] = []

    for art in articles:
        kid = str(art.get("kb_id") or f"KB-{uuid.uuid4().hex[:6].upper()}")
        record = {
            **art,
            "kb_id": kid,
            "department": str(art.get("department") or "General"),
            "category": str(art.get("category") or "Policy"),
            "effective_date": str(art.get("effective_date") or now[:10]),
            "sla_hours": int(art.get("sla_hours") or 48),
            "indexed_at_utc": now,
        }
        ids.append(kid)
        docs.append(json.dumps(record, ensure_ascii=False))
        embeds.append(
            f"[{record['department']} | {record['category']}] {record.get('title', '')}\n{record.get('content', '')}"
        )
        metas.append({
            "kb_id": kid,
            "department": record["department"],
            "category": record["category"],
            "title": str(record.get("title", ""))[:240],
            "effective_date": record["effective_date"],
            "sla_hours": record["sla_hours"],
        })

    upsert_records(
        COLLECTION_CIVIC_KB,
        ids=ids,
        documents=docs,
        metadatas=metas,
        texts_to_embed=embeds,
        prefer_gemini=prefer_gemini,
        base_dir=base_dir,
    )
    return len(ids)


def list_kb_articles(
    department: str | None = None,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    where = {"department": department} if (department and department != "All Departments") else None
    res = get_records(COLLECTION_CIVIC_KB, where=where, include=["documents"], base_dir=base_dir)
    items: list[dict[str, Any]] = []
    for raw in res.get("documents") or []:
        if not raw:
            continue
        try:
            items.append(json.loads(raw))
        except Exception:
            continue
    items.sort(key=lambda x: (x.get("department", ""), x.get("kb_id", "")))
    return items


def delete_kb_article(kb_id: str, base_dir: Path | None = None) -> bool:
    if not kb_id:
        return False
    delete_records(COLLECTION_CIVIC_KB, ids=[kb_id], base_dir=base_dir)
    return True


def query_kb_articles(
    query: str,
    department: str | None = None,
    top_k: int = 4,
    min_similarity: float = 0.0,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    if not (query or "").strip():
        return []
    where = {"department": department} if (department and department != "All Departments") else None
    hits = query_semantic(
        COLLECTION_CIVIC_KB,
        query_text=query,
        top_k=top_k,
        where=where,
        prefer_gemini=False,
        base_dir=base_dir,
    )
    parsed_hits: list[dict[str, Any]] = []
    for h in hits:
        sim = float(h.get("similarity", 0.0))
        if sim < min_similarity:
            continue
        try:
            art = json.loads(h.get("text", "{}"))
        except Exception:
            art = {"kb_id": h.get("id", ""), "title": h.get("metadata", {}).get("title", ""), "content": h.get("text", "")}
        parsed_hits.append({
            **art,
            "similarity": sim,
        })
    return parsed_hits


def save_crm_case(case_record: dict[str, Any], base_dir: Path | None = None) -> str:
    """Persist or update a CRM inquiry / escalation case in ChromaDB."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cid = str(case_record.get("case_id") or f"CRM-{datetime.now(timezone.utc).strftime('%m%d')}-{uuid.uuid4().hex[:5].upper()}")
    stored = {
        **case_record,
        "case_id": cid,
        "updated_at_utc": now,
        "created_at_utc": str(case_record.get("created_at_utc") or now),
    }
    upsert_records(
        COLLECTION_CIVIC_CASES,
        ids=[cid],
        documents=[json.dumps(stored, ensure_ascii=False, default=str)],
        metadatas=[{
            "case_id": cid,
            "department": str(stored.get("department", "General")),
            "status": str(stored.get("status", "AI Resolved")),
            "priority": str(stored.get("priority", "Normal")),
            "channel": str(stored.get("channel", "Web Portal")),
            "escalated": bool(stored.get("escalated", False)),
        }],
        texts_to_embed=[f"{stored.get('department', '')}: {stored.get('redacted_inquiry', '')} {stored.get('agent_handoff_brief', '')}"],
        base_dir=base_dir,
    )
    return cid


def list_crm_cases(
    department: str | None = None,
    status: str | None = None,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    res = get_records(COLLECTION_CIVIC_CASES, include=["documents"], base_dir=base_dir)
    cases: list[dict[str, Any]] = []
    for raw in res.get("documents") or []:
        if not raw:
            continue
        try:
            item = json.loads(raw)
        except Exception:
            continue
        if department and department != "All Departments" and item.get("department") != department:
            continue
        if status and status != "All" and item.get("status") != status:
            continue
        cases.append(item)
    cases.sort(key=lambda c: c.get("updated_at_utc", ""), reverse=True)
    return cases


def update_crm_case_status(
    case_id: str,
    new_status: str,
    agent_note: str = "",
    base_dir: Path | None = None,
) -> bool:
    res = get_records(COLLECTION_CIVIC_CASES, ids=[case_id], include=["documents"], base_dir=base_dir)
    docs = res.get("documents") or []
    if not docs:
        return False
    record = json.loads(docs[0])
    record["status"] = new_status
    if agent_note.strip():
        record["agent_resolution_note"] = agent_note.strip()
    save_crm_case(record, base_dir=base_dir)
    return True


def record_citizen_feedback(
    target_id: str,
    rating: int,
    department: str = "General",
    comment: str = "",
    channel: str = "Web Portal",
    base_dir: Path | None = None,
) -> str:
    fid = f"civic-fb-{uuid.uuid4().hex[:10]}"
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = {
        "feedback_id": fid,
        "target_id": target_id,
        "rating": int(rating),
        "department": department,
        "comment": (comment or "").strip(),
        "channel": channel,
        "timestamp_utc": now,
    }
    upsert_records(
        COLLECTION_CIVIC_FEEDBACK,
        ids=[fid],
        documents=[json.dumps(payload, ensure_ascii=False)],
        metadatas=[{
            "target_id": str(target_id),
            "rating": int(rating),
            "department": str(department),
            "channel": str(channel),
        }],
        texts_to_embed=[f"{department} {channel} rating={rating} {comment}"],
        base_dir=base_dir,
    )
    return fid


def list_citizen_feedback(base_dir: Path | None = None) -> list[dict[str, Any]]:
    res = get_records(COLLECTION_CIVIC_FEEDBACK, include=["documents"], base_dir=base_dir)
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


def log_civic_event(
    action: str,
    actor: str,
    subject_id: str,
    details: dict[str, Any] | None = None,
    base_dir: Path | None = None,
) -> None:
    log_path = (base_dir / "citizen_inquiry_studio.jsonl") if base_dir is not None else None
    AuditLogger(module="citizen_inquiry_studio", log_path=log_path).record(
        action=action,
        actor_role=actor,
        target=subject_id,
        details=details or {},
    )


def list_civic_audit_events(base_dir: Path | None = None) -> list[dict[str, Any]]:
    return read_audit_events(module="citizen_inquiry_studio", log_dir=base_dir)


def get_civic_db_stats(base_dir: Path | None = None) -> dict[str, int]:
    return {
        "kb_articles": collection_count(COLLECTION_CIVIC_KB, base_dir=base_dir),
        "crm_cases": collection_count(COLLECTION_CIVIC_CASES, base_dir=base_dir),
        "feedback": collection_count(COLLECTION_CIVIC_FEEDBACK, base_dir=base_dir),
    }


__all__ = [
    "COLLECTION_CIVIC_CASES",
    "COLLECTION_CIVIC_FEEDBACK",
    "COLLECTION_CIVIC_KB",
    "DEPARTMENTS",
    "delete_kb_article",
    "get_civic_db_stats",
    "list_citizen_feedback",
    "list_civic_audit_events",
    "list_crm_cases",
    "list_kb_articles",
    "log_civic_event",
    "query_kb_articles",
    "record_citizen_feedback",
    "release_chroma_client",
    "save_crm_case",
    "save_kb_articles",
    "update_crm_case_status",
]
