"""ChromaDB vector persistence & cross-KB semantic retrieval via core.vector_db."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any
import uuid

_PARENT_ROOT = Path(__file__).resolve().parents[2]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.audit import AuditLogger
from core.vector_db import (
    COLLECTION_RAG_CHUNKS,
    collection_count,
    delete_records,
    embed_texts,
    get_records,
    query_semantic,
    release_chroma_client,
    upsert_records,
)

COLLECTION_PAPERS = "lifesci_papers"
COLLECTION_SECTIONS = "lifesci_sections"
COLLECTION_FEEDBACK = "lifesci_feedback"


def save_paper_collection(
    papers: list[dict[str, Any]],
    collection_label: str = "Pharma R&D Literature",
    base_dir: Path | None = None,
    prefer_gemini: bool = False,
) -> dict[str, Any]:
    """Index papers and their segmented sections into shared ChromaDB."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    saved_ids: list[str] = []

    paper_ids: list[str] = []
    paper_docs: list[str] = []
    paper_metas: list[dict[str, Any]] = []
    paper_embed_texts: list[str] = []

    sec_ids: list[str] = []
    sec_docs: list[str] = []
    sec_metas: list[dict[str, Any]] = []

    for paper in papers:
        pid = str(paper["paper_id"])
        saved_ids.append(pid)
        enriched = {
            **paper,
            "collection_label": collection_label,
            "indexed_at_utc": now,
        }
        exp = paper.get("experimental") or {}
        paper_ids.append(pid)
        paper_docs.append(json.dumps(enriched, ensure_ascii=False, default=str))
        paper_embed_texts.append(
            f"{paper.get('title', '')}\n"
            f"Keywords: {', '.join(paper.get('keywords') or [])}\n"
            f"Targets: {', '.join(exp.get('targets_biomarkers') or [])}\n"
            f"Compounds: {', '.join(exp.get('compounds') or [])}\n"
            f"Findings: {exp.get('evidence_quote', '')}"
        )
        paper_metas.append({
            "paper_id": pid,
            "title": str(paper.get("title", ""))[:300],
            "source_type": str(paper.get("source_type", "")),
            "study_type": str(exp.get("study_type", "Scientific Article")),
            "publication_date": str(paper.get("publication_date", "")),
            "license_tier": str(paper.get("license_tier", "")),
            "collection_label": collection_label,
            "indexed_at_utc": now,
        })

        delete_records(COLLECTION_SECTIONS, where={"paper_id": pid}, base_dir=base_dir)
        for s_idx, (sec_name, sec_body) in enumerate((paper.get("sections") or {}).items()):
            sec_id = f"{pid}::sec::{s_idx}"
            sec_ids.append(sec_id)
            sec_docs.append(f"[{paper.get('title', '')} | {sec_name}]\n{sec_body}")
            sec_metas.append({
                "paper_id": pid,
                "title": str(paper.get("title", ""))[:250],
                "section": sec_name,
                "source_type": str(paper.get("source_type", "")),
                "study_type": str(exp.get("study_type", "")),
                "license_tier": str(paper.get("license_tier", "")),
            })

    if paper_ids:
        upsert_records(
            COLLECTION_PAPERS,
            ids=paper_ids,
            documents=paper_docs,
            metadatas=paper_metas,
            texts_to_embed=paper_embed_texts,
            prefer_gemini=prefer_gemini,
            base_dir=base_dir,
        )
    if sec_ids:
        upsert_records(
            COLLECTION_SECTIONS,
            ids=sec_ids,
            documents=sec_docs,
            metadatas=sec_metas,
            prefer_gemini=prefer_gemini,
            base_dir=base_dir,
        )

    return {
        "papers_saved": len(saved_ids),
        "sections_indexed": len(sec_ids),
        "paper_ids": saved_ids,
    }


