from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any
import uuid

from core.document_loader import extract_text
from core.structured_extractor import clean_json_response
from core.vector_db import (
    COLLECTION_LOAN_POLICIES,
    get_records,
    query_semantic,
    upsert_records,
)

POLICY_EXTRACTION_PROMPT = """
You are a banking policy parser. Extract loan eligibility criteria and promotional offers
visibly present in the uploaded policy document. Do not invent missing values.
Return ONLY valid JSON with this exact shape:
{
  "bank_name": null,
  "product_name": null,
  "summary": null,
  "rules": {
    "minimum_net_monthly_income": null,
    "minimum_age_years": null,
    "maximum_age_years": null,
    "minimum_tenure_months": null,
    "maximum_tenure_months": null,
    "min_loan_amount_inr": null,
    "max_loan_amount_inr": null,
    "maximum_foir_percent": null,
    "minimum_credit_score": null,
    "default_annual_interest_rate_percent": null,
    "processing_fee_percent": null,
    "eligible_employment_types": [],
    "required_document_types": []
  },
  "offer_highlights": []
}
Use numeric values (no commas or currency symbols) for amounts, percentages, ages, and months.
Allowed document type names inside required_document_types:
AADHAAR, PAN, VOTER_ID, SALARY_SLIP, BANK_STATEMENT, LOAN_APPLICATION.
"""

_DEFAULT_RULES = {
    "minimum_net_monthly_income": 25000,
    "minimum_age_years": 21,
    "maximum_age_years": 60,
    "minimum_tenure_months": 12,
    "maximum_tenure_months": 84,
    "min_loan_amount_inr": 50000,
    "max_loan_amount_inr": 4000000,
    "maximum_foir_percent": 50,
    "minimum_credit_score": 650,
    "default_annual_interest_rate_percent": 11.5,
    "processing_fee_percent": 1.0,
    "eligible_employment_types": ["SALARIED", "SELF_EMPLOYED"],
    "required_document_types": ["PAN", "AADHAAR", "SALARY_SLIP", "LOAN_APPLICATION"],
}


@dataclass
class PolicyRecord:
    policy_id: str
    bank_name: str
    product_name: str
    version: int
    status: str
    filename: str
    uploaded_by: str
    created_at_utc: str
    summary: str
    rules: dict[str, Any]
    offer_highlights: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _num_match(pattern: str, text: str) -> float | None:
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return None
    raw = match.group(1).replace(",", "").strip()
    try:
        return float(raw)
    except ValueError:
        return None


