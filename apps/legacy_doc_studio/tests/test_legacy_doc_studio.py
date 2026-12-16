import io
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

_STUDIO_ROOT = Path(__file__).resolve().parents[1]
if str(_STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(_STUDIO_ROOT))

from src.doc_generator import (
    answer_codebase_question,
    build_documentation_bundle,
    search_codebase,
)
from src.exporter import export_json_bundle, export_markdown_bundle, export_pdf_bundle
from src.ingestion import (
    ingest_from_demo_repo,
    ingest_from_zip_bytes,
    parse_github_url,
    safe_extract_zip_bytes,
)
from src.parsers import build_dependency_graph, parse_source_file, redact_sensitive_code
from src.storage import (
    delete_workspace,
    list_feedback,
    list_workspaces,
    load_workspace,
    record_feedback,
    release_chroma_client,
    save_workspace,
)
from src.vector_store import get_vectordb_stats, query_chunks_semantic


def _make_zip_bytes(entries: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return buf.getvalue()


class LegacyDocStudioTests(unittest.TestCase):
    def test_multilanguage_parsers_and_secret_redaction(self):
        java_code = '''
        package com.acme.billing;
        import com.acme.billing.LedgerDao;
        public class InvoiceJob {
            private static final String JDBC = "jdbc:oracle:thin:admin/Secret99@dbhost:1521:ORCL";
            public void runBatch() {
                // call PKG_BILLING.APPLY_TAX()
            }
        }
        '''
        parsed_java = parse_source_file("src/InvoiceJob.java", java_code)
        self.assertEqual(parsed_java["language"], "Java")
        self.assertIn("InvoiceJob", parsed_java["classes"])
        self.assertIn("runBatch", parsed_java["methods"])
        self.assertGreaterEqual(parsed_java["redaction_count"], 1)
        self.assertNotIn("Secret99", parsed_java["redacted_text"])

        cobol_code = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. PAYROLL1.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       COPY EMPREC.
       PROCEDURE DIVISION.
       0000-START.
           CALL 'TAXCALC' USING EMP-ID
           EXEC SQL
               SELECT GROSS_PAY FROM EMP_SALARIES
           END-EXEC
           STOP RUN.
"""
        parsed_cobol = parse_source_file("cobol/PAYROLL1.cbl", cobol_code)
        self.assertEqual(parsed_cobol["language"], "COBOL")
        self.assertIn("PAYROLL1", parsed_cobol["classes"])
        self.assertIn("EMPREC", parsed_cobol["copybooks"])
        self.assertIn("TAXCALC", parsed_cobol["calls"])
        self.assertIn("EMP_SALARIES", parsed_cobol["tables"])

        redacted, cnt = redact_sensitive_code("api_key='AIzaSyDummySecret123456' password=MyPass123")
        self.assertGreaterEqual(cnt, 2)
        self.assertNotIn("MyPass123", redacted)
        self.assertNotIn("AIzaSyDummySecret123456", redacted)

    def test_github_url_parsing_and_validation(self):
        parsed = parse_github_url("https://github.com/octocat/Hello-World/tree/develop/src/legacy")
        self.assertEqual(parsed["owner"], "octocat")
        self.assertEqual(parsed["repo"], "Hello-World")
        self.assertEqual(parsed["branch"], "develop")
        self.assertEqual(parsed["subdir"], "src/legacy")
        self.assertEqual(parsed["clone_url"], "https://github.com/octocat/Hello-World.git")

        with self.assertRaises(ValueError):
            parse_github_url("https://gitlab.com/owner/repo")
        with self.assertRaises(ValueError):
            parse_github_url("https://github.com/only-owner")

    def test_zip_ingestion_strips_root_and_blocks_zip_slip(self):
        good_zip = _make_zip_bytes({
            "legacy-app-main/src/Billing.java": "package app; public class Billing { public void post() {} }",
            "legacy-app-main/plsql/PKG_TAX.sql": "CREATE OR REPLACE PACKAGE BODY PKG_TAX AS PROCEDURE CALC IS BEGIN INSERT INTO TAX_LOG VALUES (1); END; END PKG_TAX;",
            "legacy-app-main/README.md": "# Legacy Billing",
        })
        ingested = ingest_from_zip_bytes(good_zip, "legacy-app-main.zip")
        paths = {f["path"] for f in ingested["files"]}
        self.assertEqual(paths, {"src/Billing.java", "plsql/PKG_TAX.sql", "README.md"})
        self.assertGreaterEqual(len(ingested["dependency_graph"]["edges"]), 1)

        evil_zip = _make_zip_bytes({"../../outside.java": "class Hack {}"})
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                safe_extract_zip_bytes(evil_zip, Path(td) / "dest")

    def test_demo_bundle_search_qa_storage_feedback_and_exports(self):
        ingested = ingest_from_demo_repo()
        bundle = build_documentation_bundle(ingested, use_ai=False)

        metrics = bundle["metrics"]
        self.assertEqual(metrics["after_doc_coverage_pct"], 100.0)
        self.assertLess(metrics["before_doc_coverage_pct"], 100.0)
        self.assertGreater(metrics["redacted_secrets_count"], 0)
        self.assertIn("flowchart LR", bundle["diagrams"]["architecture_mermaid"])
        self.assertIn("sequenceDiagram", bundle["diagrams"]["sequence_mermaid"])

        hits = search_codebase(bundle, "PKG_SETTLEMENT")
        self.assertTrue(hits)
        self.assertTrue(any("PKG_SETTLEMENT" in h["path"] or "SettlementService" in h["path"] for h in hits))

        qa = answer_codebase_question(bundle, "How does SettlementService interact with BILLCALC and PKG_SETTLEMENT?", use_ai=False)
        self.assertTrue(qa["citations"])
        self.assertIn("PKG_SETTLEMENT", qa["answer"])

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            wdir = Path(td) / "chroma"
            saved = save_workspace(bundle, base_dir=wdir, prefer_gemini_embeddings=False)
            self.assertEqual(len(list_workspaces(base_dir=wdir)), 1)
            loaded = load_workspace(saved["workspace_id"], base_dir=wdir)
            self.assertEqual(loaded["repo_name"], bundle["repo_name"])
            self.assertGreater(loaded["metrics"]["vectordb_chunks"], 0)
            self.assertEqual(loaded["embedding_backend"], "local-hash-384")

            stats = get_vectordb_stats(base_dir=wdir)
            self.assertEqual(stats["workspace_count"], 1)
            self.assertEqual(stats["chunk_count"], loaded["metrics"]["vectordb_chunks"])

            sem_hits = query_chunks_semantic(
                workspace_id=saved["workspace_id"],
                query="late fee overdue penalty calculation",
                prefer_gemini_embeddings=False,
                base_dir=wdir,
            )
            self.assertTrue(sem_hits)
            self.assertTrue(any("BILLCALC" in (h["metadata"].get("path", "")) for h in sem_hits))

            hybrid_hits = search_codebase(loaded, "overdue penalty", base_dir=wdir)
            self.assertTrue(hybrid_hits)
            self.assertTrue(any(h.get("semantic_similarity", 0) > 0 for h in hybrid_hits))

            vdb_qa = answer_codebase_question(
                loaded,
                "Which module calculates overdue penalty fees?",
                use_ai=False,
                base_dir=wdir,
            )
            self.assertIn("ChromaDB", vdb_qa["mode"])
            self.assertTrue(vdb_qa["citations"])

            record_feedback(saved["workspace_id"], "cobol/BILLCALC.cbl", rating=1, comment="Clear breakdown", base_dir=wdir)
            fbs = list_feedback(saved["workspace_id"], base_dir=wdir)
            self.assertEqual(len(fbs), 1)
            self.assertEqual(fbs[0]["rating"], 1)

            self.assertTrue(delete_workspace(saved["workspace_id"], base_dir=wdir))
            self.assertEqual(get_vectordb_stats(base_dir=wdir)["workspace_count"], 0)
            self.assertEqual(get_vectordb_stats(base_dir=wdir)["chunk_count"], 0)
            release_chroma_client(wdir)

        md_txt = export_markdown_bundle(bundle, stakeholder_role="QA Team")
        self.assertIn("QA Team", md_txt)
        pdf_bytes = export_pdf_bundle(bundle, stakeholder_role="Project Manager")
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))
        json_txt = export_json_bundle(bundle)
        self.assertIn("BILLCALC", json_txt)


if __name__ == "__main__":
    unittest.main()
