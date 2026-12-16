"""Legacy Doc Studio adapter over the shared core.vector_db ChromaDB component."""

import json
from pathlib import Path
import sys
from typing import Any

_APP_ROOT = Path(__file__).resolve().parents[1]
_PARENT_ROOT = _APP_ROOT.parents[1]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.vector_db import (
    COLLECTION_LEGACY_CODE_CHUNKS as CHUNKS_COLLECTION,
    COLLECTION_LEGACY_FEEDBACK as FEEDBACK_COLLECTION,
    COLLECTION_LEGACY_WORKSPACES as WORKSPACES_COLLECTION,
    collection_count,
    delete_records,
    embed_texts,
    get_chroma_client,
    get_chroma_dir,
    local_hash_embedding,
    query_semantic,
    release_chroma_client,
    upsert_records,
)


def _chunk_source_file(
    pf: dict[str, Any],
    doc_info: dict[str, Any],
    chunk_lines: int = 80,
    overlap_lines: int = 15,
) -> list[dict[str, Any]]:
    """Split a parsed source file into a module summary chunk plus overlapping code line chunks."""
    path = pf["path"]
    lang = pf.get("language", "Other")
    symbols = ", ".join((pf.get("symbols") or [])[:20])
    tables = ", ".join((pf.get("tables") or [])[:15])
    calls = ", ".join((pf.get("calls") or [])[:15])

    doc_text = (
        f"File: {path} ({lang}, {pf.get('loc', 0)} lines)\n"
        f"Summary: {doc_info.get('summary', '')}\n"
        f"Symbols: {symbols}\n"
        f"Tables: {tables}\n"
        f"Calls: {calls}\n"
        f"Risks: {'; '.join(doc_info.get('risks', []))}\n"
        f"Modernization: {doc_info.get('modernization_hint', '')}"
    )
    chunks: list[dict[str, Any]] = [
        {
            "chunk_type": "module_doc",
            "chunk_index": 0,
            "start_line": 1,
            "end_line": max(1, int(pf.get("loc", 1))),
            "text": doc_text,
            "path": path,
            "name": pf.get("name", Path(path).name),
            "language": lang,
            "loc": int(pf.get("loc", 0)),
            "symbols": symbols[:500],
            "tables": tables[:500],
        }
    ]

    lines = (pf.get("redacted_text") or "").splitlines()
    if lines:
        step = max(1, chunk_lines - overlap_lines)
        c_idx = 1
        for start in range(0, len(lines), step):
            end = min(len(lines), start + chunk_lines)
            snippet = "\n".join(lines[start:end])
            if snippet.strip():
                chunks.append({
                    "chunk_type": "code",
                    "chunk_index": c_idx,
                    "start_line": start + 1,
                    "end_line": end,
                    "text": f"// {path} lines {start + 1}-{end} ({lang})\n{snippet}",
                    "path": path,
                    "name": pf.get("name", Path(path).name),
                    "language": lang,
                    "loc": int(pf.get("loc", 0)),
                    "symbols": symbols[:500],
                    "tables": tables[:500],
                })
                c_idx += 1
            if end >= len(lines):
                break

    return chunks


