import tempfile
import unittest
from pathlib import Path

from unittest.mock import patch

from core.audit import AuditLogger, clear_audit_events, read_audit_events
from core.llm import LLMClient
from core.llm_audit import (
    clear_llm_usage,
    estimate_tokens,
    format_timestamp_ist,
    list_llm_usage_events,
    record_llm_usage,
    summarize_llm_usage,
)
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

    def test_llm_token_audit_summary_per_use_case(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            cdir = Path(td) / "llm_audit_chroma"
            self.assertEqual(format_timestamp_ist("2026-12-17T16:59:46+00:00"), "2026-12-17 22:29:46 IST")
            self.assertGreater(estimate_tokens("Suggest me ANC headphones"), 0)
            record_llm_usage(
                use_case="AI Shopping Assistant",
                model="gemini-3.1-flash-lite",
                prompt_tokens=180,
                completion_tokens=70,
                total_tokens=250,
                studio="retail_recommender_studio",
                latency_ms=320.5,
                base_dir=cdir,
            )
            record_llm_usage(
                use_case="Product Detail Q&A",
                model="gemini-3.1-flash-lite",
                prompt_tokens=120,
                completion_tokens=45,
                total_tokens=165,
                studio="retail_recommender_studio",
                latency_ms=210.0,
                base_dir=cdir,
            )
            record_llm_usage(
                use_case="Codebase Q&A",
                model="gemini-3.1-flash-lite",
                prompt_tokens=400,
                completion_tokens=100,
                total_tokens=500,
                studio="legacy_doc_studio",
                latency_ms=450.0,
                base_dir=cdir,
            )

            all_sum = summarize_llm_usage(base_dir=cdir)
            self.assertEqual(all_sum["total_calls"], 3)
            self.assertEqual(all_sum["total_tokens"], 915)
            self.assertEqual(all_sum["prompt_tokens"], 700)
            self.assertEqual(all_sum["completion_tokens"], 215)
            self.assertEqual(all_sum["top_use_case"], "Codebase Q&A")
            self.assertEqual(len(all_sum["by_use_case"]), 3)

            retail_sum = summarize_llm_usage(studio="retail_recommender_studio", base_dir=cdir)
            self.assertEqual(retail_sum["total_calls"], 2)
            self.assertEqual(retail_sum["total_tokens"], 415)
            self.assertEqual(retail_sum["top_use_case"], "AI Shopping Assistant")

            ev_list = list_llm_usage_events(use_case="Product Detail Q&A", base_dir=cdir)
            self.assertEqual(len(ev_list), 1)
            self.assertEqual(ev_list[0]["total_tokens"], 165)

            clear_llm_usage(studio="legacy_doc_studio", base_dir=cdir)
            self.assertEqual(summarize_llm_usage(base_dir=cdir)["total_calls"], 2)
            clear_llm_usage(base_dir=cdir)
            self.assertEqual(summarize_llm_usage(base_dir=cdir)["total_calls"], 0)
            release_chroma_client(cdir)

    def test_llm_client_extracts_usage_metadata(self):
        class _Usage:
            prompt_token_count = 310
            candidates_token_count = 95
            thoughts_token_count = 0
            total_token_count = 405

        class _Resp:
            text = "Here are two wireless headphones in stock."
            usage_metadata = _Usage()

        client = LLMClient.__new__(LLMClient)
        client.model = "gemini-3.1-flash-lite"

        class _Models:
            @staticmethod
            def generate_content(**_kwargs):
                return _Resp()

        class _FakeGenAI:
            models = _Models()

        client.client = _FakeGenAI()
        captured = []
        with patch("core.llm.record_llm_usage", side_effect=lambda **kw: captured.append(kw)):
            out = client.generate(
                "full wrapped prompt context",
                use_case="AI Shopping Assistant",
                studio="retail_recommender_studio",
                query_summary="suggest wireless headphones",
            )
        self.assertIn("wireless headphones", out)
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0]["prompt_tokens"], 310)
        self.assertEqual(captured[0]["completion_tokens"], 95)
        self.assertEqual(captured[0]["total_tokens"], 405)
        self.assertEqual(captured[0]["token_source"], "usage_metadata")
        self.assertEqual(captured[0]["use_case"], "AI Shopping Assistant")
        self.assertEqual(captured[0]["query_detail"], "suggest wireless headphones")


if __name__ == "__main__":
    unittest.main()