def list_papers(
    source_filter: str | None = None,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    where = {"source_type": source_filter} if (source_filter and source_filter != "All") else None
    res = get_records(COLLECTION_PAPERS, where=where, include=["documents"], base_dir=base_dir)
    papers: list[dict[str, Any]] = []
    for doc_txt in res.get("documents") or []:
        if not doc_txt:
            continue
        try:
            papers.append(json.loads(doc_txt))
        except Exception:
            continue
    papers.sort(key=lambda p: (p.get("indexed_at_utc", ""), p.get("publication_date", "")), reverse=True)
    return papers


def delete_paper(paper_id: str, base_dir: Path | None = None) -> bool:
    if not paper_id:
        return False
    delete_records(COLLECTION_PAPERS, ids=[paper_id], base_dir=base_dir)
    delete_records(COLLECTION_SECTIONS, where={"paper_id": paper_id}, base_dir=base_dir)
    return True


def query_literature_and_internal_kb(
    query: str,
    top_k: int = 6,
    source_filter: str = "All",
    include_internal_rag: bool = True,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Unified semantic search across extracted research paper sections and internal R&D ChromaDB KB."""
    if not (query or "").strip():
        return []

    where = {"source_type": source_filter} if (source_filter and source_filter != "All") else None
    lit_hits = query_semantic(
        COLLECTION_SECTIONS,
        query_text=query,
        top_k=top_k,
        where=where,
        prefer_gemini=False,
        base_dir=base_dir,
    )
    combined: list[dict[str, Any]] = []
    for h in lit_hits:
        meta = h.get("metadata") or {}
        combined.append({
            "origin": "Scientific Literature",
            "paper_id": meta.get("paper_id", ""),
            "title": meta.get("title", ""),
            "section": meta.get("section", "Body"),
            "source_type": meta.get("source_type", ""),
            "license_tier": meta.get("license_tier", ""),
            "text": h.get("text", ""),
            "similarity": h.get("similarity", 0.0),
        })

    if include_internal_rag and source_filter == "All":
        rag_hits = query_semantic(
            COLLECTION_RAG_CHUNKS,
            query_text=query,
            top_k=3,
            prefer_gemini=False,
            base_dir=base_dir,
        )
        for rh in rag_hits:
            meta = rh.get("metadata") or {}
            combined.append({
                "origin": "Internal Knowledge Base",
                "paper_id": f"KB:{meta.get('source', 'Internal')}",
                "title": meta.get("source", "Internal KB Document"),
                "section": f"Chunk {meta.get('chunk_index', 0)}",
                "source_type": "Internal ChromaDB KB",
                "license_tier": "Internal Repository",
                "text": rh.get("text", ""),
                "similarity": rh.get("similarity", 0.0),
            })

    combined.sort(key=lambda item: item["similarity"], reverse=True)
    return combined[:top_k]


def record_research_feedback(
    target_id: str,
    rating: int,
    comment: str = "",
    stakeholder_role: str = "Principal Investigator",
    base_dir: Path | None = None,
) -> dict[str, Any]:
    fb_id = f"lsfb-{uuid.uuid4().hex[:12]}"
    entry = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "target_id": target_id,
        "rating": int(rating),
        "comment": comment.strip(),
        "stakeholder_role": stakeholder_role,
    }
    vecs, _ = embed_texts([f"{target_id} {comment.strip()}"], prefer_gemini=False)
    upsert_records(
        COLLECTION_FEEDBACK,
        ids=[fb_id],
        documents=[json.dumps(entry, ensure_ascii=False)],
        embeddings=vecs,
        metadatas=[{
            "target_id": str(target_id),
            "rating": int(rating),
            "stakeholder_role": str(stakeholder_role),
            "timestamp_utc": entry["timestamp_utc"],
        }],
        base_dir=base_dir,
    )
    return entry


def list_research_feedback(base_dir: Path | None = None) -> list[dict[str, Any]]:
    res = get_records(COLLECTION_FEEDBACK, include=["documents"], base_dir=base_dir)
    out = []
    for doc_txt in res.get("documents") or []:
        if not doc_txt:
            continue
        try:
            out.append(json.loads(doc_txt))
        except Exception:
            continue
    out.sort(key=lambda e: e.get("timestamp_utc", ""), reverse=True)
    return out


def get_research_db_stats(base_dir: Path | None = None) -> dict[str, int]:
    return {
        "papers": collection_count(COLLECTION_PAPERS, base_dir=base_dir),
        "sections": collection_count(COLLECTION_SECTIONS, base_dir=base_dir),
        "internal_kb_chunks": collection_count(COLLECTION_RAG_CHUNKS, base_dir=base_dir),
        "feedback": collection_count(COLLECTION_FEEDBACK, base_dir=base_dir),
    }


def log_research_event(
    action: str,
    actor_role: str,
    target: str,
    status: str = "SUCCESS",
    details: dict[str, Any] | None = None,
) -> None:
    AuditLogger(module="research_insight_studio").record(
        action=action,
        actor_role=actor_role,
        target=target,
        status=status,
        details=details or {},
    )


__all__ = [
    "delete_paper",
    "get_research_db_stats",
    "list_papers",
    "list_research_feedback",
    "log_research_event",
    "query_literature_and_internal_kb",
    "record_research_feedback",
    "release_chroma_client",
    "save_paper_collection",
]
