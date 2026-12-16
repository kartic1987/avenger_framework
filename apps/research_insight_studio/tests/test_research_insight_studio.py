import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import pymupdf

_STUDIO_ROOT = Path(__file__).resolve().parents[1]
if str(_STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(_STUDIO_ROOT))

from src.exporter import export_research_json, export_research_markdown, export_research_pdf
from src.ingestion import (
    ingest_demo_literature,
    ingest_from_biorxiv_query,
    ingest_from_pubmed_query,
    ingest_uploaded_files_or_zip,
)
from src.insight_engine import (
    answer_research_question,
    build_biomed_graph,
    enrich_paper_insights,
    highlight_keywords_markdown,
)
from src.parsers import segment_sections
from src.vector_store import (
    delete_paper,
    get_research_db_stats,
    list_papers,
    list_research_feedback,
    query_literature_and_internal_kb,
    record_research_feedback,
    release_chroma_client,
    save_paper_collection,
)


class _DummyUpload:
    def __init__(self, name: str, data: bytes):
        self.name = name
        self._data = data

    def getvalue(self) -> bytes:
        return self._data


def _make_pdf_bytes(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 72
    for line in lines:
        page.insert_text((72, y), line, fontsize=12)
        y += 22
    data = doc.tobytes()
    doc.close()
    return data


class ResearchInsightStudioTests(unittest.TestCase):
    def test_demo_xml_and_internal_parsing_segmentation_and_redaction(self):
        papers = [enrich_paper_insights(p, use_ai=False) for p in ingest_demo_literature()]
        self.assertEqual(len(papers), 4)

        kras_paper = next(p for p in papers if "39841205" in p["paper_id"])
        exp = kras_paper["experimental"]
        self.assertEqual(exp["study_type"], "Phase II Clinical Trial")
        self.assertIn("AVX-412", exp["compounds"])
        self.assertTrue(any("KRAS" in t.upper() for t in exp["targets_biomarkers"]))
        self.assertIn("n = 148", exp["cohort_sample_size"])
        self.assertTrue(exp["evidence_quote"])
        self.assertIn("Methods / Study Design", kras_paper["sections"])
        self.assertIn("Results / Findings", kras_paper["sections"])

        internal_doc = next(p for p in papers if p["paper_id"] == "INT-RPT-2026-089")
        self.assertGreaterEqual(internal_doc["redaction_count"], 1)
        self.assertNotIn("dr.kulkarni@internal-pharma.example", internal_doc["redacted_text"])

        highlighted = highlight_keywords_markdown("AVX-412 inhibits KRAS G12C cleanly.", ["AVX-412", "KRAS G12C"])
        self.assertIn(":yellow-background[**AVX-412**]", highlighted)
        self.assertIn(":yellow-background[**KRAS G12C**]", highlighted)

        graph = build_biomed_graph(papers)
        self.assertGreater(len(graph["nodes"]), 6)
        self.assertGreater(len(graph["links"]), 6)

    def test_pdf_and_zip_upload_with_zip_slip_protection(self):
        pdf_bytes = _make_pdf_bytes([
            "Title: Phase I Biomarker Trial of BRAF Inhibitor ZYX-101",
            "Abstract",
            "BRAF V600E melanoma patients (n = 42) treated with ZYX-101 achieved ORR 52.0% and IC50 = 9.5 nM.",
        ])
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("papers/trial_zyx.pdf", pdf_bytes)
        parsed = ingest_uploaded_files_or_zip([_DummyUpload("batch_papers.zip", buf.getvalue())])
        self.assertEqual(len(parsed), 1)
        self.assertIn("ZYX-101", parsed[0]["experimental"]["compounds"])

        evil_buf = io.BytesIO()
        with zipfile.ZipFile(evil_buf, "w") as zf:
            zf.writestr("../../outside.pdf", pdf_bytes)
        with self.assertRaises(ValueError):
            ingest_uploaded_files_or_zip([_DummyUpload("evil.zip", evil_buf.getvalue())])

        long_report = (
            "Causes of Diabetes Overview\n"
            + ("Diabetes causes elevated blood glucose and insulin dysregulation across tissues. " * 14)
            + "\nWhat causes type 1 diabetes?\n"
            + ("Autoimmune destruction of pancreatic beta cells eliminates insulin production. " * 14)
            + "\nWhat causes type 2 diabetes?\n"
            + ("Insulin resistance combined with progressive beta-cell dysfunction drives hyperglycemia. " * 14)
        )
        secs = segment_sections(long_report)
        self.assertGreaterEqual(len(secs), 2)
        self.assertLess(len(next(iter(secs.values()))), len(long_report))

    def test_chromadb_persistence_search_qa_feedback_and_exports(self):
        papers = [enrich_paper_insights(p, use_ai=False) for p in ingest_demo_literature()]

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            cdir = Path(td) / "ls_chroma"
            res = save_paper_collection(papers, collection_label="Test R&D", base_dir=cdir)
            self.assertEqual(res["papers_saved"], 4)
            self.assertGreater(res["sections_indexed"], 8)

            loaded = list_papers(base_dir=cdir)
            self.assertEqual(len(loaded), 4)

            hits = query_literature_and_internal_kb(
                "CYP3A4 drug interaction AUC spray-dried tablet",
                top_k=4,
                include_internal_rag=False,
                base_dir=cdir,
            )
            self.assertTrue(hits)
            self.assertEqual(hits[0]["paper_id"], "INT-RPT-2026-089")

            qa = answer_research_question(
                "What were the CRISPR CAR-T tumor regression outcomes and off-target rates?",
                papers=loaded,
                stakeholder_role="Principal Investigator",
                use_ai=False,
                include_internal_rag=False,
                base_dir=cdir,
            )
            self.assertTrue(qa["citations"])
            self.assertIn("ChromaDB", qa["mode"])

            record_research_feedback("PMID:39841205", rating=1, comment="Accurate ORR", stakeholder_role="Data Scientist", base_dir=cdir)
            self.assertEqual(len(list_research_feedback(base_dir=cdir)), 1)

            stats = get_research_db_stats(base_dir=cdir)
            self.assertEqual(stats["papers"], 4)

            self.assertTrue(delete_paper("PMID:39841205", base_dir=cdir))
            self.assertEqual(len(list_papers(base_dir=cdir)), 3)
            release_chroma_client(cdir)

        md_doc = export_research_markdown(papers, stakeholder_role="Research Associate")
        self.assertIn("Research Associate", md_doc)
        pdf_doc = export_research_pdf(papers, stakeholder_role="Principal Investigator")
        self.assertTrue(pdf_doc.startswith(b"%PDF"))
        json_doc = export_research_json(papers)
        self.assertIn("39841205", json_doc)

    def test_pubmed_and_biorxiv_sorting(self):
        captured_urls: list[str] = []

        class _FakeResp:
            def __init__(self, body: bytes):
                self._body = body

            def read(self) -> bytes:
                return self._body

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        pubmed_xml = """<?xml version="1.0"?>
        <PubmedArticleSet>
          <PubmedArticle><MedlineCitation><PMID>111</PMID>
            <Article><Journal><Title>J1</Title><JournalIssue><PubDate><Year>2024</Year></PubDate></JournalIssue></Journal>
            <ArticleTitle>Older Study</ArticleTitle><Abstract><AbstractText>KRAS abstract text.</AbstractText></Abstract></Article>
          </MedlineCitation></PubmedArticle>
          <PubmedArticle><MedlineCitation><PMID>222</PMID>
            <Article><Journal><Title>J2</Title><JournalIssue><PubDate><Year>2026</Year></PubDate></JournalIssue></Journal>
            <ArticleTitle>Newest Study</ArticleTitle><Abstract><AbstractText>KRAS G12C clinical update.</AbstractText></Abstract></Article>
          </MedlineCitation></PubmedArticle>
        </PubmedArticleSet>"""

        def _fake_urlopen(req, timeout=15):
            url = getattr(req, "full_url", str(req))
            captured_urls.append(url)
            if "esearch.fcgi" in url:
                return _FakeResp(json.dumps({"esearchresult": {"idlist": ["222", "111"]}}).encode("utf-8"))
            if "efetch.fcgi" in url:
                return _FakeResp(pubmed_xml.encode("utf-8"))
            if "api.biorxiv.org" in url:
                return _FakeResp(
                    json.dumps(
                        {
                            "messages": [{"total": 2}],
                            "collection": [
                                {
                                    "doi": "10.1101/older-title-match",
                                    "title": "KRAS G12C Inhibitor Discovery",
                                    "abstract": "KRAS G12C Inhibitor biochemical potency.",
                                    "category": "pharmacology",
                                    "date": "2026-10-01",
                                    "authors": "A. Author",
                                },
                                {
                                    "doi": "10.1101/newer-abstract-only",
                                    "title": "Unrelated Methods Paper",
                                    "abstract": "Brief mention of kras pathway only.",
                                    "category": "bioinformatics",
                                    "date": "2026-11-28",
                                    "authors": "B. Author",
                                },
                            ],
                        }
                    ).encode("utf-8")
                )
            raise AssertionError(f"Unexpected URL: {url}")

        with patch("src.ingestion.urllib.request.urlopen", side_effect=_fake_urlopen):
            pm_papers = ingest_from_pubmed_query("KRAS", max_results=2, sort_by="pub_date")
            self.assertEqual([p["paper_id"] for p in pm_papers], ["PMID:222", "PMID:111"])
            self.assertTrue(any("sort=pub_date" in u for u in captured_urls))

            bio_rel = ingest_from_biorxiv_query("KRAS G12C", max_results=2, sort_by="relevance")
            self.assertEqual(bio_rel[0]["paper_id"], "bioRxiv:10.1101/older-title-match")

            bio_new = ingest_from_biorxiv_query("KRAS G12C", max_results=2, sort_by="pub_date")
            self.assertEqual(bio_new[0]["paper_id"], "bioRxiv:10.1101/newer-abstract-only")


if __name__ == "__main__":
    unittest.main()
