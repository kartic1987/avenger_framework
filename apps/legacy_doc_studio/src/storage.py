"""ChromaDB-backed workspace persistence, stakeholder feedback store, and audit logging."""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from typing import Any
import uuid

_APP_ROOT = Path(__file__).resolve().parents[1]
_PARENT_ROOT = _APP_ROOT.parents[1]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.audit import AuditLogger
from .vector_store import (
    CHUNKS_COLLECTION,
    FEEDBACK_COLLECTION,
    WORKSPACES_COLLECTION,
    embed_texts,
    get_chroma_client,
    index_workspace_in_chroma,
    release_chroma_client,
)


def _slugify(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", name.strip().lower()).strip("-")
    return cleaned or "workspace"


def _migrate_legacy_json_workspaces_once(base_dir: Path | None = None) -> None:
    """One-time migration from legacy data/workspaces or studio-local chroma_db into shared core ChromaDB."""
    if base_dir is not None:
        return

    # 1. Migrate from legacy_doc_studio/chroma_db into unified avenger_framework/chroma_db
    old_studio_chroma = _APP_ROOT / "chroma_db"
    if old_studio_chroma.is_dir() and (old_studio_chroma / "chroma.sqlite3").is_file():
        try:
            old_client = get_chroma_client(old_studio_chroma)
            old_ws_col = old_client.get_or_create_collection(name=WORKSPACES_COLLECTION, metadata={"hnsw:space": "cosine"})
            old_docs = (old_ws_col.get(include=["documents"]).get("documents") or [])

            core_client = get_chroma_client(None)
            core_ws_col = core_client.get_or_create_collection(name=WORKSPACES_COLLECTION, metadata={"hnsw:space": "cosine"})
            core_ids = set((core_ws_col.get(include=[]).get("ids") or []))

            for doc_txt in old_docs:
                if not doc_txt:
                    continue
                bundle = json.loads(doc_txt)
                ws_id = bundle.get("workspace_id")
                if ws_id and ws_id not in core_ids:
                    index_workspace_in_chroma(bundle, base_dir=None, prefer_gemini_embeddings=False)

            old_fb_col = old_client.get_or_create_collection(name=FEEDBACK_COLLECTION, metadata={"hnsw:space": "cosine"})
            for doc_txt in (old_fb_col.get(include=["documents"]).get("documents") or []):
                if not doc_txt:
                    continue
                item = json.loads(doc_txt)
                record_feedback(
                    workspace_id=item.get("workspace_id", ""),
                    target_id=item.get("target_id", ""),
                    rating=int(item.get("rating", 1)),
                    comment=item.get("comment", ""),
                    stakeholder_role=item.get("stakeholder_role", "Developer"),
                    base_dir=None,
                )
            release_chroma_client(old_studio_chroma)
            import shutil
            shutil.rmtree(old_studio_chroma, ignore_errors=True)
        except Exception:
            pass

    # 2. Migrate any leftover legacy JSON snapshots
    legacy_dir = _APP_ROOT / "data" / "workspaces"
    if not legacy_dir.is_dir():
        return

    json_files = [p for p in legacy_dir.glob("*.json") if p.is_file()]
    fb_file = legacy_dir / "feedback.jsonl"
    if not json_files and not fb_file.is_file():
        return

    client = get_chroma_client(None)
    ws_col = client.get_or_create_collection(name=WORKSPACES_COLLECTION, metadata={"hnsw:space": "cosine"})
    existing_ids = set((ws_col.get(include=[]).get("ids") or []))

    for jf in json_files:
        try:
            bundle = json.loads(jf.read_text(encoding="utf-8"))
            ws_id = bundle.get("workspace_id") or jf.stem
            if ws_id not in existing_ids:
                bundle["workspace_id"] = ws_id
                index_workspace_in_chroma(bundle, base_dir=None, prefer_gemini_embeddings=False)
            jf.unlink()
        except Exception:
            continue

    if fb_file.is_file():
        try:
            for line in fb_file.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                item = json.loads(line)
                record_feedback(
                    workspace_id=item.get("workspace_id", ""),
                    target_id=item.get("target_id", ""),
                    rating=int(item.get("rating", 1)),
                    comment=item.get("comment", ""),
                    stakeholder_role=item.get("stakeholder_role", "Developer"),
                    base_dir=None,
                )
            fb_file.unlink()
        except Exception:
            pass


def save_workspace(
    bundle: dict[str, Any],
    base_dir: Path | None = None,
    prefer_gemini_embeddings: bool | None = None,
) -> dict[str, Any]:
    """Persist an analyzed repository bundle and all semantic chunks into local ChromaDB."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    ws_id = bundle.get("workspace_id") or f"{_slugify(bundle.get('repo_name', 'repo'))}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    saved = {
        **bundle,
        "workspace_id": ws_id,
        "saved_at_utc": now,
    }
    if prefer_gemini_embeddings is None:
        prefer_gemini_embeddings = str(bundle.get("ai_mode", "")).startswith("Gemini")

    index_workspace_in_chroma(
        saved,
        base_dir=base_dir,
        prefer_gemini_embeddings=bool(prefer_gemini_embeddings),
    )
    loaded = load_workspace(ws_id, base_dir=base_dir)
    return loaded or saved


def list_workspaces(base_dir: Path | None = None) -> list[dict[str, Any]]:
    """Return saved workspace bundles from ChromaDB ordered newest first."""
    _migrate_legacy_json_workspaces_once(base_dir)
    client = get_chroma_client(base_dir)
    ws_col = client.get_or_create_collection(name=WORKSPACES_COLLECTION, metadata={"hnsw:space": "cosine"})
    res = ws_col.get(include=["documents"])
    docs = res.get("documents") or []
    records: list[dict[str, Any]] = []
    for doc_txt in docs:
        if not doc_txt:
            continue
        try:
            records.append(json.loads(doc_txt))
        except Exception:
            continue
    records.sort(key=lambda r: r.get("saved_at_utc", ""), reverse=True)
    return records


def load_workspace(workspace_id: str, base_dir: Path | None = None) -> dict[str, Any] | None:
    if not workspace_id:
        return None
    client = get_chroma_client(base_dir)
    ws_col = client.get_or_create_collection(name=WORKSPACES_COLLECTION, metadata={"hnsw:space": "cosine"})
    res = ws_col.get(ids=[workspace_id], include=["documents"])
    docs = res.get("documents") or []
    if not docs or not docs[0]:
        return None
    return json.loads(docs[0])


def delete_workspace(workspace_id: str, base_dir: Path | None = None) -> bool:
    """Delete a workspace and its indexed semantic chunks from ChromaDB."""
    if not workspace_id:
        return False
    client = get_chroma_client(base_dir)
    ws_col = client.get_or_create_collection(name=WORKSPACES_COLLECTION, metadata={"hnsw:space": "cosine"})
    chunks_col = client.get_or_create_collection(name=CHUNKS_COLLECTION, metadata={"hnsw:space": "cosine"})
    try:
        ws_col.delete(ids=[workspace_id])
        existing_chunks = chunks_col.get(where={"workspace_id": workspace_id}, include=[]).get("ids") or []
        if existing_chunks:
            for i in range(0, len(existing_chunks), 200):
                chunks_col.delete(ids=existing_chunks[i:i + 200])
        return True
    except Exception:
        return False


def record_feedback(
    workspace_id: str,
    target_id: str,
    rating: int,
    comment: str = "",
    stakeholder_role: str = "Developer",
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Store stakeholder usefulness feedback in the ChromaDB feedback collection."""
    client = get_chroma_client(base_dir)
    fb_col = client.get_or_create_collection(name=FEEDBACK_COLLECTION, metadata={"hnsw:space": "cosine"})
    fb_id = f"fb-{uuid.uuid4().hex[:12]}"
    entry = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "workspace_id": workspace_id,
        "target_id": target_id,
        "rating": int(rating),
        "comment": comment.strip(),
        "stakeholder_role": stakeholder_role,
    }
    vecs, _ = embed_texts([f"{target_id} {comment.strip()}"], prefer_gemini=False)
    fb_col.upsert(
        ids=[fb_id],
        documents=[json.dumps(entry, ensure_ascii=False)],
        embeddings=vecs,
        metadatas=[{
            "workspace_id": str(workspace_id),
            "target_id": str(target_id),
            "rating": int(rating),
            "stakeholder_role": str(stakeholder_role),
            "timestamp_utc": entry["timestamp_utc"],
        }],
    )
    return entry


