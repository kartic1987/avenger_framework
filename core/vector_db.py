"""Core persistent ChromaDB vector database shared across all avenger_framework modules."""

import gc
import hashlib
import math
from pathlib import Path
import re
from typing import Any

import chromadb

from core.config import GEMINI_API_KEY, PROJECT_ROOT

DEFAULT_CHROMA_DIR = PROJECT_ROOT / "chroma_db"
EMBEDDING_DIM = 384
_EMBED_CANDIDATE_MODELS = ("gemini-embedding-001", "text-embedding-004")

COLLECTION_RAG_CHUNKS = "rag_knowledge_chunks"
COLLECTION_LOAN_POLICIES = "loan_policies"
COLLECTION_LOAN_APPLICATIONS = "loan_applications"
COLLECTION_AUDIT_EVENTS = "audit_events"
COLLECTION_LEGACY_WORKSPACES = "legacy_workspaces"
COLLECTION_LEGACY_CODE_CHUNKS = "legacy_code_chunks"
COLLECTION_LEGACY_FEEDBACK = "legacy_feedback"

CORE_COLLECTIONS = (
    COLLECTION_RAG_CHUNKS,
    COLLECTION_LOAN_POLICIES,
    COLLECTION_LOAN_APPLICATIONS,
    COLLECTION_AUDIT_EVENTS,
    COLLECTION_LEGACY_WORKSPACES,
    COLLECTION_LEGACY_CODE_CHUNKS,
    COLLECTION_LEGACY_FEEDBACK,
)

_CLIENTS: dict[str, Any] = {}


def get_chroma_dir(base_dir: Path | None = None) -> Path:
    d = Path(base_dir) if base_dir is not None else DEFAULT_CHROMA_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_chroma_client(base_dir: Path | None = None):
    """Return a cached ChromaDB PersistentClient for the target directory."""
    resolved = str(get_chroma_dir(base_dir).resolve())
    client = _CLIENTS.get(resolved)
    if client is None:
        client = chromadb.PersistentClient(path=resolved)
        _CLIENTS[resolved] = client
    return client


def release_chroma_client(base_dir: Path | None = None) -> None:
    """Release cached ChromaDB client handles cleanly (especially for test cleanup on Windows)."""
    if base_dir is None:
        clients = list(_CLIENTS.values())
        _CLIENTS.clear()
        for client in clients:
            if hasattr(client, "_system"):
                try:
                    client._system.stop()
                except Exception:
                    pass
        gc.collect()
        return

    resolved = str(Path(base_dir).resolve())
    client = _CLIENTS.pop(resolved, None)
    if client is not None and hasattr(client, "_system"):
        try:
            client._system.stop()
        except Exception:
            pass
    gc.collect()


def _normalize_vector(vec: list[float], target_dim: int = EMBEDDING_DIM) -> list[float]:
    if len(vec) < target_dim:
        vec = list(vec) + [0.0] * (target_dim - len(vec))
    elif len(vec) > target_dim:
        vec = list(vec[:target_dim])
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        out = [0.0] * target_dim
        out[0] = 1.0
        return out
    return [float(v / norm) for v in vec]


