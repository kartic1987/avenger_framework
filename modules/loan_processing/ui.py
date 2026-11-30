import hashlib
import json
from typing import Any, Callable

import pandas as pd
import streamlit as st

from core.application_queue import (
    list_applications,
    submit_application,
    update_application_decision,
)
from core.audit import AuditLogger
from core.policy_store import (
    archive_policy,
    extract_policy_from_file,
    get_policy,
    list_policies,
    save_policy,
)
from core.privacy import mask_dict_fields
from core.review_workflow_ui import (
    is_record_editable,
    render_queue_dashboard,
    render_review_decision_panel,
    render_status_banner,
)
from modules.loan_processing import (
    assess_proposed_terms,
    calculate_loan_quote,
    load_rules,
    loan_report_pdf,
    process_and_validate_loan_documents,
    re_evaluate_loan_assessment,
    report_json,
    resubmit_loan_documents,
    suggest_proposed_terms,
)
from modules.loan_processing.gemini_extractor import ALLOWED_TYPES


def _record_loan_audit(
    action: str,
    actor_role: str,
    target: str,
    status: str,
    details: dict[str, Any] | None = None,
) -> None:
    AuditLogger(module="loan_processing").record(
        action=action,
        actor_role=actor_role,
        target=target,
        status=status,
        details=details or {},
    )