def list_feedback(workspace_id: str | None = None, base_dir: Path | None = None) -> list[dict[str, Any]]:
    client = get_chroma_client(base_dir)
    fb_col = client.get_or_create_collection(name=FEEDBACK_COLLECTION, metadata={"hnsw:space": "cosine"})
    if fb_col.count() == 0:
        return []
    kwargs: dict[str, Any] = {"include": ["documents"]}
    if workspace_id is not None:
        kwargs["where"] = {"workspace_id": workspace_id}
    res = fb_col.get(**kwargs)
    entries: list[dict[str, Any]] = []
    for doc_txt in res.get("documents") or []:
        if not doc_txt:
            continue
        try:
            entries.append(json.loads(doc_txt))
        except Exception:
            continue
    entries.sort(key=lambda e: e.get("timestamp_utc", ""), reverse=True)
    return entries


def log_studio_event(
    action: str,
    actor_role: str,
    target: str,
    status: str = "SUCCESS",
    details: dict[str, Any] | None = None,
) -> None:
    AuditLogger(module="legacy_doc_studio").record(
        action=action,
        actor_role=actor_role,
        target=target,
        status=status,
        details=details or {},
    )


__all__ = [
    "delete_workspace",
    "list_feedback",
    "list_workspaces",
    "load_workspace",
    "log_studio_event",
    "record_feedback",
    "release_chroma_client",
    "save_workspace",
]
