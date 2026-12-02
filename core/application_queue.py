"""ChromaDB-backed loan application verification queue shared across applicant and officer workflows."""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
import uuid

from core.vector_db import (
    COLLECTION_LOAN_APPLICATIONS,
    get_records,
    query_semantic,
    upsert_records,
)

QUEUE_STATUSES = (
    "PENDING_VERIFICATION",
    "RETURNED_FOR_REPROCESSING",
    "APPROVED",
    "REJECTED",
)


def _migrate_legacy_queue_once(base_dir: Path | None = None) -> None:
    if base_dir is not None:
        return
    from core.config import DATA_DIR
    legacy_file = DATA_DIR / "loan_queue" / "applications.json"
    if not legacy_file.is_file():
        return
    try:
        items = json.loads(legacy_file.read_text(encoding="utf-8"))
        if items:
            _write_applications(items, base_dir=None)
        legacy_file.unlink()
    except Exception:
        pass


def list_applications(
    status: str | None = None,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Return queued loan applications from ChromaDB, newest updated first."""
    _migrate_legacy_queue_once(base_dir)
    where = {"status": status} if (status and status != "ALL") else None
    res = get_records(COLLECTION_LOAN_APPLICATIONS, where=where, include=["documents"], base_dir=base_dir)
    items: list[dict[str, Any]] = []
    for doc_txt in res.get("documents") or []:
        if not doc_txt:
            continue
        try:
            items.append(json.loads(doc_txt))
        except Exception:
            continue
    items.sort(key=lambda item: item.get("updated_at_utc", ""), reverse=True)
    return items


def _application_embed_text(item: dict[str, Any]) -> str:
    rep = item.get("report") or {}
    elig = rep.get("eligibility") or {}
    pol = item.get("policy_info") or {}
    issues = " ".join(i.get("message", "") for i in rep.get("mismatch_issues", []))
    return (
        f"{item.get('application_id', '')} {item.get('applicant_name', '')} "
        f"{item.get('status', '')} {pol.get('bank_name', '')} {pol.get('product_name', '')} "
        f"eligibility={elig.get('status', '')} {item.get('officer_comment', '')} {issues}"
    )


def _write_applications(items: list[dict[str, Any]], base_dir: Path | None = None) -> None:
    if not items:
        return
    ids = [str(item["application_id"]) for item in items]
    docs = [json.dumps(item, ensure_ascii=False, default=str) for item in items]
    embed_srcs = [_application_embed_text(item) for item in items]
    metas = [
        {
            "application_id": str(item.get("application_id", "")),
            "applicant_name": str(item.get("applicant_name", "")),
            "status": str(item.get("status", "PENDING_VERIFICATION")),
            "updated_at_utc": str(item.get("updated_at_utc", "")),
            "submission_count": int(item.get("submission_count", 1)),
        }
        for item in items
    ]
    upsert_records(
        COLLECTION_LOAN_APPLICATIONS,
        ids=ids,
        documents=docs,
        metadatas=metas,
        texts_to_embed=embed_srcs,
        prefer_gemini=False,
        base_dir=base_dir,
    )


def get_application(application_id: str, base_dir: Path | None = None) -> dict[str, Any] | None:
    _migrate_legacy_queue_once(base_dir)
    if not application_id:
        return None
    res = get_records(COLLECTION_LOAN_APPLICATIONS, ids=[application_id], include=["documents"], base_dir=base_dir)
    docs = res.get("documents") or []
    if docs and docs[0]:
        return json.loads(docs[0])
    return None


def _extract_applicant_name(report: dict[str, Any]) -> str:
    for doc in report.get("documents", []):
        name = (doc.get("fields") or {}).get("name")
        if name:
            return str(name)
    return "Unknown Applicant"


def _derive_requested_terms(report: dict[str, Any]) -> dict[str, Any]:
    elig = report.get("eligibility") or {}
    terms: dict[str, Any] = {}
    if elig.get("requested_loan_amount_inr") is not None:
        terms["loan_amount_inr"] = elig.get("requested_loan_amount_inr")
    if elig.get("requested_tenure_months") is not None:
        terms["tenure_months"] = elig.get("requested_tenure_months")
    if elig.get("annual_interest_rate_percent") is not None:
        terms["interest_rate_percent"] = elig.get("annual_interest_rate_percent")
    if elig.get("processing_fee_percent") is not None:
        terms["processing_fee_percent"] = elig.get("processing_fee_percent")
    if elig.get("estimated_processing_fee_inr") is not None:
        terms["processing_fee_inr"] = elig.get("estimated_processing_fee_inr")
    if elig.get("proposed_emi_inr") is not None:
        terms["monthly_emi_inr"] = elig.get("proposed_emi_inr")
    if elig.get("total_interest_inr") is not None:
        terms["total_interest_inr"] = elig.get("total_interest_inr")
    if elig.get("total_payment_inr") is not None:
        terms["total_payment_inr"] = elig.get("total_payment_inr")
    return terms


def submit_application(
    report: dict[str, Any],
    policy_info: dict[str, Any] | None = None,
    applicant_note: str = "",
    application_id: str | None = None,
    requested_terms: dict[str, Any] | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Submit a new application or resubmit a returned application into the ChromaDB verification queue."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    applicant_name = _extract_applicant_name(report)
    effective_requested = requested_terms or _derive_requested_terms(report)

    if application_id:
        existing = get_application(application_id, base_dir=base_dir)
        if existing is not None:
            existing["status"] = "PENDING_VERIFICATION"
            existing["applicant_name"] = applicant_name
            existing["report"] = report
            existing["policy_info"] = policy_info or existing.get("policy_info") or {}
            existing["requested_terms"] = effective_requested
            existing["officer_comment"] = ""
            existing["updated_at_utc"] = now
            existing["submission_count"] = int(existing.get("submission_count", 1)) + 1
            existing.setdefault("history", []).append({
                "timestamp_utc": now,
                "actor": "Applicant",
                "action": "RESUBMITTED",
                "comment": applicant_note or "Resubmitted documents for verification.",
                "requested_terms": effective_requested,
            })
            _write_applications([existing], base_dir=base_dir)
            return existing

    new_id = f"LN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    record = {
        "application_id": new_id,
        "applicant_name": applicant_name,
        "status": "PENDING_VERIFICATION",
        "policy_info": policy_info or {},
        "report": report,
        "requested_terms": effective_requested,
        "proposed_terms": None,
        "officer_comment": "",
        "reviewed_by": "",
        "submission_count": 1,
        "created_at_utc": now,
        "updated_at_utc": now,
        "history": [
            {
                "timestamp_utc": now,
                "actor": "Applicant",
                "action": "SUBMITTED",
                "comment": applicant_note or "Initial multi-document submission.",
                "requested_terms": effective_requested,
            }
        ],
    }
    _write_applications([record], base_dir=base_dir)
    return record


def update_application_decision(
    application_id: str,
    new_status: str,
    officer_comment: str = "",
    reviewed_by: str = "Loan Officer",
    updated_report: dict[str, Any] | None = None,
    proposed_terms: dict[str, Any] | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Record a Loan Officer decision (RETURNED_FOR_REPROCESSING, APPROVED, REJECTED) or report update."""
    if new_status not in QUEUE_STATUSES:
        raise ValueError(f"Unsupported application status: {new_status}")

    item = get_application(application_id, base_dir=base_dir)
    if item is None:
        raise KeyError(f"Application not found: {application_id}")

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if updated_report is not None:
        item["report"] = updated_report
        item["applicant_name"] = _extract_applicant_name(updated_report)
    if proposed_terms is not None:
        item["proposed_terms"] = proposed_terms
    item["status"] = new_status
    item["officer_comment"] = officer_comment.strip()
    item["reviewed_by"] = reviewed_by
    item["updated_at_utc"] = now
    history_entry: dict[str, Any] = {
        "timestamp_utc": now,
        "actor": reviewed_by,
        "action": new_status,
        "comment": officer_comment.strip(),
    }
    if proposed_terms is not None:
        history_entry["proposed_terms"] = proposed_terms
    item.setdefault("history", []).append(history_entry)
    _write_applications([item], base_dir=base_dir)
    return item


def search_applications(
    query: str,
    status: str = "ALL",
    top_k: int = 10,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Semantically search loan applications in ChromaDB."""
    _migrate_legacy_queue_once(base_dir)
    where = {"status": status} if (status and status != "ALL") else None
    hits = query_semantic(
        COLLECTION_LOAN_APPLICATIONS,
        query_text=query,
        top_k=top_k,
        where=where,
        base_dir=base_dir,
    )
    results = []
    for h in hits:
        try:
            app_obj = json.loads(h["text"])
            app_obj["similarity"] = h["similarity"]
            results.append(app_obj)
        except Exception:
            continue
    return results