def parse_policy_text_fallback(text: str, filename: str = "") -> dict[str, Any]:
    """Deterministic regex/heuristic policy parser when Gemini is unavailable."""
    upper = text.upper()
    bank_name = "Bank Policy"
    for candidate in ("SBI", "State Bank of India", "HDFC", "ICICI", "Axis Bank", "Kotak"):
        if candidate.upper() in upper:
            bank_name = candidate
            break

    product_match = re.search(r"(?:Product|Scheme|Loan\s+Type)\s*[:\-]\s*(.+)", text, re.IGNORECASE)
    product_name = product_match.group(1).strip() if product_match else (Path(filename).stem.replace("_", " ").title() or "Personal Loan")

    min_income = _num_match(r"(?:Min(?:imum)?\s+(?:Net\s+)?Monthly\s+Income|Net\s+Salary)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([0-9,]+)", text)
    min_age = _num_match(r"Age\s*(?:Limit|Criteria)?\s*[:\-]?\s*(\d{2})\s*(?:to|-|–)\s*\d{2}", text)
    max_age = _num_match(r"Age\s*(?:Limit|Criteria)?\s*[:\-]?\s*\d{2}\s*(?:to|-|–)\s*(\d{2})", text)
    min_tenure = _num_match(r"Tenure\s*[:\-]?\s*(\d{1,3})\s*(?:to|-|–)\s*\d{1,3}\s*months", text)
    max_tenure = _num_match(r"Tenure\s*[:\-]?\s*\d{1,3}\s*(?:to|-|–)\s*(\d{1,3})\s*months", text)
    min_loan = _num_match(r"Loan\s+Amount\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([0-9,]+)\s*(?:to|-|–)\s*(?:INR|Rs\.?|₹)?\s*[0-9,]+", text)
    max_loan = _num_match(r"Loan\s+Amount\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*[0-9,]+\s*(?:to|-|–)\s*(?:INR|Rs\.?|₹)?\s*([0-9,]+)", text)
    max_foir = _num_match(r"(?:Max(?:imum)?\s+FOIR|FOIR(?:\s+Limit)?)\s*[:\-]?\s*([0-9]+(?:\.[0-9]+)?)\s*%", text)
    min_score = _num_match(r"(?:Min(?:imum)?\s+(?:CIBIL|Credit)\s+Score|Credit\s+Score)\s*[:\-]?\s*(\d{3})", text)
    rate = _num_match(r"(?:Interest\s+Rate|ROI)\s*[:\-]?\s*(?:from\s*)?([0-9]+(?:\.[0-9]+)?)\s*%", text)
    proc_fee = _num_match(r"Processing\s+Fee\s*[:\-]?\s*([0-9]+(?:\.[0-9]+)?)\s*%", text)

    req_docs = []
    for doc_key, tokens in (
        ("PAN", ("PAN",)),
        ("AADHAAR", ("AADHAAR", "AADHAR")),
        ("VOTER_ID", ("VOTER", "EPIC")),
        ("SALARY_SLIP", ("SALARY SLIP", "PAYSLIP", "PAY SLIP")),
        ("BANK_STATEMENT", ("BANK STATEMENT",)),
        ("LOAN_APPLICATION", ("LOAN APPLICATION", "APPLICATION FORM")),
    ):
        if any(tok in upper for tok in tokens):
            req_docs.append(doc_key)

    offers = []
    for line in text.splitlines():
        stripped = line.strip("•-* \t")
        if stripped and any(kw in stripped.lower() for kw in ("offer", "waiver", "concession", "pre-approved", "discount", "zero")):
            offers.append(stripped)

    rules = dict(_DEFAULT_RULES)
    overrides = {
        "minimum_net_monthly_income": min_income,
        "minimum_age_years": int(min_age) if min_age else None,
        "maximum_age_years": int(max_age) if max_age else None,
        "minimum_tenure_months": int(min_tenure) if min_tenure else None,
        "maximum_tenure_months": int(max_tenure) if max_tenure else None,
        "min_loan_amount_inr": min_loan,
        "max_loan_amount_inr": max_loan,
        "maximum_foir_percent": max_foir,
        "minimum_credit_score": int(min_score) if min_score else None,
        "default_annual_interest_rate_percent": rate,
        "processing_fee_percent": proc_fee,
        "required_document_types": req_docs or _DEFAULT_RULES["required_document_types"],
    }
    for k, v in overrides.items():
        if v is not None:
            rules[k] = v

    return {
        "bank_name": bank_name,
        "product_name": product_name,
        "summary": " ".join(line.strip() for line in text.splitlines()[:4] if line.strip())[:400],
        "rules": rules,
        "offer_highlights": offers[:6],
        "extraction_method": "Offline parser",
    }


def extract_policy_from_file(
    filename: str,
    data: bytes,
    use_gemini: bool = True,
) -> dict[str, Any]:
    """Extract policy text, eligibility criteria, and offers from an uploaded policy document."""
    text = extract_text(data, filename)
    if not text.strip():
        raise ValueError("No readable text could be extracted from the uploaded policy document.")

    if use_gemini:
        try:
            from core.llm import LLMClient
            llm = LLMClient()
            if llm.is_live:
                raw_json = llm.generate(
                    f"{POLICY_EXTRACTION_PROMPT}\n\nPOLICY DOCUMENT ({filename}):\n{text[:80000]}"
                )
                parsed = clean_json_response(raw_json)
                merged_rules = dict(_DEFAULT_RULES)
                for k, v in (parsed.get("rules") or {}).items():
                    if v not in (None, "", []):
                        merged_rules[k] = v
                return {
                    "bank_name": parsed.get("bank_name") or "Bank Policy",
                    "product_name": parsed.get("product_name") or Path(filename).stem,
                    "summary": parsed.get("summary") or "",
                    "rules": merged_rules,
                    "offer_highlights": list(parsed.get("offer_highlights") or []),
                    "raw_text": text,
                    "extraction_method": "Gemini",
                }
        except Exception:
            pass

    fallback = parse_policy_text_fallback(text, filename=filename)
    fallback["raw_text"] = text
    return fallback


def _migrate_legacy_policies_once(base_dir: Path | None = None) -> None:
    if base_dir is not None:
        return
    from core.config import DATA_DIR
    legacy_file = DATA_DIR / "policies" / "policies.json"
    if not legacy_file.is_file():
        return
    try:
        items = json.loads(legacy_file.read_text(encoding="utf-8"))
        if items:
            _write_policies(items, base_dir=None)
        legacy_file.unlink()
    except Exception:
        pass