def local_hash_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Deterministic L2-normalized semantic/lexical hashing embedding (offline, zero downloads)."""
    vec = [0.0] * dim
    expanded = re.sub(r"([a-z])([A-Z])", r"\1 \2", text or "").lower()
    tokens = re.findall(r"[a-z0-9_]{2,}", expanded)
    if not tokens:
        tokens = [(text or "").lower()[:32] or "empty"]

    for tok in tokens:
        h = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest(), "little")
        idx = h % dim
        sign = 1.0 if ((h >> 8) & 1) == 0 else -1.0
        weight = 1.0 + min(len(tok), 12) * 0.08
        vec[idx] += sign * weight

        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                gram = tok[i:i + 3]
                gh = int.from_bytes(hashlib.blake2b(gram.encode("utf-8"), digest_size=8).digest(), "little")
                vec[gh % dim] += (1.0 if ((gh >> 8) & 1) == 0 else -1.0) * 0.35

    return _normalize_vector(vec, dim)


def embed_texts(texts: list[str], prefer_gemini: bool = True) -> tuple[list[list[float]], str]:
    """Embed texts via Gemini embeddings when live; fall back to local 384-d hash embeddings."""
    if not texts:
        return [], "local-hash-384"

    if prefer_gemini and GEMINI_API_KEY:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(
                api_key=GEMINI_API_KEY,
                http_options=types.HttpOptions(timeout=20000),
            )
            cfg = types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIM)
            for model_name in _EMBED_CANDIDATE_MODELS:
                try:
                    vectors: list[list[float]] = []
                    for i in range(0, len(texts), 32):
                        batch = [t[:6000] if t.strip() else "empty" for t in texts[i:i + 32]]
                        resp = client.models.embed_content(
                            model=model_name,
                            contents=batch,
                            config=cfg,
                        )
                        for emb in resp.embeddings:
                            vectors.append(_normalize_vector(list(emb.values), EMBEDDING_DIM))
                    if len(vectors) == len(texts):
                        return vectors, f"gemini:{model_name}"
                except Exception:
                    continue
        except Exception:
            pass

    return [local_hash_embedding(t, EMBEDDING_DIM) for t in texts], "local-hash-384"


def _get_collection(collection_name: str, base_dir: Path | None = None):
    client = get_chroma_client(base_dir)
    return client.get_or_create_collection(name=collection_name, metadata={"hnsw:space": "cosine"})


def upsert_records(
    collection_name: str,
    ids: list[str],
    documents: list[str],
    metadatas: list[dict[str, Any]],
    texts_to_embed: list[str] | None = None,
    embeddings: list[list[float]] | None = None,
    prefer_gemini: bool = False,
    base_dir: Path | None = None,
) -> str:
    """Upsert records into a ChromaDB collection in safe batches."""
    if not ids:
        return "local-hash-384"
    col = _get_collection(collection_name, base_dir=base_dir)
    backend = "precomputed"
    if embeddings is None:
        source_texts = texts_to_embed if texts_to_embed is not None else documents
        embeddings, backend = embed_texts(source_texts, prefer_gemini=prefer_gemini)

    for start in range(0, len(ids), 100):
        col.upsert(
            ids=ids[start:start + 100],
            documents=documents[start:start + 100],
            embeddings=embeddings[start:start + 100],
            metadatas=metadatas[start:start + 100],
        )
    return backend


def get_records(
    collection_name: str,
    ids: list[str] | None = None,
    where: dict[str, Any] | None = None,
    include: list[str] | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    col = _get_collection(collection_name, base_dir=base_dir)
    if col.count() == 0:
        return {"ids": [], "documents": [], "metadatas": []}
    kwargs: dict[str, Any] = {"include": include or ["documents", "metadatas"]}
    if ids is not None:
        kwargs["ids"] = ids
    if where is not None:
        kwargs["where"] = where
    try:
        return col.get(**kwargs)
    except Exception:
        return {"ids": [], "documents": [], "metadatas": []}


def delete_records(
    collection_name: str,
    ids: list[str] | None = None,
    where: dict[str, Any] | None = None,
    base_dir: Path | None = None,
) -> int:
    col = _get_collection(collection_name, base_dir=base_dir)
    if col.count() == 0:
        return 0
    if ids is not None:
        if not ids:
            return 0
        for start in range(0, len(ids), 200):
            col.delete(ids=ids[start:start + 200])
        return len(ids)
    kwargs: dict[str, Any] = {"include": []}
    if where is not None:
        kwargs["where"] = where
    existing_ids = (col.get(**kwargs).get("ids") or [])
    if existing_ids:
        for start in range(0, len(existing_ids), 200):
            col.delete(ids=existing_ids[start:start + 200])
    return len(existing_ids)


def query_semantic(
    collection_name: str,
    query_text: str,
    top_k: int = 8,
    where: dict[str, Any] | None = None,
    prefer_gemini: bool = False,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Run cosine similarity search against a ChromaDB collection."""
    if not (query_text or "").strip():
        return []
    col = _get_collection(collection_name, base_dir=base_dir)
    total = col.count()
    if total == 0:
        return []

    q_vecs, _ = embed_texts([query_text], prefer_gemini=prefer_gemini)
    kwargs: dict[str, Any] = {
        "query_embeddings": q_vecs,
        "n_results": min(max(1, top_k), total),
        "include": ["documents", "metadatas", "distances"],
    }
    if where is not None:
        kwargs["where"] = where
    try:
        res = col.query(**kwargs)
    except Exception:
        return []

    ids_list = (res.get("ids") or [[]])[0]
    docs_list = (res.get("documents") or [[]])[0]
    metas_list = (res.get("metadatas") or [[]])[0]
    dists_list = (res.get("distances") or [[]])[0]

    hits: list[dict[str, Any]] = []
    for rec_id, doc_txt, meta, dist in zip(ids_list, docs_list, metas_list, dists_list):
        similarity = round(max(0.0, 1.0 - float(dist)), 4)
        hits.append({
            "id": rec_id,
            "text": doc_txt,
            "metadata": meta or {},
            "distance": float(dist),
            "similarity": similarity,
        })
    return hits


def collection_count(collection_name: str, base_dir: Path | None = None) -> int:
    return _get_collection(collection_name, base_dir=base_dir).count()


def get_collection_stats(
    collection_names: tuple[str, ...] = CORE_COLLECTIONS,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    counts = {name: collection_count(name, base_dir=base_dir) for name in collection_names}
    return {
        "backend": "ChromaDB (Core Persistent)",
        "db_path": str(get_chroma_dir(base_dir)),
        "collections": counts,
        "total_records": sum(counts.values()),
    }
