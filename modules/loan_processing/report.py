from typing import Any, Callable

from core.audit import AuditLogger
from core.privacy import mask_dict_fields
from core.reporting import build_pdf_report, report_to_json

from .eligibility import assess_eligibility, load_rules
from .extractor import process_uploaded_file
from .integrations import run_banking_checks
from .models import ExtractedDocument
from .validators import (
    check_document_completeness,
    compare_documents,
    validate_document_fields,
)


def _merge_fields_by_priority(documents, preferred_types: tuple[str, ...]) -> dict[str, Any]:
    """Merge non-empty fields, prioritizing preferred document types first."""
    merged: dict[str, Any] = {}
    ordered = sorted(
        documents,
        key=lambda d: (0 if d.document_type in preferred_types else 1),
    )
    for doc in ordered:
        for key, value in (doc.fields or {}).items():
            if key not in merged and value not in (None, ""):
                merged[key] = value
    return merged


def build_assessment(
    documents,
    issues,
    missing_documents,
    eligibility,
    banking_checks: dict[str, Any] | None = None,
    audit_trail: list[dict[str, Any]] | None = None,
):
    eligibility_needs_review = eligibility.get("status") in {
        "INSUFFICIENT_DATA",
        "INVALID_INPUT",
        "OUTSIDE_CONFIGURED_LIMITS",
    }
    return {
        "documents": [d.to_dict() for d in documents],
        "mismatch_issues": [i.to_dict() for i in issues],
        "missing_documents": missing_documents,
        "eligibility": eligibility,
        "banking_checks": banking_checks or {},
        "audit_trail": audit_trail or [],
        "overall_status": (
            "REVIEW_REQUIRED" if issues or missing_documents or eligibility_needs_review
            else "ASSESSMENT_REQUIRES_HUMAN_REVIEW"
        ),
        "notice": (
            "This report is decision support only. It does not authenticate documents "
            "or approve/reject a loan. Verify source documents and apply approved lender policy."
        ),
    }


def _coerce_extracted_doc(item: ExtractedDocument | dict[str, Any]) -> ExtractedDocument:
    if isinstance(item, ExtractedDocument):
        return item
    return ExtractedDocument(
        filename=item["filename"],
        document_type=item["document_type"],
        fields=dict(item.get("fields") or {}),
        extraction_method=item.get("extraction_method", "Manual/Edited"),
        warnings=list(item.get("warnings") or []),
    )


def _upsert_online_loan_application_doc(
    doc_objects: list[ExtractedDocument],
    loan_terms_override: dict[str, Any] | None,
) -> list[ExtractedDocument]:
    """Treat submitted loan amount, rate, and tenure as a LOAN_APPLICATION when no file was uploaded."""
    if not loan_terms_override:
        return doc_objects

    req_amt = loan_terms_override.get("requested_loan_amount")
    req_ten = loan_terms_override.get("requested_tenure_months")
    if req_amt is None or req_ten is None:
        return doc_objects

    app_fields_payload = {
        "requested_loan_amount": float(req_amt),
        "requested_tenure_months": int(req_ten),
    }

    updated: list[ExtractedDocument] = []
    has_loan_app = False
    for doc in doc_objects:
        if doc.document_type == "LOAN_APPLICATION":
            has_loan_app = True
            if doc.filename == "Online Loan Application Form":
                merged_fields = {**(doc.fields or {}), **app_fields_payload}
                updated.append(
                    ExtractedDocument(
                        filename=doc.filename,
                        document_type=doc.document_type,
                        fields=merged_fields,
                        extraction_method=doc.extraction_method,
                        warnings=list(doc.warnings or []),
                    )
                )
            else:
                updated.append(doc)
        else:
            updated.append(doc)

    if not has_loan_app:
        updated.append(
            ExtractedDocument(
                filename="Online Loan Application Form",
                document_type="LOAN_APPLICATION",
                fields=app_fields_payload,
                extraction_method="Online Application Form",
                warnings=[],
            )
        )
    return updated


