from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
import uuid


QUEUE_STATUSES = (
    "PENDING_VERIFICATION",
    "RETURNED_FOR_REPROCESSING",
    "APPROVED",
    "REJECTED",
)


def _queue_file(base_dir: Path | None = None) -> Path:
    if base_dir is not None:
        base_dir.mkdir(parents=True, exist_ok=True)
        return base_dir / "applications.json"
    from core.config import DATA_DIR
    qdir = DATA_DIR / "loan_queue"
    qdir.mkdir(parents=True, exist_ok=True)
    return qdir / "applications.json"


def list_applications(
    status: str | None = None,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Return queued loan applications, newest updated first."""
    path = _queue_file(base_dir)
    if not path.is_file():
        return []
    items = json.loads(path.read_text(encoding="utf-8"))
    if status and status != "ALL":
        items = [item for item in items if item.get("status") == status]
    items.sort(key=lambda item: item.get("updated_at_utc", ""), reverse=True)
    return items


def _write_applications(items: list[dict[str, Any]], base_dir: Path | None = None) -> None:
    path = _queue_file(base_dir)
    path.write_text(json.dumps(items, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def get_application(application_id: str, base_dir: Path | None = None) -> dict[str, Any] | None:
    for item in list_applications(base_dir=base_dir):
        if item.get("application_id") == application_id:
            return item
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
    """Submit a new application or resubmit a returned application into the verification queue."""
    items = list_applications(base_dir=base_dir)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    applicant_name = _extract_applicant_name(report)
    effective_requested = requested_terms or _derive_requested_terms(report)

    if application_id:
        for item in items:
            if item.get("application_id") == application_id:
                item["status"] = "PENDING_VERIFICATION"
                item["applicant_name"] = applicant_name
                item["report"] = report
                item["policy_info"] = policy_info or item.get("policy_info") or {}
                item["requested_terms"] = effective_requested
                item["officer_comment"] = ""
                item["updated_at_utc"] = now
                item["submission_count"] = int(item.get("submission_count", 1)) + 1
                item.setdefault("history", []).append({
                    "timestamp_utc": now,
                    "actor": "Applicant",
                    "action": "RESUBMITTED",
                    "comment": applicant_note or "Resubmitted documents for verification.",
                    "requested_terms": effective_requested,
                })
                _write_applications(items, base_dir=base_dir)
                return item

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
    items.append(record)
    _write_applications(items, base_dir=base_dir)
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

    items = list_applications(base_dir=base_dir)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for item in items:
        if item.get("application_id") == application_id:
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
            _write_applications(items, base_dir=base_dir)
            return item

    raise KeyError(f"Application not found: {application_id}")
