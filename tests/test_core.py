import tempfile
import unittest
from pathlib import Path

from core.audit import AuditLogger, clear_audit_events, read_audit_events
from core.vector_db import (
    COLLECTION_AUDIT_EVENTS,
    COLLECTION_RAG_CHUNKS,
    get_collection_stats,
    query_semantic,
    release_chroma_client,
    upsert_records,
)


class CoreTests(unittest.TestCase):
    def test_audit_log_reader_by_module_and_all(self):
        with tempfile.TemporaryDirectory() as td:
            log_dir = Path(td)
            doc_logger = AuditLogger(module="document", log_path=log_dir / "document.jsonl")
            doc_logger.record(action="TEXT_EXTRACTED", target="sample.pdf", status="SUCCESS")

            rag_logger = AuditLogger(module="rag", log_path=log_dir / "rag.jsonl")
            rag_logger.record(action="QUERY_ANSWERED", target="policy.pdf", status="SUCCESS")

            doc_events = read_audit_events(module="document", log_dir=log_dir)
            self.assertEqual(len(doc_events), 1)
            self.assertEqual(doc_events[0]["action"], "TEXT_EXTRACTED")

            rag_events = read_audit_events(module="rag", log_dir=log_dir)
            self.assertEqual(len(rag_events), 1)
            self.assertEqual(rag_events[0]["action"], "QUERY_ANSWERED")

            all_events = read_audit_events(module=None, log_dir=log_dir)
            self.assertEqual(len(all_events), 2)

            removed = clear_audit_events(module=None, log_dir=log_dir)
            self.assertEqual(removed, 2)
            self.assertEqual(read_audit_events(module=None, log_dir=log_dir), [])

    def test_core_vector_db_cross_module_search(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            cdir = Path(td) / "core_chroma"
            upsert_records(
                COLLECTION_RAG_CHUNKS,
                ids=["doc-1"],
                documents=["Automated document intelligence and semantic retrieval pipeline."],
                metadatas=[{"source": "overview.md"}],
                base_dir=cdir,
            )
            hits = query_semantic(COLLECTION_RAG_CHUNKS, query_text="semantic retrieval pipeline", top_k=3, base_dir=cdir)
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["id"], "doc-1")

            upsert_records(
                COLLECTION_AUDIT_EVENTS,
                ids=["evt-1"],
                documents=["DOCUMENT INDEXED overview.md"],
                metadatas=[{"module": "rag"}],
                base_dir=cdir,
            )
            stats = get_collection_stats(base_dir=cdir)
            self.assertGreaterEqual(stats["total_records"], 2)
            release_chroma_client(cdir)


if __name__ == "__main__":
    unittest.main()