def re_evaluate_loan_assessment(
    documents,
    rules: dict | None = None,
    run_banking_api_checks: bool = True,
    actor_role: str = "Underwriter",
    audit_logger: AuditLogger | None = None,
    loan_terms_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Re-run validation, banking API checks, and eligibility after extraction or interactive edits."""
    loaded_rules = dict(rules or load_rules())
    if loan_terms_override:
        if loan_terms_override.get("annual_interest_rate_percent") is not None:
            loaded_rules["default_annual_interest_rate_percent"] = float(
                loan_terms_override["annual_interest_rate_percent"]
            )
        if loan_terms_override.get("processing_fee_percent") is not None:
            loaded_rules["processing_fee_percent"] = float(
                loan_terms_override["processing_fee_percent"]
            )

    required_types = loaded_rules.get(
        "required_document_types",
        ["PAN", "AADHAAR", "SALARY_SLIP", "LOAN_APPLICATION"],
    )
    doc_objects = _upsert_online_loan_application_doc(
        [_coerce_extracted_doc(d) for d in documents],
        loan_terms_override,
    )

    issues = compare_documents(doc_objects) + validate_document_fields(doc_objects)
    missing_documents = check_document_completeness(doc_objects, required_types)

    merged_all = _merge_fields_by_priority(doc_objects, ("LOAN_APPLICATION", "PAN", "AADHAAR", "SALARY_SLIP"))
    application_fields = _merge_fields_by_priority(doc_objects, ("LOAN_APPLICATION",))
    if loan_terms_override:
        if loan_terms_override.get("requested_loan_amount") is not None:
            application_fields["requested_loan_amount"] = float(loan_terms_override["requested_loan_amount"])
        if loan_terms_override.get("requested_tenure_months") is not None:
            application_fields["requested_tenure_months"] = int(loan_terms_override["requested_tenure_months"])
    salary_fields = _merge_fields_by_priority(doc_objects, ("SALARY_SLIP",))

    banking_checks: dict[str, Any] = {}
    credit_score = None
    if run_banking_api_checks:
        banking_checks, api_issues = run_banking_checks(
            merged_all,
            minimum_credit_score=int(loaded_rules.get("minimum_credit_score", 650)),
        )
        issues.extend(api_issues)
        credit_score = banking_checks.get("credit_bureau", {}).get("credit_score")
        if audit_logger is not None:
            audit_logger.record(
                action="BANKING_API_CHECKS",
                actor_role=actor_role,
                target=f"{len(doc_objects)} document(s)",
                status="COMPLETED",
                details={
                    "identity_status": banking_checks["identity_verification"]["status"],
                    "credit_score": credit_score,
                },
            )

    eligibility = assess_eligibility(
        application_fields,
        salary_fields,
        loaded_rules,
        credit_score=credit_score,
        applicant_dob=merged_all.get("date_of_birth"),
    )
    if audit_logger is not None:
        audit_logger.record(
            action="VALIDATION_COMPLETED",
            actor_role=actor_role,
            target=f"{len(doc_objects)} document(s)",
            status=eligibility.get("status", "UNKNOWN"),
            details={
                "issue_count": len(issues),
                "missing_documents": missing_documents,
            },
        )

    return build_assessment(
        doc_objects,
        issues,
        missing_documents,
        eligibility,
        banking_checks=banking_checks,
        audit_trail=audit_logger.to_dicts() if audit_logger is not None else [],
    )


def _extract_uploaded_documents(
    uploaded_files,
    use_gemini: bool,
    actor_role: str,
    audit_logger: AuditLogger,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> list[ExtractedDocument]:
    documents: list[ExtractedDocument] = []
    total = len(uploaded_files)
    for idx, uploaded_file in enumerate(uploaded_files, start=1):
        if progress_callback:
            progress_callback(idx - 1, total, f"Extracting {uploaded_file.name} ({idx}/{total})...")
        doc = process_uploaded_file(uploaded_file, use_gemini=use_gemini)
        documents.append(doc)
        audit_logger.record(
            action="DOCUMENT_EXTRACTED",
            actor_role=actor_role,
            target=uploaded_file.name,
            status=doc.document_type,
            details={"method": doc.extraction_method, "warnings": len(doc.warnings)},
        )
        if progress_callback:
            progress_callback(idx, total, f"Processed {uploaded_file.name} ({idx}/{total})")
    return documents


def process_and_validate_loan_documents(
    uploaded_files,
    use_gemini: bool = True,
    rules: dict | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
    run_banking_api_checks: bool = True,
    actor_role: str = "Loan Officer",
    audit_logger: AuditLogger | None = None,
    loan_terms_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Process multiple uploaded loan documents and return a full validation assessment."""
    if not uploaded_files:
        raise ValueError("Please upload at least one loan document.")

    logger = audit_logger or AuditLogger(module="loan_processing")
    documents = _extract_uploaded_documents(
        uploaded_files,
        use_gemini=use_gemini,
        actor_role=actor_role,
        audit_logger=logger,
        progress_callback=progress_callback,
    )

    return re_evaluate_loan_assessment(
        documents=documents,
        rules=rules,
        run_banking_api_checks=run_banking_api_checks,
        actor_role=actor_role,
        audit_logger=logger,
        loan_terms_override=loan_terms_override,
    )


def _merge_resubmitted_documents(
    prior_documents: list[dict[str, Any] | ExtractedDocument],
    new_documents: list[ExtractedDocument],
) -> list[ExtractedDocument]:
    """Merge newly uploaded docs into prior docs, replacing by filename or unique document_type."""
    merged = [_coerce_extracted_doc(d) for d in prior_documents]
    for new_doc in new_documents:
        replaced = False
        for i, existing in enumerate(merged):
            if existing.filename == new_doc.filename:
                merged[i] = new_doc
                replaced = True
                break
        if not replaced and new_doc.document_type != "UNKNOWN":
            type_indices = [
                i for i, existing in enumerate(merged)
                if existing.document_type == new_doc.document_type
            ]
            if len(type_indices) == 1:
                merged[type_indices[0]] = new_doc
                replaced = True
        if not replaced:
            merged.append(new_doc)
    return merged


def resubmit_loan_documents(
    prior_report: dict[str, Any],
    uploaded_files=None,
    applicant_note: str = "",
    use_gemini: bool = True,
    rules: dict | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
    run_banking_api_checks: bool = True,
    actor_role: str = "Applicant",
    audit_logger: AuditLogger | None = None,
    loan_terms_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resubmit an application with optional new/updated files and re-validate the entire document set."""
    logger = audit_logger or AuditLogger(module="loan_processing")
    prior_docs = prior_report.get("documents", [])

    if uploaded_files:
        new_docs = _extract_uploaded_documents(
            uploaded_files,
            use_gemini=use_gemini,
            actor_role=actor_role,
            audit_logger=logger,
            progress_callback=progress_callback,
        )
        merged_docs = _merge_resubmitted_documents(prior_docs, new_docs)
    else:
        merged_docs = [_coerce_extracted_doc(d) for d in prior_docs]

    if applicant_note.strip():
        logger.record(
            action="APPLICANT_COMMENT_RESUBMISSION",
            actor_role=actor_role,
            target=f"{len(merged_docs)} document(s)",
            status="PENDING_VERIFICATION",
            details={"comment": applicant_note.strip()},
        )

    re_evaluated = re_evaluate_loan_assessment(
        documents=merged_docs,
        rules=rules,
        run_banking_api_checks=run_banking_api_checks,
        actor_role=actor_role,
        audit_logger=logger,
        loan_terms_override=loan_terms_override,
    )
    re_evaluated["audit_trail"] = list(prior_report.get("audit_trail", [])) + re_evaluated.get("audit_trail", [])
    return re_evaluated


def report_json(report: dict[str, Any], mask_pii: bool = False) -> str:
    if not mask_pii:
        return report_to_json(report)
    sanitized = dict(report)
    sanitized["documents"] = [
        {**doc, "fields": mask_dict_fields(doc.get("fields") or {})}
        for doc in report.get("documents", [])
    ]
    return report_to_json(sanitized)


def loan_report_pdf(report: dict[str, Any], mask_pii: bool = False) -> bytes:
    """Export the loan validation assessment as a formatted PDF report."""
    elig = report.get("eligibility", {})
    banking = report.get("banking_checks", {})
    bureau = banking.get("credit_bureau", {})
    identity = banking.get("identity_verification", {})

    summary_items = [
        ("Overall Status", str(report.get("overall_status", ""))),
        ("Documents Processed", str(len(report.get("documents", [])))),
        ("Validation Issues", str(len(report.get("mismatch_issues", [])))),
        ("Missing Documents", ", ".join(report.get("missing_documents", [])) or "None"),
        ("Eligibility Status", str(elig.get("status", "UNKNOWN"))),
        ("FOIR (%)", f"{elig.get('foir_percent', 'N/A')}% (Max {elig.get('maximum_foir_percent', 'N/A')}%)"),
        ("Identity API Status", str(identity.get("status", "Not run"))),
        ("Credit Bureau Score", f"{bureau.get('credit_score', 'N/A')} ({bureau.get('risk_band', 'N/A')})"),
    ]

    doc_rows = []
    for doc in report.get("documents", []):
        fields = mask_dict_fields(doc.get("fields") or {}) if mask_pii else (doc.get("fields") or {})
        doc_rows.append([
            doc.get("filename"),
            doc.get("document_type"),
            doc.get("extraction_method"),
            fields.get("name"),
            fields.get("pan_number"),
            fields.get("net_monthly_salary"),
            fields.get("requested_loan_amount"),
        ])

    issue_rows = [
        [
            issue.get("field"),
            issue.get("status"),
            issue.get("severity"),
            issue.get("message"),
        ]
        for issue in report.get("mismatch_issues", [])
    ]

    return build_pdf_report(
        title="Loan Application Validation Report",
        subtitle="AI-Driven Loan Application Document Analyzer",
        summary_items=summary_items,
        tables=[
            ("Extracted Documents", ["Filename", "Type", "Method", "Name", "PAN", "Net Salary", "Req. Loan"], doc_rows),
            ("Discrepancies & Validation Issues", ["Field", "Status", "Severity", "Details"], issue_rows),
        ],
        notice=report.get("notice"),
    )