def _resolve_requested_terms_for_record(app_item: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    existing = app_item.get("requested_terms")
    if isinstance(existing, dict) and existing.get("loan_amount_inr") is not None:
        return existing
    elig = (app_item.get("report") or {}).get("eligibility") or {}
    amt = elig.get("requested_loan_amount_inr")
    ten = elig.get("requested_tenure_months") or rules.get("maximum_tenure_months") or 36
    rate = elig.get("annual_interest_rate_percent") or rules.get("default_annual_interest_rate_percent") or 11.5
    fee = elig.get("processing_fee_percent") if elig.get("processing_fee_percent") is not None else (rules.get("processing_fee_percent") or 0.0)
    if amt is None:
        return {}
    return calculate_loan_quote(float(amt), int(ten), float(rate), float(fee))


def _render_quote_breakdown_cards(quote: dict[str, Any], caption: str = "") -> None:
    if not quote or quote.get("loan_amount_inr") is None:
        return
    q1, q2, q3, q4 = st.columns(4)
    q1.metric("Monthly EMI (INR)", f"{float(quote.get('monthly_emi_inr', 0)):,.2f}")
    q2.metric(
        "Processing Fee (INR)",
        f"{float(quote.get('processing_fee_inr', 0)):,.2f}",
        f"{float(quote.get('processing_fee_percent', 0)):.2f}% fee",
    )
    q3.metric("Interest Rate (% p.a.)", f"{float(quote.get('interest_rate_percent', 0)):.2f}%")
    q4.metric("Total Interest (INR)", f"{float(quote.get('total_interest_inr', 0)):,.2f}")

    q5, q6, q7, _ = st.columns(4)
    q5.metric("Loan Amount (INR)", f"{float(quote.get('loan_amount_inr', 0)):,.0f}")
    q6.metric("Tenure (Months)", f"{int(quote.get('tenure_months', 0))}")
    q7.metric("Total Payable (INR)", f"{float(quote.get('total_payment_inr', 0)):,.2f}")
    if caption:
        st.caption(caption)


def _render_requested_vs_proposed_table(
    requested: dict[str, Any],
    proposed: dict[str, Any] | None,
) -> None:
    if not requested and not proposed:
        return

    def _fmt_inr(d: dict[str, Any] | None, key: str) -> str:
        if not d or d.get(key) is None:
            return "—"
        return f"INR {float(d[key]):,.2f}"

    def _fmt_val(d: dict[str, Any] | None, key: str, suffix: str = "") -> str:
        if not d or d.get(key) is None:
            return "—"
        return f"{d[key]}{suffix}"

    spec_rows = [
        ("Loan Amount", "loan_amount_inr", lambda d: _fmt_inr(d, "loan_amount_inr"), 0.01),
        ("Tenure", "tenure_months", lambda d: _fmt_val(d, "tenure_months", " months"), 0.0),
        ("Interest Rate (% p.a.)", "interest_rate_percent", lambda d: _fmt_val(d, "interest_rate_percent", "%"), 0.001),
        ("Monthly EMI", "monthly_emi_inr", lambda d: _fmt_inr(d, "monthly_emi_inr"), 0.01),
        ("Processing Fee", "processing_fee_inr", lambda d: _fmt_inr(d, "processing_fee_inr"), 0.01),
        ("Total Interest", "total_interest_inr", lambda d: _fmt_inr(d, "total_interest_inr"), 0.01),
        ("Total Payable", "total_payment_inr", lambda d: _fmt_inr(d, "total_payment_inr"), 0.01),
    ]
    if (requested and requested.get("foir_percent") is not None) or (proposed and proposed.get("foir_percent") is not None):
        spec_rows.append(("FOIR (%)", "foir_percent", lambda d: _fmt_val(d, "foir_percent", "%"), 0.01))

    rows = []
    for label, key, fmt_fn, tol in spec_rows:
        req_raw = requested.get(key) if requested else None
        prop_raw = proposed.get(key) if proposed else None
        if prop_raw is None or req_raw is None:
            match_label = "Pending" if prop_raw is None else "Proposed"
        elif abs(float(req_raw) - float(prop_raw)) <= tol:
            match_label = "Same"
        else:
            match_label = "Adjusted"
        rows.append({
            "Term": label,
            "Applicant Requested": fmt_fn(requested),
            "Loan Officer Proposed": fmt_fn(proposed),
            "Status": match_label,
        })

    df = pd.DataFrame(rows)

    def _style_comparison_row(row: pd.Series) -> list[str]:
        status_val = row["Status"]
        if status_val == "Same":
            cell_css = "background-color: #dcfce7; color: #166534; font-weight: 600;"
        elif status_val == "Adjusted":
            cell_css = "background-color: #fef3c7; color: #92400e; font-weight: 600;"
        else:
            cell_css = ""
        return ["", "", cell_css, cell_css]

    styled_df = df.style.apply(_style_comparison_row, axis=1)
    st.dataframe(
        styled_df,
        hide_index=True,
        alt="Comparison of applicant requested loan terms versus loan officer proposed terms with same or adjusted highlights",
    )


def _effective_missing_documents(app_item: dict[str, Any]) -> list[str]:
    rep = app_item.get("report", {})
    missing = list(rep.get("missing_documents", []))
    req = app_item.get("requested_terms") or {}
    if (
        "LOAN_APPLICATION" in missing
        and req.get("loan_amount_inr") is not None
        and req.get("tenure_months") is not None
    ):
        missing = [doc_type for doc_type in missing if doc_type != "LOAN_APPLICATION"]
    return missing


def _queue_row(app_item: dict[str, Any]) -> dict[str, Any]:
    rep = app_item.get("report", {})
    elig = rep.get("eligibility", {})
    req = app_item.get("requested_terms") or {}
    prop = app_item.get("proposed_terms") or {}
    bureau = (rep.get("banking_checks") or {}).get("credit_bureau", {})
    pol = app_item.get("policy_info") or {}
    req_amt = req.get("loan_amount_inr", elig.get("requested_loan_amount_inr"))
    req_ten = req.get("tenure_months", elig.get("requested_tenure_months"))
    prop_summary = (
        f"INR {float(prop['loan_amount_inr']):,.0f} @ {float(prop.get('interest_rate_percent', 0)):.2f}% / {int(prop.get('tenure_months', 0))}m"
        if prop and prop.get("loan_amount_inr") is not None
        else "—"
    )
    elig_raw = str(elig.get("status", "UNKNOWN"))
    if elig_raw == "OUTSIDE_CONFIGURED_LIMITS" and prop and prop.get("eligibility_status") == "WITHIN_CONFIGURED_LIMITS":
        elig_text = "Within Limits (Adjusted)"
    else:
        elig_text = elig_raw.replace("_", " ").title()
    return {
        "Application ID": app_item.get("application_id"),
        "Applicant": app_item.get("applicant_name"),
        "Status": [],
        "Policy": f"{pol.get('bank_name', 'Default')} - {pol.get('product_name', '')}".strip(" -"),
        "Requested (INR)": f"{float(req_amt):,.0f}" if req_amt is not None else "N/A",
        "Req Tenure (Mo)": int(req_ten) if req_ten is not None else None,
        "Proposed Offer": prop_summary,
        "Submissions": app_item.get("submission_count", 1),
        "Issues": len(rep.get("mismatch_issues", [])),
        "Missing Docs": len(_effective_missing_documents(app_item)),
        "Credit Score": bureau.get("credit_score"),
        "Eligibility": elig_text,
        "Updated (UTC)": app_item.get("updated_at_utc"),
    }


def _resolve_active_policy_for_applicant() -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    active_policies = list_policies(include_archived=False)
    if not active_policies:
        rules = load_rules()
        policy_info = {
            "policy_id": "DEFAULT",
            "bank_name": "Standard Bank Policy",
            "product_name": "Personal Loan",
            "version": 1,
            "offer_highlights": [],
        }
        display_policies = [{"bank_name": "Standard Bank Policy", "product_name": "Personal Loan", "rules": rules, "offer_highlights": []}]
        return rules, policy_info, display_policies

    pol_obj = active_policies[0]
    policy_info = {
        "policy_id": pol_obj["policy_id"],
        "bank_name": pol_obj["bank_name"],
        "product_name": pol_obj["product_name"],
        "version": pol_obj["version"],
        "offer_highlights": pol_obj.get("offer_highlights", []),
    }
    return pol_obj["rules"], policy_info, active_policies


def _resolve_application_rules(app_item: dict[str, Any]) -> dict[str, Any]:
    pol_info = app_item.get("policy_info") or {}
    pid = pol_info.get("policy_id")
    if pid and pid != "DEFAULT":
        found = get_policy(pid)
        if found and found.get("rules"):
            return found["rules"]
    return load_rules()


def _render_policy_upload_page() -> None:
    st.subheader("Upload Bank Loan Policy & Offer Document")
    st.info(
        "Applied Role: **Loan Officer** — Upload bank loan policy documents (SBI, HDFC, ICICI, etc.) "
        "containing eligibility criteria, interest rates, processing fees, required documents, and promotional offers."
    )

    policy_file = st.file_uploader(
        "Upload bank policy document",
        type=["pdf", "docx", "txt", "md"],
        key="policy_file_uploader",
    )

    if policy_file:
        policy_bytes = policy_file.getvalue()
        policy_sig = f"{policy_file.name}:{len(policy_bytes)}:{hashlib.sha256(policy_bytes).hexdigest()}"
        if st.button("Extract Policy Criteria & Offers", type="primary", key="policy_parse_btn"):
            try:
                with st.spinner("Extracting eligibility criteria and loan offers..."):
                    parsed = extract_policy_from_file(
                        policy_file.name,
                        policy_bytes,
                        use_gemini=True,
                    )
                st.session_state["parsed_policy_draft"] = {
                    "sig": policy_sig,
                    "filename": policy_file.name,
                    "raw_bytes": policy_bytes,
                    "parsed": parsed,
                }
                _record_loan_audit(
                    action="POLICY_PARSED",
                    actor_role="Loan Officer",
                    target=policy_file.name,
                    status="SUCCESS",
                    details={"method": parsed.get("extraction_method")},
                )
            except Exception as exc:
                st.error(f"Could not extract policy document: {exc}")

        draft = st.session_state.get("parsed_policy_draft")
        if draft and draft.get("sig") == policy_sig:
            parsed = draft["parsed"]
            p_rules = parsed.get("rules", {})
            st.caption("Review & confirm policy criteria before activating.")

            with st.form("policy_confirm_form"):
                col_a, col_b = st.columns(2)
                bank_name = col_a.text_input("Bank / Lender Name", value=str(parsed.get("bank_name") or ""))
                product_name = col_b.text_input("Loan Product / Scheme", value=str(parsed.get("product_name") or ""))
                summary_txt = st.text_area("Policy Summary", value=str(parsed.get("summary") or ""), height=80)

                r1, r2, r3, r4 = st.columns(4)
                min_income = r1.number_input("Min Net Monthly Income (INR)", min_value=0.0, value=float(p_rules.get("minimum_net_monthly_income") or 25000))
                max_foir = r2.number_input("Max FOIR (%)", min_value=1.0, max_value=95.0, value=float(p_rules.get("maximum_foir_percent") or 50))
                min_score = r3.number_input("Min Credit Score", min_value=300, max_value=900, value=int(p_rules.get("minimum_credit_score") or 650))
                interest_rate = r4.number_input("Interest Rate (% p.a.)", min_value=0.0, value=float(p_rules.get("default_annual_interest_rate_percent") or 11.5))

                r5, r6, r7, r8 = st.columns(4)
                min_age = r5.number_input("Min Age (Years)", min_value=18, max_value=80, value=int(p_rules.get("minimum_age_years") or 21))
                max_age = r6.number_input("Max Age (Years)", min_value=21, max_value=90, value=int(p_rules.get("maximum_age_years") or 60))
                min_tenure = r7.number_input("Min Tenure (Months)", min_value=1, value=int(p_rules.get("minimum_tenure_months") or 12))
                max_tenure = r8.number_input("Max Tenure (Months)", min_value=1, value=int(p_rules.get("maximum_tenure_months") or 84))

                r9, r10, r11 = st.columns(3)
                min_loan = r9.number_input("Min Loan Amount (INR)", min_value=0.0, value=float(p_rules.get("min_loan_amount_inr") or 50000))
                max_loan = r10.number_input("Max Loan Amount (INR)", min_value=0.0, value=float(p_rules.get("max_loan_amount_inr") or 4000000))
                proc_fee = r11.number_input("Processing Fee (%)", min_value=0.0, value=float(p_rules.get("processing_fee_percent") or 1.0))

                doc_options = [t for t in ALLOWED_TYPES if t != "UNKNOWN"]
                default_req = [d for d in (p_rules.get("required_document_types") or ["PAN", "AADHAAR", "SALARY_SLIP", "LOAN_APPLICATION"]) if d in doc_options]
                req_docs = st.multiselect("Required Document Types", options=doc_options, default=default_req)
                offers_text = st.text_area(
                    "Offer Highlights (one per line)",
                    value="\n".join(parsed.get("offer_highlights") or []),
                    height=100,
                )

                if st.form_submit_button("Save & Activate Policy", type="primary"):
                    final_rules = {
                        "minimum_net_monthly_income": float(min_income),
                        "minimum_age_years": int(min_age),
                        "maximum_age_years": int(max_age),
                        "minimum_tenure_months": int(min_tenure),
                        "maximum_tenure_months": int(max_tenure),
                        "min_loan_amount_inr": float(min_loan),
                        "max_loan_amount_inr": float(max_loan),
                        "maximum_foir_percent": float(max_foir),
                        "minimum_credit_score": int(min_score),
                        "default_annual_interest_rate_percent": float(interest_rate),
                        "processing_fee_percent": float(proc_fee),
                        "required_document_types": req_docs or ["PAN", "AADHAAR", "SALARY_SLIP", "LOAN_APPLICATION"],
                    }
                    offer_list = [line.strip() for line in offers_text.splitlines() if line.strip()]
                    saved = save_policy(
                        bank_name=bank_name,
                        product_name=product_name,
                        filename=draft["filename"],
                        rules=final_rules,
                        offer_highlights=offer_list,
                        summary=summary_txt,
                        uploaded_by="Loan Officer",
                        raw_bytes=draft["raw_bytes"],
                    )
                    _record_loan_audit(
                        action="POLICY_ACTIVATED",
                        actor_role="Loan Officer",
                        target=f"{saved['bank_name']} - {saved['product_name']} (v{saved['version']})",
                        status="ACTIVE",
                        details={"policy_id": saved["policy_id"], "filename": saved["filename"]},
                    )
                    st.success(f"Activated policy {saved['policy_id']} ({saved['bank_name']} — {saved['product_name']} v{saved['version']}).")

    st.divider()
    st.markdown("### Saved Bank Policies & Offers")
    all_policies = list_policies(include_archived=True)
    if not all_policies:
        st.caption("No custom bank policy uploaded yet. Default rules from config/loan_rules.json will be used until a policy is uploaded.")
        return

    pol_rows = [
        {
            "Policy ID": p["policy_id"],
            "Bank": p["bank_name"],
            "Product": p["product_name"],
            "Version": p["version"],
            "Status": p["status"],
            "Source File": p["filename"],
            "Min Income": p["rules"].get("minimum_net_monthly_income"),
            "Max FOIR %": p["rules"].get("maximum_foir_percent"),
            "Min Score": p["rules"].get("minimum_credit_score"),
            "Rate %": p["rules"].get("default_annual_interest_rate_percent"),
        }
        for p in all_policies
    ]
    st.dataframe(pd.DataFrame(pol_rows), hide_index=True, alt="Uploaded bank loan policies and key eligibility thresholds")

    active_pols = [p for p in all_policies if p.get("status") == "ACTIVE"]
    if active_pols:
        archive_choice = st.selectbox(
            "Archive an active policy",
            options=[p["policy_id"] for p in active_pols],
            format_func=lambda pid: next(
                f"{p['policy_id']} — {p['bank_name']} {p['product_name']} (v{p['version']})"
                for p in active_pols if p["policy_id"] == pid
            ),
            key="policy_archive_select",
        )
        if st.button("Archive Selected Policy", key="policy_archive_btn"):
            archive_policy(archive_choice)
            _record_loan_audit(
                action="POLICY_ARCHIVED",
                actor_role="Loan Officer",
                target=archive_choice,
                status="ARCHIVED",
            )
            st.rerun()


def _render_loan_validation_panel(
    report: dict,
    rules: dict,
    key_prefix: str,
    mask_pii: bool,
    run_banking_api: bool,
    actor_role: str,
    on_re_evaluated=None,
    read_only: bool = False,
    requested_eligibility: dict | None = None,
    proposed_eligibility: dict | None = None,
) -> None:
    docs = report.get("documents", [])
    issues = report.get("mismatch_issues", [])
    missing_docs = report.get("missing_documents", [])
    eligibility = requested_eligibility or report.get("eligibility", {})
    banking = report.get("banking_checks", {})
    bureau = banking.get("credit_bureau", {})
    identity = banking.get("identity_verification", {})

    overall_status = report.get("overall_status", "REVIEW_REQUIRED")
    if overall_status == "REVIEW_REQUIRED":
        st.warning(f"Overall Validation Status: {overall_status}")
    else:
        st.info(f"Overall Validation Status: {overall_status}")
    st.caption(report.get("notice", ""))

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Documents Processed", len(docs))
    m2.metric("Discrepancies / Issues", len(issues))
    m3.metric(
        "Credit Score (Simulated)",
        bureau.get("credit_score") if bureau.get("credit_score") is not None else "N/A",
        bureau.get("risk_band") if bureau.get("credit_score") is not None else None,
    )
    elig_raw = str(eligibility.get("status", "UNKNOWN"))
    prop_status = str((proposed_eligibility or {}).get("status", ""))
    is_adjusted_ok = elig_raw == "OUTSIDE_CONFIGURED_LIMITS" and prop_status == "WITHIN_CONFIGURED_LIMITS"
    if is_adjusted_ok:
        elig_label = "Within Configured Limits (Adjusted)"
        elig_sub = "Requested: Outside Configured Limits"
        elig_color = "#16a34a"
    else:
        elig_label = elig_raw.replace("_", " ").title()
        elig_sub = elig_raw
        elig_color = (
            "#16a34a"
            if elig_raw == "WITHIN_CONFIGURED_LIMITS"
            else ("#dc2626" if elig_raw == "OUTSIDE_CONFIGURED_LIMITS" else "#d97706")
        )
    m4.markdown(
        f'<div style="padding:0.2rem 0;">'
        f'<div style="font-size:0.875rem;opacity:0.75;margin-bottom:0.25rem;">Eligibility Status</div>'
        f'<div style="font-size:0.95rem;font-weight:600;color:{elig_color};line-height:1.3;white-space:normal;word-break:break-word;">{elig_label}</div>'
        f'<div style="font-size:0.72rem;opacity:0.75;line-height:1.2;white-space:normal;word-break:break-word;">{elig_sub}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    if elig_raw == "OUTSIDE_CONFIGURED_LIMITS":
        reasons = eligibility.get("failure_reasons") or []
        reasons_md = "\n".join(f"- {r}" for r in reasons) if reasons else "- One or more policy criteria are outside configured thresholds."
        if is_adjusted_ok:
            st.warning(f"**Why Requested Terms Were Outside Configured Limits:**\n{reasons_md}")
            st.success("**Adjusted / Proposed Terms Status:** Within Configured Limits — OK to proceed with the proposed offer.")
        else:
            st.error(f"**Why Outside Configured Limits:**\n{reasons_md}")
    elif elig_raw in {"INSUFFICIENT_DATA", "INVALID_INPUT"}:
        missing_inputs = eligibility.get("missing_inputs") or []
        detail = f" Missing inputs: {', '.join(missing_inputs)}." if missing_inputs else ""
        st.warning(f"Eligibility could not be fully evaluated ({elig_raw}).{detail}")

    if banking:
        b1, b2 = st.columns(2)
        with b1:
            with st.container(border=True):
                st.markdown("**Identity Verification API (Simulated)**")
                st.write(f"Status: `{identity.get('status', 'N/A')}`")
                st.caption(
                    f"PAN Checked: `{identity.get('pan_checked') or 'None'}` | "
                    f"Aadhaar Last4 Present: `{identity.get('aadhaar_last4_present')}`"
                )
        with b2:
            with st.container(border=True):
                st.markdown("**Credit Bureau Scoring API (Simulated)**")
                st.write(
                    f"Score: `{bureau.get('credit_score', 'N/A')}` | "
                    f"Band: `{bureau.get('risk_band', 'N/A')}`"
                )
                st.caption(
                    f"Delinquencies (12m): `{bureau.get('delinquencies_12m', 'N/A')}` | "
                    f"Active Accounts: `{bureau.get('active_accounts', 'N/A')}`"
                )

    st.markdown("### Extracted Key Data & Interactive Corrections")
    if mask_pii:
        st.caption("PII masking is active; identity columns are read-only until PII masking is turned off.")

    doc_rows = []
    for doc in docs:
        raw_fields = doc.get("fields") or {}
        shown = mask_dict_fields(raw_fields) if mask_pii else raw_fields
        doc_rows.append({
            "Filename": doc.get("filename"),
            "Document Type": doc.get("document_type"),
            "Name": shown.get("name") or "",
            "DOB": shown.get("date_of_birth") or "",
            "PAN": shown.get("pan_number") or "",
            "Aadhaar Last4": shown.get("aadhaar_last4") or "",
            "Voter ID": shown.get("voter_id") or "",
            "Net Salary (INR)": float(raw_fields["net_monthly_salary"]) if raw_fields.get("net_monthly_salary") is not None else None,
            "Existing EMI (INR)": float(raw_fields["existing_emi"]) if raw_fields.get("existing_emi") is not None else None,
            "Requested Loan (INR)": float(raw_fields["requested_loan_amount"]) if raw_fields.get("requested_loan_amount") is not None else None,
            "Tenure (Months)": int(raw_fields["requested_tenure_months"]) if raw_fields.get("requested_tenure_months") is not None else None,
        })

    disabled_cols: bool | list[str]
    if read_only:
        disabled_cols = True
    else:
        disabled_cols = ["Filename"]
        if mask_pii:
            disabled_cols.extend(["DOB", "PAN", "Aadhaar Last4", "Voter ID"])

    edit_nonce = st.session_state.get(f"{key_prefix}_edit_nonce", 0)
    edited_df = st.data_editor(
        pd.DataFrame(doc_rows),
        key=f"{key_prefix}_editor_{edit_nonce}",
        hide_index=True,
        disabled=disabled_cols,
        column_config={
            "Document Type": st.column_config.SelectboxColumn("Document Type", options=ALLOWED_TYPES),
            "Net Salary (INR)": st.column_config.NumberColumn("Net Salary (INR)", min_value=0.0, format="%.2f"),
            "Existing EMI (INR)": st.column_config.NumberColumn("Existing EMI (INR)", min_value=0.0, format="%.2f"),
            "Requested Loan (INR)": st.column_config.NumberColumn("Requested Loan (INR)", min_value=0.0, format="%.2f"),
            "Tenure (Months)": st.column_config.NumberColumn("Tenure (Months)", min_value=1, step=1),
        },
        alt="Editable table of extracted loan document fields for interactive corrections",
    )

    if not read_only and st.button("Apply Corrections & Re-Validate", key=f"{key_prefix}_apply_edits_btn"):
        audit_logger = AuditLogger(module="loan_processing")
        updated_docs = []
        changed_count = 0
        for idx, doc in enumerate(docs):
            row = edited_df.iloc[idx]
            new_fields = dict(doc.get("fields") or {})
            new_type = str(row["Document Type"])
            changed_fields = []
            if new_type != doc.get("document_type"):
                changed_fields.append("document_type")

            field_map = {
                "name": row["Name"] or None,
                "net_monthly_salary": None if pd.isna(row["Net Salary (INR)"]) else float(row["Net Salary (INR)"]),
                "existing_emi": None if pd.isna(row["Existing EMI (INR)"]) else float(row["Existing EMI (INR)"]),
                "requested_loan_amount": None if pd.isna(row["Requested Loan (INR)"]) else float(row["Requested Loan (INR)"]),
                "requested_tenure_months": None if pd.isna(row["Tenure (Months)"]) else int(row["Tenure (Months)"]),
            }
            if not mask_pii:
                field_map["date_of_birth"] = row["DOB"] or None
                field_map["pan_number"] = row["PAN"] or None
                field_map["aadhaar_last4"] = row["Aadhaar Last4"] or None
                field_map["voter_id"] = row["Voter ID"] or None

            for f_key, f_val in field_map.items():
                if new_fields.get(f_key) != f_val:
                    new_fields[f_key] = f_val
                    changed_fields.append(f_key)

            if changed_fields:
                changed_count += 1
                audit_logger.record(
                    action="INTERACTIVE_CORRECTION",
                    actor_role=actor_role,
                    target=doc.get("filename", ""),
                    status="UPDATED",
                    details={"fields_modified": changed_fields},
                )

            updated_docs.append({
                **doc,
                "document_type": new_type,
                "fields": new_fields,
                "extraction_method": (
                    f"{doc.get('extraction_method')} (Edited)"
                    if changed_fields and "(Edited)" not in str(doc.get("extraction_method"))
                    else doc.get("extraction_method")
                ),
            })

        if changed_count == 0:
            st.info("No field changes detected.")
        else:
            re_evaluated = re_evaluate_loan_assessment(
                documents=updated_docs,
                rules=rules,
                run_banking_api_checks=run_banking_api,
                actor_role=actor_role,
                audit_logger=audit_logger,
            )
            re_evaluated["audit_trail"] = list(report.get("audit_trail", [])) + re_evaluated.get("audit_trail", [])
            st.session_state[f"{key_prefix}_edit_nonce"] = edit_nonce + 1
            if on_re_evaluated is not None:
                on_re_evaluated(re_evaluated)
            st.rerun()

    st.markdown("### Document Completeness & Discrepancy Detection")
    if missing_docs:
        st.warning(f"Missing required document types: {', '.join(missing_docs)}")
    else:
        st.success("All required document types are present.")

    if issues:
        issue_rows = [
            {
                "Field": issue.get("field"),
                "Status": issue.get("status"),
                "Severity": issue.get("severity"),
                "Values Across Documents": json.dumps(issue.get("values", {}), ensure_ascii=False),
                "Message": issue.get("message"),
            }
            for issue in issues
        ]
        st.dataframe(
            pd.DataFrame(issue_rows),
            hide_index=True,
            alt="Cross-document discrepancy, format, and banking check issues",
        )
    else:
        st.success("No cross-document discrepancies or validation issues detected.")

    with st.container(horizontal=True):
        st.download_button(
            "Download PDF Report",
            data=loan_report_pdf(report, mask_pii=mask_pii),
            file_name=f"{key_prefix}_validation_report.pdf",
            mime="application/pdf",
            key=f"{key_prefix}_download_pdf_btn",
        )
        st.download_button(
            "Download JSON Report",
            data=report_json(report, mask_pii=mask_pii),
            file_name=f"{key_prefix}_validation_report.json",
            mime="application/json",
            key=f"{key_prefix}_download_json_btn",
        )


def _render_policy_criteria_expander(display_policies: list[dict[str, Any]]) -> None:
    with st.expander("View policy eligibility criteria & offers"):
        user_pol_rows = []
        for p in display_policies:
            r = p.get("rules") or {}
            min_age = r.get("minimum_age_years")
            max_age = r.get("maximum_age_years")
            min_ten = r.get("minimum_tenure_months")
            max_ten = r.get("maximum_tenure_months")
            min_amt = r.get("min_loan_amount_inr")
            max_amt = r.get("max_loan_amount_inr")
            user_pol_rows.append({
                "Bank": p.get("bank_name"),
                "Product": p.get("product_name"),
                "Min Income (INR)": r.get("minimum_net_monthly_income"),
                "Age (Years)": f"{min_age}-{max_age}" if min_age and max_age else "N/A",
                "Tenure (Months)": f"{min_ten}-{max_ten}" if min_ten and max_ten else "N/A",
                "Loan Range (INR)": f"{int(min_amt):,}-{int(max_amt):,}" if min_amt is not None and max_amt is not None else "N/A",
                "Max FOIR %": r.get("maximum_foir_percent"),
                "Min Credit Score": r.get("minimum_credit_score"),
                "Rate %": r.get("default_annual_interest_rate_percent"),
                "Processing Fee %": r.get("processing_fee_percent"),
                "Required Documents": ", ".join(r.get("required_document_types") or []),
            })
        st.dataframe(
            pd.DataFrame(user_pol_rows),
            hide_index=True,
            alt="Active bank loan eligibility criteria and interest rates",
        )
        for p in display_policies:
            offers = p.get("offer_highlights") or []
            if offers:
                st.markdown(f"**{p.get('bank_name')} — {p.get('product_name')} Offers:**")
                for offer in offers:
                    st.markdown(f"- {offer}")


def _render_apply_for_loan_tab(progress_cb_factory: Callable[[Any], Callable[[int, int, str], None]]) -> None:
    header_col, action_col = st.columns([3, 1], vertical_alignment="bottom")
    header_col.subheader("Apply for Loan")
    header_col.caption(
        "Track your submitted applications below. Click an Application ID to view status; "
        "applications are read-only once submitted until returned for clarification or modification."
    )
    if action_col.button("New Loan Application", icon=":material/add:", key="loan_new_app_btn"):
        st.session_state["loan_user_dash_selected_id"] = None
        st.rerun()

    if st.session_state.get("last_submit_notice"):
        st.success(st.session_state.pop("last_submit_notice"))

    all_apps = list_applications()
    selected_user_app_id = None
    if all_apps:
        st.markdown("### My Loan Applications")
        selected_user_app_id = render_queue_dashboard(
            records=all_apps,
            row_builder=_queue_row,
            id_column="Application ID",
            status_column="Status",
            key_prefix="loan_user_dash",
            alt_text="Applicant loan applications dashboard with clickable Application ID links and color-coded status",
        )

    selected_app = (
        next((a for a in all_apps if a.get("application_id") == selected_user_app_id), None)
        if selected_user_app_id
        else None
    )

    selected_rules, selected_policy_info, display_policies = _resolve_active_policy_for_applicant()
    if selected_app is not None:
        selected_rules = _resolve_application_rules(selected_app)
        selected_policy_info = selected_app.get("policy_info") or selected_policy_info

    req_terms = _resolve_requested_terms_for_record(selected_app, selected_rules) if selected_app else {}
    if req_terms and selected_app:
        elig_foir = ((selected_app.get("report") or {}).get("eligibility") or {}).get("foir_percent")
        if elig_foir is not None and req_terms.get("foir_percent") is None:
            req_terms = {**req_terms, "foir_percent": elig_foir}
    prop_terms = (selected_app.get("proposed_terms") or None) if selected_app else None

    st.divider()
    if selected_app is not None:
        st.markdown(f"### Application `{selected_app['application_id']}` — **{selected_app['applicant_name']}**")
        render_status_banner(
            status=selected_app.get("status", "PENDING_VERIFICATION"),
            comment=selected_app.get("officer_comment", ""),
            reviewed_by=selected_app.get("reviewed_by", ""),
        )

        if req_terms or prop_terms:
            st.markdown("#### Requested vs Proposed Loan Details")
            _render_requested_vs_proposed_table(req_terms, prop_terms)

        if not is_record_editable(selected_app):
            st.info(
                "This application is **read-only** while under review or finalized. "
                "Editing and resubmission will be enabled if the Loan Officer sends it back for clarification or modification."
            )
            rep = selected_app.get("report") or {}
            docs = rep.get("documents", [])
            elig = rep.get("eligibility", {})
            st.dataframe(
                pd.DataFrame([
                    {
                        "Filename": d.get("filename"),
                        "Detected Type": d.get("document_type"),
                    }
                    for d in docs
                ]),
                hide_index=True,
                alt="Submitted documents for this read-only loan application",
            )
            if elig:
                elig_disp = str(elig.get("status", "UNKNOWN")).replace("_", " ").title()
                st.caption(
                    f"Indicative Eligibility: `{elig_disp}` | "
                    f"FOIR: `{elig.get('foir_percent', 'N/A')}%` | "
                    f"Requested Loan: `INR {elig.get('requested_loan_amount_inr', 'N/A')}`"
                )
            with st.expander("Submission & review history"):
                st.dataframe(
                    pd.DataFrame(selected_app.get("history", [])),
                    hide_index=True,
                    alt="Submission and review history",
                )
            return

        # Editable because status == RETURNED_FOR_REPROCESSING
        prior_docs_list = (selected_app.get("report") or {}).get("documents", [])
        if prior_docs_list:
            doc_summary = ", ".join(f"{d.get('filename')} ({d.get('document_type')})" for d in prior_docs_list)
            st.caption(
                f"Existing documents kept on this application ({len(prior_docs_list)}): {doc_summary}. "
                "Uploading a file replaces the matching file/document type and re-validates all documents together."
            )

    _render_policy_criteria_expander(display_policies)

    resubmit_id = selected_app["application_id"] if selected_app is not None else None
    submit_nonce = int(st.session_state.get("loan_submit_nonce", 0))
    ctx_id = f"{resubmit_id or 'new'}_{selected_app.get('submission_count', 0) if selected_app else 0}_{submit_nonce}"

    min_amt = float(selected_rules.get("min_loan_amount_inr") or 50000.0)
    max_amt = max(min_amt, float(selected_rules.get("max_loan_amount_inr") or 4000000.0))
    min_ten = max(1, int(selected_rules.get("minimum_tenure_months") or 12))
    max_ten = max(min_ten, int(selected_rules.get("maximum_tenure_months") or 84))
    policy_rate = float(selected_rules.get("default_annual_interest_rate_percent") or 11.5)
    proc_fee_pct = float(selected_rules.get("processing_fee_percent") or 0.0)

    seed_amt = float(req_terms.get("loan_amount_inr") or min(max(500000.0, min_amt), max_amt))
    seed_ten = int(req_terms.get("tenure_months") or min(max(36, min_ten), max_ten))
    seed_rate = float(req_terms.get("interest_rate_percent") or policy_rate)

    widget_min_amt = min(min_amt, seed_amt, float((prop_terms or {}).get("loan_amount_inr") or min_amt))
    widget_max_amt = max(max_amt, seed_amt, float((prop_terms or {}).get("loan_amount_inr") or max_amt))
    widget_min_ten = min(min_ten, seed_ten, int((prop_terms or {}).get("tenure_months") or min_ten))
    widget_max_ten = max(max_ten, seed_ten, int((prop_terms or {}).get("tenure_months") or max_ten))

    amt_key = f"loan_calc_amount_{ctx_id}"
    ten_key = f"loan_calc_tenure_{ctx_id}"
    rate_key = f"loan_calc_rate_{ctx_id}"
    accepted_prop_key = f"loan_calc_accepted_prop_{ctx_id}"

    if amt_key not in st.session_state:
        st.session_state[amt_key] = seed_amt
    if ten_key not in st.session_state:
        st.session_state[ten_key] = seed_ten
    if rate_key not in st.session_state:
        st.session_state[rate_key] = seed_rate

    if resubmit_id and prop_terms:
        st.info(
            f"Loan Officer proposed updated terms: **INR {float(prop_terms.get('loan_amount_inr', 0)):,.0f}** "
            f"for **{int(prop_terms.get('tenure_months', 0))} months** at "
            f"**{float(prop_terms.get('interest_rate_percent', policy_rate)):.2f}% p.a.** "
            f"(EMI: **INR {float(prop_terms.get('monthly_emi_inr', 0)):,.2f}**, "
            f"Processing Fee: **INR {float(prop_terms.get('processing_fee_inr', 0)):,.2f}**)."
        )
        if st.button("Use Loan Officer Proposed Terms", key=f"use_prop_terms_btn_{ctx_id}"):
            if prop_terms.get("loan_amount_inr") is not None:
                st.session_state[amt_key] = float(prop_terms["loan_amount_inr"])
            if prop_terms.get("tenure_months") is not None:
                st.session_state[ten_key] = int(prop_terms["tenure_months"])
            if prop_terms.get("interest_rate_percent") is not None:
                st.session_state[rate_key] = float(prop_terms["interest_rate_percent"])
            st.session_state[accepted_prop_key] = True
            st.rerun()

    st.markdown("### Loan Amount, Tenure & EMI / Fee Calculator")
    with st.container(border=True):
        l_col1, l_col2 = st.columns(2)
        loan_amount = l_col1.number_input(
            "Requested Loan Amount (INR)",
            min_value=float(widget_min_amt),
            max_value=float(widget_max_amt),
            step=10000.0,
            format="%.0f",
            help=f"Policy loan range: INR {min_amt:,.0f} to INR {max_amt:,.0f}",
            key=amt_key,
        )
        tenure_months = int(
            l_col2.number_input(
                "Loan Tenure (Months)",
                min_value=int(widget_min_ten),
                max_value=int(widget_max_ten),
                step=6,
                help=f"Policy tenure range: {min_ten} to {max_ten} months",
                key=ten_key,
            )
        )
        active_rate = float(st.session_state.get(rate_key, policy_rate))
        live_quote = calculate_loan_quote(loan_amount, tenure_months, active_rate, proc_fee_pct)
        rate_note = (
            f"Using Loan Officer proposed interest rate ({active_rate:.2f}% p.a.)"
            if abs(active_rate - policy_rate) > 0.001
            else f"Policy interest rate: {active_rate:.2f}% p.a."
        )
        _render_quote_breakdown_cards(
            live_quote,
            caption=(
                f"{rate_note} | Net Disbursal after Processing Fee: "
                f"INR {live_quote['net_disbursal_inr']:,.2f} | "
                f"Total Cost incl. Fee: INR {live_quote['total_payable_with_fee_inr']:,.2f}"
            ),
        )

    uploaded_files = st.file_uploader(
        "Upload supporting documents (PAN, Aadhaar, Voter ID, Salary Slip, Bank Statement; Loan Application PDF optional)",
        type=["pdf", "png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key=f"loan_file_uploader_{submit_nonce}",
    )
    applicant_note = st.text_area(
        "Applicant comment / clarification remarks",
        placeholder="Required when resubmitting without new documents; optional otherwise.",
        key=f"loan_applicant_note_{submit_nonce}",
    )

    submit_label = (
        "Resubmit Application to Loan Officer Queue"
        if resubmit_id
        else "Submit Application to Loan Officer Queue"
    )
    if (uploaded_files or resubmit_id) and st.button(submit_label, type="primary", key="loan_submit_queue_btn"):
        accepted_prop = bool(st.session_state.get(accepted_prop_key, False))
        if not uploaded_files and resubmit_id and not applicant_note.strip() and not accepted_prop:
            st.warning("Please enter a comment or upload updated documents before resubmitting.")
            return
        if not uploaded_files and not resubmit_id:
            st.warning("Please upload at least one document.")
            return

        effective_note = applicant_note.strip() or (
            "Accepted Loan Officer proposed loan terms." if accepted_prop else ""
        )
        loan_terms_override = {
            "requested_loan_amount": float(loan_amount),
            "requested_tenure_months": int(tenure_months),
            "annual_interest_rate_percent": float(active_rate),
            "processing_fee_percent": float(proc_fee_pct),
        }
        try:
            audit_logger = AuditLogger(module="loan_processing")
            if resubmit_id:
                progress_bar = st.progress(0.0, text="Re-validating full application document set...")
                report = resubmit_loan_documents(
                    prior_report=selected_app.get("report") or {},
                    uploaded_files=uploaded_files or None,
                    applicant_note=effective_note,
                    use_gemini=True,
                    rules=selected_rules,
                    progress_callback=progress_cb_factory(progress_bar),
                    run_banking_api_checks=True,
                    actor_role="Applicant",
                    audit_logger=audit_logger,
                    loan_terms_override=loan_terms_override,
                )
                progress_bar.empty()
            else:
                progress_bar = st.progress(0.0, text="Extracting and validating uploaded documents...")
                report = process_and_validate_loan_documents(
                    uploaded_files,
                    use_gemini=True,
                    rules=selected_rules,
                    progress_callback=progress_cb_factory(progress_bar),
                    run_banking_api_checks=True,
                    actor_role="Applicant",
                    audit_logger=audit_logger,
                    loan_terms_override=loan_terms_override,
                )
                progress_bar.empty()

            queued = submit_application(
                report=report,
                policy_info=selected_policy_info,
                applicant_note=effective_note,
                application_id=resubmit_id,
                requested_terms=live_quote,
            )
            audit_logger.record(
                action="APPLICATION_RESUBMITTED" if resubmit_id else "APPLICATION_SUBMITTED",
                actor_role="Applicant",
                target=queued["application_id"],
                status=queued["status"],
                details={
                    "policy_id": selected_policy_info["policy_id"],
                    "doc_count": len(uploaded_files or []),
                    "requested_terms": live_quote,
                },
            )
            st.session_state["loan_user_dash_selected_id"] = queued["application_id"]
            st.session_state["loan_submit_nonce"] = submit_nonce + 1
            st.session_state["last_submit_notice"] = (
                f"Application **{queued['application_id']}** submitted for **{queued['applicant_name']}** "
                f"and moved to the Loan Officer verification queue (`{queued['status']}`)."
            )
            st.rerun()
        except Exception as exc:
            st.error(f"Submission error: {exc}")


def _render_officer_queue_tab() -> None:
    st.subheader("Loan Officer Verification Queue")
    st.caption(
        "Applied Role: **Loan Officer** — Click any Application ID link in the table below to open "
        "its validation results, compare requested vs proposed loan details, send back with counter-offer terms, or approve/reject."
    )

    q_col1, q_col2 = st.columns(2)
    status_filter = q_col1.selectbox(
        "Filter Queue by Status",
        ["ALL", "PENDING_VERIFICATION", "RETURNED_FOR_REPROCESSING", "APPROVED", "REJECTED"],
        key="loan_queue_status_filter",
    )
    mask_pii_officer = q_col2.toggle(
        "Mask sensitive PII (GDPR / PCI mode)",
        value=False,
        key="loan_officer_mask_pii",
    )

    queued_apps = list_applications(status=status_filter)
    if not queued_apps:
        st.info("No applications in this queue view yet. Submit an application in **Apply for Loan** first.")
        return

    selected_app_id = render_queue_dashboard(
        records=queued_apps,
        row_builder=_queue_row,
        id_column="Application ID",
        status_column="Status",
        key_prefix="loan_officer_queue",
        alt_text="Loan Officer verification queue with clickable Application ID links and color-coded status",
    )

    if not selected_app_id:
        st.caption("Click an **Application ID** above to inspect validation results and record a decision.")
        return

    selected_app = next((a for a in queued_apps if a["application_id"] == selected_app_id), None)
    if selected_app is None:
        return

    pol_info = selected_app.get("policy_info") or {}
    app_rules = _resolve_application_rules(selected_app)
    app_status = selected_app.get("status", "PENDING_VERIFICATION")
    is_approved = app_status == "APPROVED"

    st.divider()
    st.markdown(f"### Verification Details: `{selected_app['application_id']}` — **{selected_app['applicant_name']}**")
    render_status_banner(
        status=app_status,
        comment=selected_app.get("officer_comment", ""),
        reviewed_by=selected_app.get("reviewed_by", ""),
    )
    st.caption(
        f"Policy: {pol_info.get('bank_name', 'Default')} ({pol_info.get('product_name', 'Standard')}) | "
        f"Submissions: {selected_app.get('submission_count', 1)}"
    )

    rep_snapshot = selected_app.get("report") or {}
    elig_snapshot = rep_snapshot.get("eligibility") or {}
    bureau_snapshot = (rep_snapshot.get("banking_checks") or {}).get("credit_bureau") or {}
    applicant_dob = next(
        ((d.get("fields") or {}).get("date_of_birth") for d in rep_snapshot.get("documents", []) if (d.get("fields") or {}).get("date_of_birth")),
        None,
    )
    monthly_income = float(elig_snapshot.get("monthly_net_income_inr") or 0.0)
    existing_emi = float(elig_snapshot.get("existing_emi_inr") or 0.0)
    proc_fee_pct = float(app_rules.get("processing_fee_percent") or 0.0)

    req_terms = _resolve_requested_terms_for_record(selected_app, app_rules)
    if req_terms and elig_snapshot.get("foir_percent") is not None and req_terms.get("foir_percent") is None:
        req_terms = {**req_terms, "foir_percent": elig_snapshot.get("foir_percent")}

    req_elig_eval = (
        elig_snapshot
        if elig_snapshot.get("failure_reasons") is not None
        else (
            assess_proposed_terms(
                req_terms,
                elig_snapshot,
                app_rules,
                credit_score=bureau_snapshot.get("credit_score"),
                applicant_dob=applicant_dob,
            )
            if req_terms
            else elig_snapshot
        )
    )

    saved_prop_terms = selected_app.get("proposed_terms") or None
    auto_prop_terms = suggest_proposed_terms(
        requested_terms=req_terms,
        eligibility=elig_snapshot,
        rules=app_rules,
        credit_score=bureau_snapshot.get("credit_score"),
        delinquencies_12m=int(bureau_snapshot.get("delinquencies_12m") or 0),
    )
    seed_prop_terms = saved_prop_terms or auto_prop_terms

    edit_ver = int(st.session_state.get(f"queue_{selected_app['application_id']}_edit_nonce", 0))
    officer_ctx = f"{selected_app['application_id']}_{selected_app.get('submission_count', 1)}_{edit_ver}"
    amt_key = f"officer_prop_amt_{officer_ctx}"
    ten_key = f"officer_prop_ten_{officer_ctx}"
    rate_key = f"officer_prop_rate_{officer_ctx}"

    default_amt = float(seed_prop_terms.get("loan_amount_inr") or app_rules.get("min_loan_amount_inr") or 500000.0)
    default_ten = int(seed_prop_terms.get("tenure_months") or app_rules.get("minimum_tenure_months") or 36)
    default_rate = float(seed_prop_terms.get("interest_rate_percent") or app_rules.get("default_annual_interest_rate_percent") or 11.5)

    if not is_approved:
        if amt_key not in st.session_state:
            st.session_state[amt_key] = default_amt
        if ten_key not in st.session_state:
            st.session_state[ten_key] = default_ten
        if rate_key not in st.session_state:
            st.session_state[rate_key] = default_rate

        cur_amt = float(st.session_state.get(amt_key, default_amt))
        cur_ten = int(st.session_state.get(ten_key, default_ten))
        cur_rate = float(st.session_state.get(rate_key, default_rate))
        live_proposed_quote = dict(calculate_loan_quote(cur_amt, cur_ten, cur_rate, proc_fee_pct))
        if monthly_income > 0:
            live_proposed_quote["foir_percent"] = round(
                ((existing_emi + float(live_proposed_quote["monthly_emi_inr"])) / monthly_income) * 100.0,
                2,
            )
    else:
        live_proposed_quote = dict(seed_prop_terms)
        if monthly_income > 0 and live_proposed_quote.get("foir_percent") is None:
            live_proposed_quote["foir_percent"] = round(
                ((existing_emi + float(live_proposed_quote.get("monthly_emi_inr", 0))) / monthly_income) * 100.0,
                2,
            )

    prop_elig_eval = assess_proposed_terms(
        live_proposed_quote,
        elig_snapshot,
        app_rules,
        credit_score=bureau_snapshot.get("credit_score"),
        applicant_dob=applicant_dob,
    )
    if prop_elig_eval.get("status"):
        live_proposed_quote["eligibility_status"] = prop_elig_eval["status"]

    st.markdown("### Requested vs Proposed Loan Details")
    with st.container(border=True):
        if saved_prop_terms is None and not is_approved:
            st.caption(
                "Proposed values below are auto-populated from credit score, net income, FOIR headroom, and bank policy. "
                "Green indicates Proposed matches Requested; Amber indicates an adjusted value."
            )
        else:
            st.caption("Green indicates Proposed matches Requested; Amber indicates an adjusted value.")

        _render_requested_vs_proposed_table(req_terms, live_proposed_quote)

        req_eval_status = req_elig_eval.get("status")
        prop_eval_status = prop_elig_eval.get("status")
        if prop_eval_status == "WITHIN_CONFIGURED_LIMITS":
            if req_eval_status == "OUTSIDE_CONFIGURED_LIMITS":
                st.success("Proposed Terms Policy Check: **Within Configured Limits (OK)** — Adjusted terms satisfy all bank policy limits.")
            else:
                st.success("Policy Check: **Within Configured Limits (OK)**")
        elif prop_eval_status == "OUTSIDE_CONFIGURED_LIMITS":
            rem_reasons = "\n".join(f"- {r}" for r in (prop_elig_eval.get("failure_reasons") or []))
            st.error(f"**Proposed Terms Still Outside Configured Limits:**\n{rem_reasons}")

        if not is_approved:
            st.caption("Edit Proposed Loan Amount, Tenure, or Interest Rate below — EMI, Fee, Interest, Total Payable & FOIR recalculate automatically above.")
            p1, p2, p3 = st.columns(3)
            p1.number_input(
                "Proposed Loan Amount (INR)",
                min_value=1000.0,
                step=10000.0,
                format="%.0f",
                key=amt_key,
            )
            p2.number_input(
                "Proposed Tenure (Months)",
                min_value=1,
                step=6,
                key=ten_key,
            )
            p3.number_input(
                "Proposed Interest Rate (% p.a.)",
                min_value=0.0,
                max_value=60.0,
                step=0.25,
                format="%.2f",
                key=rate_key,
            )

    def _save_re_eval(new_report: dict) -> None:
        update_application_decision(
            application_id=selected_app["application_id"],
            new_status=selected_app["status"],
            officer_comment=selected_app.get("officer_comment", ""),
            reviewed_by="Loan Officer",
            updated_report=new_report,
        )

    _render_loan_validation_panel(
        report={
            **selected_app["report"],
            "missing_documents": _effective_missing_documents(selected_app),
        },
        rules=app_rules,
        key_prefix=f"queue_{selected_app['application_id']}",
        mask_pii=mask_pii_officer,
        run_banking_api=bool(selected_app["report"].get("banking_checks")),
        actor_role="Loan Officer",
        on_re_evaluated=_save_re_eval,
        read_only=is_approved,
        requested_eligibility=req_elig_eval,
        proposed_eligibility=prop_elig_eval,
    )

    with st.expander("Application submission & decision history"):
        st.dataframe(
            pd.DataFrame(selected_app.get("history", [])),
            hide_index=True,
            alt="Submission and Loan Officer decision history for this application",
        )

    def _handle_decision(new_status: str, action_name: str, comment_text: str) -> None:
        terms_to_save: dict[str, Any] | None = None
        if new_status in {"RETURNED_FOR_REPROCESSING", "APPROVED"}:
            changed_from_req = (
                not req_terms
                or abs(float(live_proposed_quote["loan_amount_inr"]) - float(req_terms.get("loan_amount_inr", 0))) > 0.01
                or int(live_proposed_quote["tenure_months"]) != int(req_terms.get("tenure_months", 0))
                or abs(float(live_proposed_quote["interest_rate_percent"]) - float(req_terms.get("interest_rate_percent", 0))) > 0.001
            )
            if changed_from_req or saved_prop_terms is not None or new_status == "RETURNED_FOR_REPROCESSING":
                terms_to_save = live_proposed_quote

        update_application_decision(
            application_id=selected_app["application_id"],
            new_status=new_status,
            officer_comment=comment_text,
            reviewed_by="Loan Officer",
            proposed_terms=terms_to_save,
        )
        _record_loan_audit(
            action=action_name,
            actor_role="Loan Officer",
            target=selected_app["application_id"],
            status=new_status,
            details={"comment": comment_text, "proposed_terms": terms_to_save},
        )

    render_review_decision_panel(
        record_id=selected_app["application_id"],
        existing_comment=selected_app.get("officer_comment", ""),
        key_prefix="loan_officer",
        current_status=app_status,
        on_approve=lambda c: _handle_decision("APPROVED", "APPLICATION_APPROVED", c),
        on_return=lambda c: _handle_decision("RETURNED_FOR_REPROCESSING", "APPLICATION_RETURNED", c),
        on_reject=lambda c: _handle_decision("REJECTED", "APPLICATION_REJECTED", c),
    )


def render_loan_processing_page(
    loan_nav_option: str,
    progress_cb_factory: Callable[[Any], Callable[[int, int, str], None]],
) -> None:
    """Render either the Policy Upload view or the Apply / Verification Queue workspace."""
    if loan_nav_option == "Upload Policy Document":
        _render_policy_upload_page()
        return

    pending_count = len(list_applications(status="PENDING_VERIFICATION"))
    tab_apply, tab_queue = st.tabs([
        "Apply for Loan",
        f"Loan Officer Verification Queue ({pending_count} pending)",
    ])
    with tab_apply:
        _render_apply_for_loan_tab(progress_cb_factory)
    with tab_queue:
        _render_officer_queue_tab()
