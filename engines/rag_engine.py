import json
from pathlib import Path
import re

from core.config import KNOWLEDGE_DIR
from core.document_loader import extract_text
from core.guardrails import validate_input
from core.llm import LLMClient
from core.vector_db import (
    COLLECTION_RAG_CHUNKS,
    delete_records,
    get_records,
    query_semantic,
    upsert_records,
)


def chunk_text(text: str, size: int = 900, overlap: int = 120) -> list[str]:
    words = text.split()
    if not words:
        return []
    chunks, start = [], 0
    while start < len(words):
        chunks.append(" ".join(words[start:start + size]))
        start += max(1, size - overlap)
    return chunks


class RAGEngine:
    def __init__(self, directory: Path = KNOWLEDGE_DIR, llm=None):
        self.directory = Path(directory)
        self.llm = llm or LLMClient()
        is_default = self.directory.resolve() == KNOWLEDGE_DIR.resolve()
        self._chroma_base: Path | None = None if is_default else (self.directory / "chroma_db")
        if not is_default:
            self.directory.mkdir(parents=True, exist_ok=True)

    def _migrate_legacy_index_once(self) -> None:
        legacy_index = self.directory / "index.json"
        if not legacy_index.is_file():
            return
        try:
            entries = json.loads(legacy_index.read_text(encoding="utf-8"))
            if entries:
                ids = [f"{e['source']}::legacy::{idx}" for idx, e in enumerate(entries)]
                docs = [e["chunk"] for e in entries]
                metas = [{"source": str(e["source"]), "chunk_index": idx} for idx, e in enumerate(entries)]
                upsert_records(
                    COLLECTION_RAG_CHUNKS,
                    ids=ids,
                    documents=docs,
                    metadatas=metas,
                    prefer_gemini=False,
                    base_dir=self._chroma_base,
                )
            legacy_index.unlink()
        except Exception:
            pass

    def ingest(self, filename: str, data: bytes, progress_callback=None, page_range=None) -> int:
        text = extract_text(data, filename, progress_callback=progress_callback, page_range=page_range)
        if not text.strip():
            raise ValueError("No text could be extracted from the document.")
        safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(filename).name)
        chunks = chunk_text(text)
        delete_records(COLLECTION_RAG_CHUNKS, where={"source": safe_name}, base_dir=self._chroma_base)
        ids = [f"{safe_name}::{idx}" for idx in range(len(chunks))]
        metas = [{"source": safe_name, "chunk_index": idx} for idx in range(len(chunks))]
        upsert_records(
            COLLECTION_RAG_CHUNKS,
            ids=ids,
            documents=chunks,
            metadatas=metas,
            prefer_gemini=bool(getattr(self.llm, "is_live", False)),
            base_dir=self._chroma_base,
        )
        return len(chunks)

    def retrieve(self, question: str, top_k: int = 4) -> list[dict]:
        ok, error = validate_input(question, 4000)
        if not ok:
            raise ValueError(error)
        self._migrate_legacy_index_once()

        hits = query_semantic(
            COLLECTION_RAG_CHUNKS,
            query_text=question,
            top_k=max(top_k * 2, 8),
            prefer_gemini=bool(getattr(self.llm, "is_live", False)),
            base_dir=self._chroma_base,
        )
        if not hits:
            # Fallback scan on metadata/doc text for exact short tokens if needed
            all_recs = get_records(COLLECTION_RAG_CHUNKS, include=["documents", "metadatas"], base_dir=self._chroma_base)
            q_low = question.lower()
            exact_hits = []
            for doc_txt, meta in zip(all_recs.get("documents") or [], all_recs.get("metadatas") or []):
                if q_low in (doc_txt or "").lower():
                    exact_hits.append({"source": (meta or {}).get("source", ""), "text": doc_txt, "score": 0.5})
            return exact_hits[:top_k]

        q_tokens = set(re.findall(r"[a-z0-9_]{2,}", question.lower()))
        rescored: list[dict] = []
        for h in hits:
            doc_txt = h["text"] or ""
            lex_hits = sum(1 for tok in q_tokens if tok in doc_txt.lower())
            combined = h["similarity"] + (0.15 * lex_hits)
            rescored.append({
                "source": (h["metadata"] or {}).get("source", ""),
                "text": doc_txt,
                "score": round(combined, 4),
            })
        rescored.sort(key=lambda item: item["score"], reverse=True)
        return [r for r in rescored[:top_k] if r["score"] > 0]

    def ask(self, question: str, top_k: int = 4) -> dict:
        hits = self.retrieve(question, top_k)
        if not hits:
            return {
                "answer": "I could not find relevant information in the indexed knowledge sources.",
                "sources": [],
            }
        context = "\n\n".join(f"[Source: {h['source']}]\n{h['text']}" for h in hits)
        answer = self.llm.generate(
            f"Answer only using the context below. If the answer is not present, say so. "
            f"Cite source filenames in the answer.\n\nCONTEXT:\n{context}\n\nQUESTION:\n{question}",
            "You are a grounded knowledge assistant. Do not use outside knowledge.",
        )
        return {"answer": answer, "sources": hits}
