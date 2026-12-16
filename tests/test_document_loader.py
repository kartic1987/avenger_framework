import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from PIL import Image, ImageDraw, ImageFont

from core.document_loader import extract_text, get_pdf_page_count, pdf_needs_ocr
from core.vector_db import (
    COLLECTION_RAG_CHUNKS,
    query_semantic,
    release_chroma_client,
    upsert_records,
)


def _make_scanned_pdf_bytes(text: str) -> bytes:
    """Create a single-page image-only PDF containing rendered text."""
    img = Image.new("RGB", (900, 220), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=42)
    draw.text((40, 80), text, fill="black", font=font)
    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")

    doc = pymupdf.open()
    page = doc.new_page(width=900, height=220)
    page.insert_image(page.rect, stream=png_buf.getvalue())
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_digital_pdf_bytes(text: str) -> bytes:
    """Create a single-page PDF with embedded digital text."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text, fontsize=14)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


class DocumentLoaderAndLLMTests(unittest.TestCase):
    def test_digital_pdf_extraction(self):
        pdf_bytes = _make_digital_pdf_bytes("Embedded digital PDF content for testing.")
        extracted = extract_text(pdf_bytes, "digital.pdf")
        self.assertIn("Embedded digital PDF content", extracted)

    def test_scanned_pdf_ocr_and_vector_store(self):
        pdf_bytes = _make_scanned_pdf_bytes("OFFLINE OCR TEST 2026")
        events = []
        extracted = extract_text(
            pdf_bytes,
            "scanned.pdf",
            progress_callback=lambda done, total, msg: events.append((done, total, msg)),
            use_cache=False,
        )
        normalized = extracted.replace(" ", "").upper()
        self.assertIn("OFFLINE", normalized)
        self.assertIn("OCR", normalized)
        self.assertIn("2026", normalized)
        self.assertTrue(events)

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
            cdir = Path(tmpdir) / "chroma_db"
            upsert_records(
                COLLECTION_RAG_CHUNKS,
                ids=["scan-1"],
                documents=[extracted],
                metadatas=[{"source": "scanned.pdf"}],
                base_dir=cdir,
            )
            hits = query_semantic(COLLECTION_RAG_CHUNKS, query_text="OFFLINE OCR", top_k=3, base_dir=cdir)
            self.assertGreaterEqual(len(hits), 1)
            release_chroma_client(cdir)

    def test_pdf_page_range_helpers_and_cache(self):
        doc = pymupdf.open()
        for page_num in range(1, 4):
            page = doc.new_page()
            page.insert_text((72, 72), f"Page {page_num} embedded digital content here.", fontsize=14)
        pdf_bytes = doc.tobytes()
        doc.close()

        self.assertEqual(get_pdf_page_count(pdf_bytes), 3)
        self.assertFalse(pdf_needs_ocr(pdf_bytes))

        with tempfile.TemporaryDirectory() as cache_tmp:
            with patch("core.document_loader._get_ocr_cache_dir", return_value=Path(cache_tmp)):
                page2_only = extract_text(pdf_bytes, "three.pdf", page_range=(2, 2), use_cache=True)
                self.assertIn("Page 2", page2_only)
                self.assertNotIn("Page 1", page2_only)
                self.assertNotIn("Page 3", page2_only)

                events = []
                cached_again = extract_text(
                    pdf_bytes,
                    "three.pdf",
                    page_range=(2, 2),
                    use_cache=True,
                    progress_callback=lambda d, t, m: events.append(m),
                )
                self.assertEqual(cached_again, page2_only)
                self.assertTrue(any("cache" in m.lower() for m in events))

    def test_llm_client_fallback_on_503(self):
        from core.llm import LLMClient

        class _FakeModels:
            def __init__(self):
                self.tried = []

            def generate_content(self, model, contents, config=None):
                self.tried.append(model)
                if model == "gemini-3.1-flash-lite":
                    raise RuntimeError("503 UNAVAILABLE")
                if model == "gemini-3.6-flash":
                    raise RuntimeError("504 DEADLINE_EXCEEDED")
                return type("Resp", (), {"text": f"ok from {model}"})()

        class _FakeClient:
            def __init__(self):
                self.models = _FakeModels()

        with (
            patch("core.llm.GEMINI_API_KEY", ""),
            patch("core.llm.GEMINI_MODEL", "gemini-3.1-flash-lite"),
            patch.dict("core.llm._RESOLVED_MODEL_CACHE", {}, clear=True),
        ):
            llm = LLMClient()
            llm.client = _FakeClient()
            out = llm.generate("Say hello")
            self.assertEqual(out, "ok from gemini-3.8-flash")
            self.assertEqual(
                llm.client.models.tried,
                ["gemini-3.1-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash"],
            )


if __name__ == "__main__":
    unittest.main()