def list_policies(include_archived: bool = False, base_dir: Path | None = None) -> list[dict[str, Any]]:
    _migrate_legacy_policies_once(base_dir)
    res = get_records(COLLECTION_LOAN_POLICIES, include=["documents"], base_dir=base_dir)
    items = []
    for doc_txt in res.get("documents") or []:
        if not doc_txt:
            continue
        try:
            items.append(json.loads(doc_txt))
        except Exception:
            continue
    if not include_archived:
        items = [p for p in items if p.get("status") == "ACTIVE"]
    items.sort(key=lambda p: p.get("created_at_utc", ""), reverse=True)
    return items


def _write_policies(items: list[dict[str, Any]], base_dir: Path | None = None) -> None:
    if not items:
        return
    ids = [str(p["policy_id"]) for p in items]
    docs = [json.dumps(p, ensure_ascii=False, default=str) for p in items]
    embed_srcs = [
        f"{p.get('bank_name', '')} {p.get('product_name', '')} {p.get('summary', '')} "
        f"{' '.join(p.get('offer_highlights') or [])}"
        for p in items
    ]
    metas = [
        {
            "policy_id": str(p.get("policy_id", "")),
            "bank_name": str(p.get("bank_name", "")),
            "product_name": str(p.get("product_name", "")),
            "version": int(p.get("version", 1)),
            "status": str(p.get("status", "ACTIVE")),
            "created_at_utc": str(p.get("created_at_utc", "")),
        }
        for p in items
    ]
    upsert_records(
        COLLECTION_LOAN_POLICIES,
        ids=ids,
        documents=docs,
        metadatas=metas,
        texts_to_embed=embed_srcs,
        prefer_gemini=False,
        base_dir=base_dir,
    )


def save_policy(
    bank_name: str,
    product_name: str,
    filename: str,
    rules: dict[str, Any],
    offer_highlights: list[str] | None = None,
    summary: str = "",
    uploaded_by: str = "Loan Officer",
    raw_bytes: bytes | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Save a new active policy version in ChromaDB (superseding earlier versions of the same bank+product)."""
    all_policies = list_policies(include_archived=True, base_dir=base_dir)

    matching_versions = [
        p.get("version", 1)
        for p in all_policies
        if p.get("bank_name", "").strip().lower() == bank_name.strip().lower()
        and p.get("product_name", "").strip().lower() == product_name.strip().lower()
    ]
    next_version = (max(matching_versions) + 1) if matching_versions else 1

    for p in all_policies:
        if (
            p.get("status") == "ACTIVE"
            and p.get("bank_name", "").strip().lower() == bank_name.strip().lower()
            and p.get("product_name", "").strip().lower() == product_name.strip().lower()
        ):
            p["status"] = "SUPERSEDED"

    policy_id = f"POL-{uuid.uuid4().hex[:8].upper()}"
    record = PolicyRecord(
        policy_id=policy_id,
        bank_name=bank_name.strip() or "Bank Policy",
        product_name=product_name.strip() or "Personal Loan",
        version=next_version,
        status="ACTIVE",
        filename=filename,
        uploaded_by=uploaded_by,
        created_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        summary=summary,
        rules=rules,
        offer_highlights=offer_highlights or [],
    ).to_dict()

    all_policies.append(record)
    _write_policies(all_policies, base_dir=base_dir)
    return record


def get_policy(policy_id: str, base_dir: Path | None = None) -> dict[str, Any] | None:
    if not policy_id:
        return None
    res = get_records(COLLECTION_LOAN_POLICIES, ids=[policy_id], include=["documents"], base_dir=base_dir)
    docs = res.get("documents") or []
    if docs and docs[0]:
        return json.loads(docs[0])
    for p in list_policies(include_archived=True, base_dir=base_dir):
        if p.get("policy_id") == policy_id:
            return p
    return None


def archive_policy(policy_id: str, base_dir: Path | None = None) -> bool:
    all_policies = list_policies(include_archived=True, base_dir=base_dir)
    updated = False
    for p in all_policies:
        if p.get("policy_id") == policy_id:
            p["status"] = "ARCHIVED"
            updated = True
    if updated:
        _write_policies(all_policies, base_dir=base_dir)
    return updated


def search_policies(
    query: str,
    top_k: int = 5,
    include_archived: bool = False,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Semantically search indexed bank loan policies in ChromaDB."""
    _migrate_legacy_policies_once(base_dir)
    where = None if include_archived else {"status": "ACTIVE"}
    hits = query_semantic(
        COLLECTION_LOAN_POLICIES,
        query_text=query,
        top_k=top_k,
        where=where,
        base_dir=base_dir,
    )
    results = []
    for h in hits:
        try:
            pol = json.loads(h["text"])
            pol["similarity"] = h["similarity"]
            results.append(pol)
        except Exception:
            continue
    return results
