import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

_STUDIO_ROOT = Path(__file__).resolve().parents[1]
if str(_STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(_STUDIO_ROOT))

from src.catalog_data import CUSTOMER_PROFILES, DEFAULT_INR_CATALOG
from src.catalog_ingestion import parse_uploaded_catalog_files, sync_live_dummyjson_catalog
from src.exporter import export_retail_uplift_pdf
from src.privacy_gdpr import anonymize_customer_session
from src.recommender_engine import (
    answer_product_question,
    answer_shopping_assistant,
    filter_skus_by_query,
    recommend_products,
)
from src.vector_store import (
    apply_category_promo,
    clear_shopper_history,
    format_inr,
    list_catalog_skus,
    list_retail_audit_events,
    list_retail_events,
    list_retail_feedback,
    load_shopper_history,
    record_retail_event,
    record_retail_feedback,
    record_shopper_signal,
    release_chroma_client,
    save_catalog_skus,
    update_sku_inventory_promo,
)


class _DummyUpload:
    def __init__(self, name: str, data: bytes):
        self.name = name
        self._data = data

    def getvalue(self) -> bytes:
        return self._data


class RetailRecommenderStudioTests(unittest.TestCase):
    def test_gdpr_anonymization_and_consent_toggle(self):
        priya = next(p for p in CUSTOMER_PROFILES if p["profile_key"] == "priya")
        anon_ok = anonymize_customer_session(priya, viewed_skus=["SKU-FW-201"], cart_skus=[], gdpr_consent=True)
        self.assertTrue(anon_ok["session_token"].startswith("ANON-"))
        self.assertNotIn("priya.sharma@example.in", anon_ok["anonymized_note"])
        self.assertNotIn("9876543210", anon_ok["anonymized_note"])
        self.assertTrue(anon_ok["past_purchases"])

        anon_no = anonymize_customer_session(priya, viewed_skus=["SKU-FW-201"], cart_skus=[], gdpr_consent=False)
        self.assertFalse(anon_no["gdpr_consent"])
        self.assertEqual(anon_no["masked_email"], "[CONSENT_WITHHELD]")
        self.assertEqual(anon_no["past_purchases"], [])

    def test_live_api_inr_sync_and_csv_zip_upload(self):
        class _FakeResp:
            def __init__(self, payload: bytes):
                self._payload = payload

            def read(self) -> bytes:
                return self._payload

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        mock_api = json.dumps({
            "products": [
                {
                    "id": 99,
                    "title": "Echo Smart Speaker",
                    "brand": "Echo",
                    "category": "mobile-accessories",
                    "description": "Compact voice smart speaker.",
                    "price": 40.0,
                    "discountPercentage": 15.0,
                    "stock": 12,
                    "rating": 4.6,
                    "thumbnail": "https://example.com/speaker.png",
                    "tags": ["audio", "smart"],
                }
            ]
        }).encode("utf-8")

        with patch("src.catalog_ingestion.urllib.request.urlopen", return_value=_FakeResp(mock_api)):
            synced = sync_live_dummyjson_catalog(limit=6)
        self.assertEqual(len(synced), 1)
        self.assertGreaterEqual(synced[0]["price_inr"], 3000)
        self.assertEqual(synced[0]["discount_pct"], 15)

        csv_bytes = (
            b"sku_id,title,brand,category,description,price_inr,discount_pct,promo_label,stock_qty,rating\n"
            b"SKU-UPL-1,Mi Power Bank 20000mAh,Xiaomi,Electronics,Fast charging power bank,2199,10,Deal,15,4.5\n"
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("feed/catalog.csv", csv_bytes)
        parsed = parse_uploaded_catalog_files([_DummyUpload("retail_feed.zip", buf.getvalue())])
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["price_inr"], 2199)

        evil_buf = io.BytesIO()
        with zipfile.ZipFile(evil_buf, "w") as zf:
            zf.writestr("../../outside.csv", csv_bytes)
        with self.assertRaises(ValueError):
            parse_uploaded_catalog_files([_DummyUpload("evil.zip", evil_buf.getvalue())])

    def test_chromadb_inventory_promo_recommender_chat_events_and_pdf(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            cdir = Path(td) / "retail_chroma"
            saved = save_catalog_skus(DEFAULT_INR_CATALOG, base_dir=cdir)
            self.assertEqual(saved, len(DEFAULT_INR_CATALOG))
            self.assertEqual(format_inr(4999), "₹4,999")

            priya = next(p for p in CUSTOMER_PROFILES if p["profile_key"] == "priya")
            anon = anonymize_customer_session(priya, viewed_skus=["SKU-FW-201"], cart_skus=[], gdpr_consent=True)

            # Out-of-stock SKU-HM-303 must be excluded
            rec_res = recommend_products(anon, query_text="waterproof running gear under ₹4000", top_k=4, base_dir=cdir)
            rec_ids = [r["sku_id"] for r in rec_res["recommendations"]]
            self.assertGreaterEqual(rec_res["excluded_out_of_stock"], 1)
            self.assertNotIn("SKU-HM-303", rec_ids)
            self.assertTrue(all(r["final_price_inr"] <= 4000 for r in rec_res["recommendations"]))

            # Live inventory update: flip top recommended SKU to Out of Stock -> immediately disappears
            top_sid = rec_ids[0]
            self.assertTrue(update_sku_inventory_promo(top_sid, stock_qty=0, base_dir=cdir))
            rec_after = recommend_products(anon, query_text="waterproof running gear under ₹4000", top_k=4, base_dir=cdir)
            self.assertNotIn(top_sid, [r["sku_id"] for r in rec_after["recommendations"]])

            # Category promo update
            cnt = apply_category_promo("Electronics", discount_pct=30, promo_label="Mega INR Sale", base_dir=cdir)
            self.assertGreaterEqual(cnt, 3)

            # Searching 'anc headphone' must return only ANC headphones, never shoes or watches
            filtered_anc = filter_skus_by_query(DEFAULT_INR_CATALOG, "anc headphone")
            self.assertEqual({s["sku_id"] for s in filtered_anc}, {"SKU-EL-101", "SKU-EL-103"})
            rec_anc = recommend_products(anon, query_text="anc headphone", top_k=4, base_dir=cdir)
            self.assertTrue({r["sku_id"] for r in rec_anc["recommendations"]}.issubset({"SKU-EL-101", "SKU-EL-103"}))

            # Searching 'headphone above 10000 from boat' must strictly enforce price (>=10K) AND brand (boAt)
            self.assertEqual(filter_skus_by_query(DEFAULT_INR_CATALOG, "headphone above 10000 from boat"), [])
            rec_boat_10k = recommend_products(anon, query_text="headphone above 10000 from boat", top_k=4, base_dir=cdir)
            self.assertEqual(rec_boat_10k["recommendations"], [])

            # Searching 'headphone above 10000' without brand restriction returns only Sony (>10K)
            self.assertEqual({s["sku_id"] for s in filter_skus_by_query(DEFAULT_INR_CATALOG, "headphone above 10000")}, {"SKU-EL-103"})
            # Brand filter 'headphone from boat' returns only boAt, never Sony
            self.assertEqual({s["sku_id"] for s in filter_skus_by_query(DEFAULT_INR_CATALOG, "headphone from boat")}, {"SKU-EL-101"})
            # Range & 'k' suffix filters
            self.assertEqual({s["sku_id"] for s in filter_skus_by_query(DEFAULT_INR_CATALOG, "above 10k")}, {"SKU-EL-103", "SKU-HM-301"})
            self.assertEqual(
                {s["sku_id"] for s in filter_skus_by_query(DEFAULT_INR_CATALOG, "shoes between 2000 and 4000")},
                {"SKU-FW-201"},
            )

            # Cold start: no views/searches -> strictly ranked by interests + rating + discount
            cold_session = {
                "session_token": "ANON-COLD",
                "gdpr_consent": True,
                "preferred_categories": ["Electronics", "Footwear & Apparel"],
                "budget_max_inr": 15000,
                "past_purchases": [],
                "viewed_skus": [],
                "recent_searches": [],
                "cart_skus": [],
                "history_hydrated": True,
            }
            cold_picks = recommend_products(cold_session, query_text="", top_k=3, base_dir=cdir)["recommendations"]
            self.assertTrue(all(p["category"] in {"Electronics", "Footwear & Apparel"} for p in cold_picks))

            # Cross-visit persistence: viewing SKU-FT-501 once or searching -> immediately & on next visit
            record_shopper_signal("view", "SKU-FT-501", "ANON-NEXT-VISIT", category="Fitness & Wearables", base_dir=cdir)
            next_visit_session = {
                "session_token": "ANON-NEXT-VISIT",
                "gdpr_consent": True,
                "preferred_categories": ["Electronics", "Footwear & Apparel"],
                "budget_max_inr": 12000,
                "viewed_skus": [],
                "cart_skus": [],
            }
            nv_recs = recommend_products(next_visit_session, query_text="", top_k=3, base_dir=cdir)["recommendations"]
            nv_ids = [r["sku_id"] for r in nv_recs]
            self.assertEqual(nv_ids[0], "SKU-FT-501")
            self.assertIn("SKU-EL-102", nv_ids)  # Similar Fitness & Wearables high-rating/discount item

            # Cross-visit search persistence (after reset / new session for another user)
            record_shopper_signal("search", "hepa air purifier", "ANON-SEARCH-VISIT", base_dir=cdir)
            sv_recs = recommend_products(
                {
                    "session_token": "ANON-SEARCH-VISIT",
                    "gdpr_consent": True,
                    "preferred_categories": ["Footwear & Apparel"],
                    "budget_max_inr": 15000,
                    "viewed_skus": [],
                    "cart_skus": [],
                },
                query_text="",
                top_k=3,
                base_dir=cdir,
            )["recommendations"]
            self.assertEqual(sv_recs[0]["sku_id"], "SKU-HM-301")

            self.assertGreaterEqual(clear_shopper_history("ANON-NEXT-VISIT", base_dir=cdir), 1)
            self.assertEqual(load_shopper_history("ANON-NEXT-VISIT", base_dir=cdir)["viewed_skus"], [])

            # Viewing SKU-FT-501 3x must surface it in top 3 AI recommendations even with other default interests
            guest_anon = {
                "session_token": "ANON-SHOPPER",
                "gdpr_consent": True,
                "preferred_categories": ["Footwear & Apparel", "Electronics"],
                "budget_max_inr": 12000,
                "past_purchases": [],
                "viewed_skus": ["SKU-FW-201", "SKU-FT-501", "SKU-FT-501", "SKU-FT-501"],
                "cart_skus": [],
                "anonymized_note": "Interested in: Footwear & Apparel, Electronics",
            }
            rec_repeated = recommend_products(guest_anon, query_text="", top_k=3, base_dir=cdir)
            self.assertEqual(rec_repeated["recommendations"][0]["sku_id"], "SKU-FT-501")

            # Conversational assistant grounded in INR & stock (including natural pronouns/filler)
            chat_res = answer_shopping_assistant("Show wireless headphones under ₹9000", anon, use_ai=False, base_dir=cdir)
            self.assertTrue(chat_res["products"])
            self.assertIn("₹", chat_res["reply"])
            chat_wireless = answer_shopping_assistant("suggest me wireless headphone", anon, use_ai=False, base_dir=cdir)
            self.assertTrue({p["sku_id"] for p in chat_wireless["products"]} & {"SKU-EL-101", "SKU-EL-103"})
            chat_anc = answer_shopping_assistant("Suggest me ANC headphones", anon, use_ai=False, base_dir=cdir)
            self.assertTrue({p["sku_id"] for p in chat_anc["products"]} & {"SKU-EL-101", "SKU-EL-103"})
            chat_high_val = answer_shopping_assistant("What's the higest valued product available", anon, use_ai=False, base_dir=cdir)
            self.assertTrue(chat_high_val["products"])
            self.assertEqual(chat_high_val["products"][0]["sku_id"], "SKU-HM-301")
            chat_rated_shoe = answer_shopping_assistant("highest rated shoe", anon, use_ai=False, base_dir=cdir)
            self.assertTrue(chat_rated_shoe["products"])
            self.assertEqual(chat_rated_shoe["products"][0]["sku_id"], "SKU-FW-202")
            chat_expensive_hp = answer_shopping_assistant("most expensive headphone", anon, use_ai=False, base_dir=cdir)
            self.assertTrue(chat_expensive_hp["products"])
            self.assertEqual(chat_expensive_hp["products"][0]["sku_id"], "SKU-EL-103")

            # Single-product View Q&A grounded in that SKU
            prod_qa = answer_product_question("What is the battery life?", DEFAULT_INR_CATALOG[0], use_ai=False)
            self.assertIn("boAt Nirvana", prod_qa["reply"])
            self.assertIn("₹", prod_qa["reply"])

            # Events, feedback, audit logs & PDF report
            record_retail_event("impression", "SKU-EL-101", "Electronics", "AI Recommendation", 3499, anon["session_token"], base_dir=cdir)
            record_retail_event("click", "SKU-EL-101", "Electronics", "AI Recommendation", 3499, anon["session_token"], base_dir=cdir)
            record_retail_event("add_to_cart", "SKU-EL-101", "Electronics", "AI Recommendation", 3499, anon["session_token"], base_dir=cdir)
            record_retail_feedback("SKU-EL-101", rating=1, session_token=anon["session_token"], base_dir=cdir)

            events = list_retail_events(base_dir=cdir)
            fb = list_retail_feedback(base_dir=cdir)
            self.assertEqual(len(events), 3)
            self.assertEqual(len(fb), 1)
            self.assertTrue(list_retail_audit_events(base_dir=cdir))

            pdf_bytes = export_retail_uplift_pdf(list_catalog_skus(base_dir=cdir), events, fb)
            self.assertTrue(pdf_bytes.startswith(b"%PDF"))
            self.assertNotIn(b"\xe2\x82\xb9", pdf_bytes)  # Uses clean Rs. in Helvetica PDF

            release_chroma_client(cdir)