def index_workspace_in_chroma(
    bundle: dict[str, Any],
    base_dir: Path | None = None,
    prefer_gemini_embeddings: bool = True,
) -> int:
    """Persist workspace document and all semantic code/doc chunks via core.vector_db."""
    ws_id = str(bundle["workspace_id"])
    module_docs = bundle.get("module_docs", {})
    all_chunks: list[dict[str, Any]] = []
    for pf in bundle.get("files", []):
        all_chunks.extend(_chunk_source_file(pf, module_docs.get(pf["path"], {})))

    delete_records(CHUNKS_COLLECTION, where={"workspace_id": ws_id}, base_dir=base_dir)

    embed_backend = "local-hash-384"
    if all_chunks:
        chunk_texts = [c["text"] for c in all_chunks]
        vectors, embed_backend = embed_texts(chunk_texts, prefer_gemini=prefer_gemini_embeddings)
        ids = [f"{ws_id}::{c['path']}::{c['chunk_type']}::{c['chunk_index']}" for c in all_chunks]
        metas = [
            {
                "workspace_id": ws_id,
                "path": c["path"],
                "name": c["name"],
                "language": c["language"],
                "loc": int(c["loc"]),
                "chunk_type": c["chunk_type"],
                "chunk_index": int(c["chunk_index"]),
                "start_line": int(c["start_line"]),
                "end_line": int(c["end_line"]),
                "symbols": c["symbols"],
                "tables": c["tables"],
            }
            for c in all_chunks
        ]
        upsert_records(
            CHUNKS_COLLECTION,
            ids=ids,
            documents=chunk_texts,
            metadatas=metas,
            embeddings=vectors,
            base_dir=base_dir,
        )

    metrics = dict(bundle.get("metrics") or {})
    metrics["vectordb_chunks"] = len(all_chunks)
    metrics["embedding_backend"] = embed_backend
    stored_bundle = {**bundle, "metrics": metrics, "embedding_backend": embed_backend}

    upsert_records(
        WORKSPACES_COLLECTION,
        ids=[ws_id],
        documents=[json.dumps(stored_bundle, ensure_ascii=False, default=str)],
        texts_to_embed=[f"{bundle.get('repo_name', ws_id)}\n{bundle.get('overview_markdown', '')[:2500]}"],
        metadatas=[{
            "workspace_id": ws_id,
            "repo_name": str(bundle.get("repo_name", ws_id)),
            "source_type": str(bundle.get("source_type", "")),
            "source_ref": str(bundle.get("source_ref", "")),
            "saved_at_utc": str(bundle.get("saved_at_utc", "")),
            "ai_mode": str(bundle.get("ai_mode", "")),
            "embedding_backend": embed_backend,
            "total_files": int(metrics.get("total_files", 0)),
            "total_loc": int(metrics.get("total_loc", 0)),
            "chunk_count": len(all_chunks),
        }],
        prefer_gemini=prefer_gemini_embeddings and embed_backend.startswith("gemini:"),
        base_dir=base_dir,
    )
    return len(all_chunks)


def query_chunks_semantic(
    workspace_id: str,
    query: str,
    top_k: int = 12,
    language_filter: str = "All",
    chunk_type: str | None = None,
    prefer_gemini_embeddings: bool = True,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    if not (query or "").strip() or not workspace_id:
        return []
    conditions: list[dict[str, Any]] = [{"workspace_id": workspace_id}]
    if language_filter and language_filter != "All":
        conditions.append({"language": language_filter})
    if chunk_type:
        conditions.append({"chunk_type": chunk_type})
    where_clause: dict[str, Any] = conditions[0] if len(conditions) == 1 else {"$and": conditions}
    return query_semantic(
        CHUNKS_COLLECTION,
        query_text=query,
        top_k=top_k,
        where=where_clause,
        prefer_gemini=prefer_gemini_embeddings,
        base_dir=base_dir,
    )


def get_vectordb_stats(base_dir: Path | None = None) -> dict[str, Any]:
    return {
        "backend": "ChromaDB (Core Component)",
        "db_path": str(get_chroma_dir(base_dir)),
        "workspace_count": collection_count(WORKSPACES_COLLECTION, base_dir=base_dir),
        "chunk_count": collection_count(CHUNKS_COLLECTION, base_dir=base_dir),
        "feedback_count": collection_count(FEEDBACK_COLLECTION, base_dir=base_dir),
    }


__all__ = [
    "CHUNKS_COLLECTION",
    "FEEDBACK_COLLECTION",
    "WORKSPACES_COLLECTION",
    "embed_texts",
    "get_chroma_client",
    "get_chroma_dir",
    "get_vectordb_stats",
    "index_workspace_in_chroma",
    "local_hash_embedding",
    "query_chunks_semantic",
    "release_chroma_client",
]
