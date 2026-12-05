import io
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

import pymupdf

_STUDIO_ROOT = Path(__file__).resolve().parents[1]
if str(_STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(_STUDIO_ROOT))

from src.exporter import export_crm_case_pdf, export_monitoring_pdf
from src.inquiry_engine import classify_department, handle_citizen_inquiry
from src.kb_ingestion import parse_uploaded_kb_files
from src.privacy_normalizer import anonymize_citizen_text, normalize_inquiry_text
from src.sample_civic_data import DEFAULT_MUNICIPAL_KB
from src.vector_store import (
    delete_kb_article,
    get_civic_db_stats,
    list_citizen_feedback,
    list_civic_audit_events,
    list_crm_cases,
    list_kb_articles,
    record_citizen_feedback,
    release_chroma_client,
    save_kb_articles,
    update_crm_case_status,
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


class CitizenInquiryStudioTests(unittest.TestCase):
    def test_voice_normalization_and_pii_anonymization(self):
        raw = "[00:14] Caller: My SSN is 123-45-6789, email john.doe@example.org, phone 415-555-0199."
        norm = normalize_inquiry_text(raw, channel="Voice Transcript")
        self.assertNotIn("[00:14]", norm)
        self.assertNotIn("Caller:", norm)

        redacted, count = anonymize_citizen_text(norm)
        self.assertGreaterEqual(count, 3)
        self.assertNotIn("123-45-6789", redacted)
        self.assertNotIn("john.doe@example.org", redacted)
        self.assertNotIn("415-555-0199", redacted)

    def test_kb_upload_zip_and_zip_slip_protection(self):
        pdf_bytes = _make_pdf_bytes([
            "Municipal Solar Incentive Permit Guide",
            "Residential rooftop solar permits receive expedited 5-day review and $50 fee waiver.",
        ])
        csv_bytes = (
            b"kb_id,department,category,title,content,sla_hours\n"
            b"KB-CSV-1,Housing,Rental,Voucher Transfer Policy,Tenants may port Housing Choice Vouchers across districts.,24\n"
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("kb/solar_permit.pdf", pdf_bytes)
            zf.writestr("kb/housing.csv", csv_bytes)

        parsed = parse_uploaded_kb_files([_DummyUpload("policies.zip", buf.getvalue())])
        self.assertEqual(len(parsed), 2)
        self.assertTrue(any(p["department"] == "Permits" for p in parsed))
        self.assertTrue(any(p["kb_id"] == "KB-CSV-1" for p in parsed))

        evil_buf = io.BytesIO()
        with zipfile.ZipFile(evil_buf, "w") as zf:
            zf.writestr("../../outside.pdf", pdf_bytes)
        with self.assertRaises(ValueError):
            parse_uploaded_kb_files([_DummyUpload("evil.zip", evil_buf.getvalue())])

    def test_chromadb_triage_escalation_dialogue_feedback_and_pdf_exports(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            cdir = Path(td) / "civic_chroma"
            saved = save_kb_articles(DEFAULT_MUNICIPAL_KB, base_dir=cdir)
            self.assertEqual(saved, len(DEFAULT_MUNICIPAL_KB))
            self.assertEqual(len(list_kb_articles(department="Housing", base_dir=cdir)), 2)

            # Standard AI self-service inquiry (SNAP food assistance)
            res_ok = handle_citizen_inquiry(
                "What documents do I need for SNAP food benefits?",
                channel="Web Portal",
                use_ai=False,
                base_dir=cdir,
            )
            c_ok = res_ok["case"]
            self.assertEqual(c_ok["department"], "Social Services")
            self.assertFalse(c_ok["escalated"])
            self.assertIn("KB-SOC-101", c_ok["cited_kb_ids"])

            # High-urgency eviction inquiry + citizen PII -> must anonymize and escalate
            res_esc = handle_citizen_inquiry(
                "I have a 14-day eviction court notice next Monday; reach me at jane@example.com or 9876543210.",
                channel="Mobile App",
                use_ai=False,
                base_dir=cdir,
            )
            c_esc = res_esc["case"]
            self.assertEqual(c_esc["department"], "Housing")
            self.assertTrue(c_esc["escalated"])
            self.assertIn("High", c_esc["priority"])
            self.assertNotIn("jane@example.com", c_esc["redacted_inquiry"])

            # Multi-turn follow-up keeps prior department context
            dept_follow, _ = classify_department(
                "How many months of arrears are covered?",
                conversation_history=[{"role": "user", "content": "I got a 14-day eviction notice."}],
            )
            self.assertEqual(dept_follow, "Housing")

            # Out-of-scope inquiry (e.g. Aadhaar card) must NOT cite unrelated Social Services KB or claim AI Resolved
            res_oos = handle_citizen_inquiry(
                "What documents do I need for an Aadhaar card application?",
                channel="Web Portal",
                use_ai=False,
                base_dir=cdir,
            )
            c_oos = res_oos["case"]
            self.assertEqual(c_oos["department"], "General Citizen Services")
            self.assertTrue(c_oos["escalated"])
            self.assertEqual(c_oos["status"], "Escalated to Agent")
            self.assertEqual(c_oos["cited_kb_ids"], [])
            self.assertIn("Low KB Coverage", c_oos["escalation_reasons"])

            # CRM status update, feedback, audit logs & stats
            self.assertTrue(update_crm_case_status(c_esc["case_id"], "In Review", "Assigned specialist", base_dir=cdir))
            cases = list_crm_cases(base_dir=cdir)
            self.assertEqual(len(cases), 3)
            self.assertTrue(any(c["case_id"] == c_esc["case_id"] and c["status"] == "In Review" for c in cases))

            record_citizen_feedback(c_ok["case_id"], rating=1, department="Social Services", channel="Web Portal", base_dir=cdir)
            fb = list_citizen_feedback(base_dir=cdir)
            self.assertEqual(len(fb), 1)
            self.assertTrue(list_civic_audit_events(base_dir=cdir))
            self.assertEqual(get_civic_db_stats(base_dir=cdir)["crm_cases"], 3)

            # Delete one KB article cleanly
            self.assertTrue(delete_kb_article("KB-PRM-302", base_dir=cdir))
            self.assertEqual(get_civic_db_stats(base_dir=cdir)["kb_articles"], len(DEFAULT_MUNICIPAL_KB) - 1)

            # PDF reports
            case_pdf = export_crm_case_pdf(c_esc)
            self.assertTrue(case_pdf.startswith(b"%PDF"))
            mon_pdf = export_monitoring_pdf(cases, fb)
            self.assertTrue(mon_pdf.startswith(b"%PDF"))

            release_chroma_client(cdir)
