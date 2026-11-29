
import hashlib
import html
import site
import sys
import json
from pathlib import Path

import streamlit as st

# --------------------------------------------------
# 1. Project Configuration
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _ensure_project_venv(project_root: Path) -> None:
    """Fallback to local .venv site-packages when launched from global Python."""
    if sys.prefix != sys.base_prefix:
        return
    venv_dir = project_root / ".venv"
    if not venv_dir.is_dir():
        return
    cfg = venv_dir / "pyvenv.cfg"
    expected_prefix = f"{sys.version_info.major}.{sys.version_info.minor}."
    if cfg.is_file():
        for line in cfg.read_text(encoding="utf-8", errors="ignore").splitlines():
            key, _, val = line.partition("=")
            if key.strip() == "version" and not val.strip().startswith(expected_prefix):
                return
    candidates = [
        venv_dir / "Lib" / "site-packages",
        venv_dir / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages",
    ]
    for site_packages in candidates:
        if site_packages.is_dir() and str(site_packages) not in sys.path:
            site.addsitedir(str(site_packages))


_ensure_project_venv(PROJECT_ROOT)


def _make_progress_callback(progress_bar):
    """Build a progress callback bound to a Streamlit progress bar."""
    def _callback(done: int, total: int, message: str) -> None:
        ratio = min(max(done / total, 0.0), 1.0) if total > 0 else 0.0
        progress_bar.progress(ratio, text=message)
    return _callback


def _record_module_audit(
    module_key: str,
    action: str,
    target: str = "",
    status: str = "SUCCESS",
    details: dict | None = None,
    actor_role: str = "User",
) -> None:
    """Persist an audit event for any active module."""
    from core.audit import AuditLogger
    AuditLogger(module=module_key).record(
        action=action,
        actor_role=actor_role,
        target=target,
        status=status,
        details=details or {},
    )


def _render_audit_log_view(active_module: str, modules_map: dict[str, str]) -> None:
    """Render persisted audit logs for the currently active module."""
    import pandas as pd
    from core.audit import clear_audit_events, read_audit_events

    st.subheader(f"Audit Log — {modules_map[active_module]}")
    st.caption(f"Showing persisted audit trail events for {modules_map[active_module]}.")

    events = read_audit_events(module=active_module)

    if not events:
        st.info(f"No audit events recorded yet for {modules_map[active_module]}.")
        if read_audit_events(module=None):
            if st.button("Delete All Existing Logs", icon=":material/delete:", key="audit_delete_all_empty_btn"):
                clear_audit_events(module=None)
                st.session_state.pop("loan_validation_cache", None)
                st.rerun()
        return

    actions = sorted({e.get("action", "") for e in events if e.get("action")})
    selected_actions = st.multiselect(
        "Filter by action",
        options=actions,
        default=[],
        key="audit_action_filter",
    )
    filtered = [e for e in events if not selected_actions or e.get("action") in selected_actions]

    rows = [
        {
            "Timestamp (UTC)": e.get("timestamp_utc"),
            "Module": e.get("module"),
            "Action": e.get("action"),
            "Role": e.get("actor_role"),
            "Target": e.get("target"),
            "Status": e.get("status"),
            "Details": json.dumps(e.get("details", {}), ensure_ascii=False),
        }
        for e in filtered
    ]
    st.dataframe(
        pd.DataFrame(rows),
        hide_index=True,
        alt="Audit log events for the active module",
    )

    with st.container(horizontal=True):
        st.download_button(
            "Download Audit Log (JSON)",
            data=json.dumps(filtered, indent=2, ensure_ascii=False, default=str),
            file_name=f"audit_log_{active_module}.json",
            mime="application/json",
            key="audit_download_json_btn",
        )
        if st.button("Delete All Existing Logs", icon=":material/delete:", key="audit_delete_all_btn"):
            clear_audit_events(module=None)
            st.session_state.pop("loan_validation_cache", None)
            st.rerun()


from core.config import APP_MODULE


# --------------------------------------------------
# 2. Application Configuration
# --------------------------------------------------

MODULES = {
    "document": "Document Intelligence",
    "rag": "RAG Knowledge Assistant",
    "classification": "Classification & Risk",
    "prediction": "Predictive Analytics",
    "workflow": "Workflow Automation",
    "code": "Code Intelligence",
    "loan": "Loan Document Processing"
}

if APP_MODULE not in MODULES:
    st.error(f"Invalid application module: {APP_MODULE}")
    st.stop()


# --------------------------------------------------
# 3. Streamlit Page Configuration
# --------------------------------------------------

st.set_page_config(
    page_title=MODULES[APP_MODULE],
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.session_state.setdefault("show_audit_log", False)

active_module = APP_MODULE
st.sidebar.html(
    f"""
    <div style="
        margin: 0;
        padding: 10px 14px;
        border-radius: 8px;
        border: 1px solid rgba(128, 128, 128, 0.35);
        background: rgba(128, 128, 128, 0.08);
        font-weight: 600;
        font-size: 0.95rem;
        line-height: 1.3;
    ">
        {html.escape(MODULES[active_module])}
    </div>
    """
)

loan_nav_option = "Applicant Upload & Officer Queue"
if active_module == "loan":
    st.sidebar.space("xsmall")
    st.sidebar.markdown("**Loan Processing Options**")
    st.sidebar.space("xsmall")
    loan_nav_option = st.sidebar.radio(
        "Loan Processing Options",
        [
            "Upload Policy Document",
            "Applicant Upload & Officer Queue",
        ],
        label_visibility="collapsed",
        key="loan_nav_option",
        on_change=lambda: st.session_state.__setitem__("show_audit_log", False),
    )

st.sidebar.divider()
st.sidebar.button(
    "Audit Log",
    icon=":material/history:",
    type="tertiary",
    key="nav_audit_btn",
    on_click=lambda: st.session_state.__setitem__(
        "show_audit_log", not st.session_state.get("show_audit_log", False)
    ),
    help="View persisted audit events for the active module.",
)

st.title(f"🧠 {MODULES[active_module]}")
st.caption("Powered by the Reusable GenAI Application Framework")

st.divider()


# ==================================================
# 4. DOCUMENT INTELLIGENCE & AUDIT VIEW
# ==================================================

if st.session_state["show_audit_log"]:
    _render_audit_log_view(active_module, MODULES)

elif active_module == "document":

    from core.llm import LLMClient
    from core.document_loader import extract_text
    from engines.document_engine import DocumentEngine

    st.subheader("Document Processing")

    uploaded_file = st.file_uploader(
        "Upload your document",
        type=["pdf", "docx", "txt", "md", "csv", "json"]
    )

    if uploaded_file:
        file_bytes = uploaded_file.getvalue()
        file_key = f"{uploaded_file.name}:{len(file_bytes)}:{hashlib.sha256(file_bytes).hexdigest()}"
        cached_doc = st.session_state.get("extracted_doc_cache")

        if cached_doc and cached_doc.get("key") == file_key:
            document_text = cached_doc["text"]
        else:
            progress_bar = st.progress(0.0, text="Extracting document text...")
            document_text = extract_text(
                file_bytes,
                uploaded_file.name,
                progress_callback=_make_progress_callback(progress_bar),
            )
            progress_bar.empty()
            st.session_state["extracted_doc_cache"] = {
                "key": file_key,
                "text": document_text,
            }
            _record_module_audit(
                "document",
                action="TEXT_EXTRACTED",
                target=uploaded_file.name,
                status="SUCCESS" if document_text.strip() else "EMPTY",
                details={"chars": len(document_text)},
            )

        if not document_text.strip():
            st.warning("No text could be extracted from the document.")
            st.stop()

        preview_limit = 50000
        preview_text = document_text[:preview_limit]
        with st.expander("View extracted document text"):
            st.caption(f"Extracted {len(document_text):,} characters" + (" (showing first 50,000)" if len(document_text) > preview_limit else ""))
            st.text_area(
                "Extracted Content",
                preview_text,
                height=250
            )

        operation = st.radio(
            "Select operation",
            ["Summarize Document", "Extract Structured Information"],
            horizontal=True
        )

        if operation == "Summarize Document":

            if st.button("Generate Summary", type="primary"):

                try:
                    progress_bar = st.progress(0.0, text="Analyzing document...")
                    engine = DocumentEngine()
                    result = engine.summarize(
                        document_text,
                        progress_callback=_make_progress_callback(progress_bar),
                    )
                    progress_bar.empty()
                    _record_module_audit(
                        "document",
                        action="DOCUMENT_SUMMARIZED",
                        target=uploaded_file.name,
                        status="SUCCESS",
                        details={"model": engine.llm.model, "summary_chars": len(result)},
                    )

                    st.subheader("Document Summary")
                    st.write(result)

                except Exception as e:
                    _record_module_audit(
                        "document",
                        action="DOCUMENT_SUMMARIZED",
                        target=uploaded_file.name,
                        status="FAILED",
                        details={"error": str(e)},
                    )
                    st.error(f"Processing error: {e}")

        elif operation == "Extract Structured Information":

            fields = st.text_input(
                "Fields to extract (comma separated)",
                "name, date, amount, reference_number"
            )

            if st.button("Extract Information", type="primary"):

                try:
                    field_list = [
                        field.strip()
                        for field in fields.split(",")
                        if field.strip()
                    ]

                    progress_bar = st.progress(0.0, text="Extracting information...")
                    engine = DocumentEngine()
                    result = engine.extract_fields(
                        document_text,
                        field_list,
                        progress_callback=_make_progress_callback(progress_bar),
                    )
                    progress_bar.empty()
                    _record_module_audit(
                        "document",
                        action="FIELDS_EXTRACTED",
                        target=uploaded_file.name,
                        status="SUCCESS",
                        details={"fields": field_list, "model": engine.llm.model},
                    )

                    st.subheader("Extracted Information")
                    st.json(result)

                except Exception as e:
                    _record_module_audit(
                        "document",
                        action="FIELDS_EXTRACTED",
                        target=uploaded_file.name,
                        status="FAILED",
                        details={"fields": field_list, "error": str(e)},
                    )
                    st.error(f"Extraction error: {e}")


# ==================================================
# 5. RAG KNOWLEDGE ASSISTANT
# ==================================================

elif active_module == "rag":

    from engines.rag_engine import RAGEngine

    st.subheader("Knowledge Base Management")

    rag = RAGEngine()

    uploaded_file = st.file_uploader(
        "Upload knowledge document",
        type=["pdf", "docx", "txt", "md", "csv", "json"]
    )

    if uploaded_file:
        rag_file_bytes = uploaded_file.getvalue()

        if st.button("Index Document", type="primary"):

            try:
                progress_bar = st.progress(0.0, text="Extracting and indexing document...")
                chunks = rag.ingest(
                    uploaded_file.name,
                    rag_file_bytes,
                    progress_callback=_make_progress_callback(progress_bar),
                )
                progress_bar.empty()
                _record_module_audit(
                    "rag",
                    action="DOCUMENT_INDEXED",
                    target=uploaded_file.name,
                    status="SUCCESS",
                    details={"chunks": chunks},
                )

                st.success(
                    f"Successfully indexed {chunks} text chunks."
                )

            except Exception as e:
                _record_module_audit(
                    "rag",
                    action="DOCUMENT_INDEXED",
                    target=uploaded_file.name,
                    status="FAILED",
                    details={"error": str(e)},
                )
                st.error(f"Indexing error: {e}")

    st.divider()

    st.subheader("Ask Your Knowledge Base")

    question = st.text_area(
        "Enter your question",
        placeholder="Ask something about your uploaded documents..."
    )

    if st.button("Search and Generate Answer", type="primary"):

        if not question.strip():
            st.warning("Please enter a question.")

        else:

            try:
                with st.spinner("Searching knowledge sources..."):

                    result = rag.ask(question)
                _record_module_audit(
                    "rag",
                    action="KNOWLEDGE_QUERIED",
                    target="knowledge_base",
                    status="SUCCESS",
                    details={"sources_matched": len(result.get("sources", []))},
                )

                st.subheader("Answer")
                st.write(result["answer"])

                with st.expander("View retrieved source information"):

                    for source in result["sources"]:

                        st.markdown(
                            f"**Source:** {source['source']}"
                        )

                        st.caption(
                            f"Relevance Score: {source['score']:.3f}"
                        )

                        st.write(source["text"])
                        st.divider()

            except Exception as e:
                st.error(f"Query error: {e}")


# ==================================================
# 6. CLASSIFICATION AND RISK ASSESSMENT
# ==================================================

elif active_module == "classification":

    from engines.classification_engine import ClassificationEngine

    st.subheader("Classification and Risk Assessment")

    case_description = st.text_area(
        "Enter case / incident description",
        height=180,
        placeholder="Describe the incident or business request..."
    )

    categories = st.text_input(
        "Available categories",
        "Technical issue, Compliance, Security, Operational, Customer request"
    )

    if st.button("Classify Case", type="primary"):

        if not case_description.strip():
            st.warning("Please enter a case description.")

        else:

            try:
                category_list = [
                    item.strip()
                    for item in categories.split(",")
                    if item.strip()
                ]

                with st.spinner("Classifying case..."):

                    engine = ClassificationEngine()

                    result = engine.classify(
                        case_description,
                        category_list
                    )
                _record_module_audit(
                    "classification",
                    action="CASE_CLASSIFIED",
                    target="case_description",
                    status="SUCCESS",
                    details={"categories": category_list},
                )

                st.subheader("Classification Result")
                st.write(result["result"])

                st.warning(result["notice"])

            except Exception as e:
                st.error(f"Classification error: {e}")

    st.divider()

    st.subheader("Rule-Based Risk Assessment")

    impact = st.slider("Impact", 0, 5, 2)
    likelihood = st.slider("Likelihood", 0, 5, 2)
    urgency = st.slider("Urgency", 0, 5, 2)

    if st.button("Calculate Risk Score"):

        engine = ClassificationEngine()

        result = engine.rule_score({
            "impact": impact,
            "likelihood": likelihood,
            "urgency": urgency
        })
        _record_module_audit(
            "classification",
            action="RISK_SCORED",
            target="rule_assessment",
            status=result.get("band", "SUCCESS"),
            details={"score": result.get("score")},
        )

        st.metric(
            "Risk Score",
            f"{result['score']} / 15",
            f"{result['band']} Risk"
        )

        st.caption(result["disclaimer"])


# ==================================================
# 7. PREDICTIVE ANALYTICS
# ==================================================

elif active_module == "prediction":

    import pandas as pd
    from engines.prediction_engine import PredictionEngine

    st.subheader("Demand Forecasting")

    historical_data = st.text_input(
        "Enter historical numeric values (comma separated)",
        "120, 135, 128, 150, 160, 155"
    )

    forecast_periods = st.number_input(
        "Number of future periods",
        min_value=1,
        max_value=24,
        value=3
    )

    if st.button("Generate Forecast", type="primary"):

        try:
            values = [
                float(value.strip())
                for value in historical_data.split(",")
                if value.strip()
            ]

            engine = PredictionEngine()

            result = engine.forecast(
                values,
                int(forecast_periods)
            )
            _record_module_audit(
                "prediction",
                action="FORECAST_GENERATED",
                target="time_series",
                status="SUCCESS",
                details={"points": len(values), "periods": int(forecast_periods)},
            )

            st.subheader("Forecast Results")

            st.json(result)

            historical = values
            forecast = result["forecast"]

            chart_data = pd.DataFrame({
                "Historical": historical + [None] * len(forecast),
                "Forecast": [None] * len(historical) + forecast
            })

            st.subheader("Forecast Visualization")
            st.line_chart(chart_data)

            st.info(result["warning"])

        except Exception as e:
            st.error(f"Forecasting error: {e}")


# ==================================================
# 8. WORKFLOW AUTOMATION
# ==================================================

elif active_module == "workflow":

    from engines.workflow_engine import WorkflowEngine

    st.subheader("Workflow Automation Engine")

    initial_input = st.text_area(
        "Initial workflow input",
        "New supplier onboarding request"
    )

    default_workflow = [
        {
            "name": "Validate Input",
            "action": "validate_text",
            "params": {}
        },
        {
            "name": "Count Words",
            "action": "word_count",
            "params": {}
        }
    ]

    workflow_definition = st.text_area(
        "Workflow Definition (JSON)",
        json.dumps(default_workflow, indent=4),
        height=250
    )

    if st.button("Execute Workflow", type="primary"):

        try:
            steps = json.loads(workflow_definition)

            if not isinstance(steps, list):
                raise ValueError(
                    "Workflow definition must be a JSON list."
                )

            with st.spinner("Executing workflow..."):

                engine = WorkflowEngine()

                result = engine.run(
                    initial_input,
                    steps
                )
            _record_module_audit(
                "workflow",
                action="WORKFLOW_EXECUTED",
                target="custom_workflow",
                status="SUCCESS",
                details={"steps": len(steps)},
            )

            st.subheader("Workflow Execution Result")

            st.json(result)

        except Exception as e:
            st.error(f"Workflow execution error: {e}")


# ==================================================
# 9. CODE INTELLIGENCE
# ==================================================

elif active_module == "code":

    from engines.code_engine import CodeIntelligenceEngine

    st.subheader("Python Code Intelligence")

    uploaded_file = st.file_uploader(
        "Upload Python source file",
        type=["py"]
    )

    source_code = st.text_area(
        "Or paste Python source code",
        height=250,
        placeholder="Paste your Python code here..."
    )

    if st.button("Analyze Code", type="primary"):

        try:
            engine = CodeIntelligenceEngine()

            if uploaded_file:

                code = uploaded_file.getvalue().decode(
                    "utf-8",
                    errors="replace"
                )

                result = engine.analyze_python(
                    code,
                    uploaded_file.name
                )

            elif source_code.strip():

                result = engine.analyze_python(
                    source_code
                )

            else:
                st.warning("Please upload or enter Python code.")
                st.stop()

            _record_module_audit(
                "code",
                action="CODE_ANALYZED",
                target=uploaded_file.name if uploaded_file else "pasted_snippet",
                status="ERROR" if "error" in result else "SUCCESS",
                details={"functions": len(result.get("functions", [])), "classes": len(result.get("classes", []))},
            )

            st.subheader("Code Analysis Result")

            if "error" in result:
                st.error(result["error"])
            else:
                col1, col2 = st.columns(2)

                with col1:
                    st.metric(
                        "Functions",
                        len(result["functions"])
                    )

                with col2:
                    st.metric(
                        "Classes",
                        len(result["classes"])
                    )

                st.markdown("### Functions")
                st.json(result["functions"])

                st.markdown("### Classes")
                st.json(result["classes"])

                st.markdown("### Imports")
                st.json(result["imports"])

        except Exception as e:
            st.error(f"Code analysis error: {e}")


# ==================================================
# 10. LOAN DOCUMENT PROCESSING
# ==================================================

elif active_module == "loan":

    import pandas as pd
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
    from modules.loan_processing import (
        load_rules,
        loan_report_pdf,
        process_and_validate_loan_documents,
        re_evaluate_loan_assessment,
        report_json,
        resubmit_loan_documents,
    )
    from modules.loan_processing.gemini_extractor import ALLOWED_TYPES

    def _render_loan_validation_panel(
        report: dict,
        rules: dict,
        key_prefix: str,
        mask_pii: bool,
        run_banking_api: bool,
        actor_role: str,
        on_re_evaluated=None,
    ) -> None:
        docs = report.get("documents", [])
        issues = report.get("mismatch_issues", [])
        missing_docs = report.get("missing_documents", [])
        eligibility = report.get("eligibility", {})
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
        m4.metric("Eligibility Status", eligibility.get("status", "UNKNOWN"))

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
                "Method": doc.get("extraction_method"),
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

        disabled_cols = ["Filename", "Method"]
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

        if st.button("Apply Corrections & Re-Validate", key=f"{key_prefix}_apply_edits_btn"):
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

        st.markdown("### Indicative Financial Summary & FOIR Visualization")
        with st.container(border=True):
            elig_status = eligibility.get("status")
            if elig_status in {"INSUFFICIENT_DATA", "INVALID_INPUT"}:
                missing_inputs = eligibility.get("missing_inputs") or []
                detail = f" Missing inputs: {', '.join(missing_inputs)}." if missing_inputs else ""
                st.warning(f"Eligibility status: {elig_status}.{detail}")
            else:
                e1, e2, e3, e4 = st.columns(4)
                e1.metric("Monthly Net Income (INR)", f"{eligibility.get('monthly_net_income_inr', 0):,.2f}")
                e2.metric("Proposed EMI (INR)", f"{eligibility.get('proposed_emi_inr', 0):,.2f}")
                e3.metric(
                    "FOIR (%)",
                    f"{eligibility.get('foir_percent', 0):.2f}%",
                    f"Max {eligibility.get('maximum_foir_percent', 0)}%",
                )
                e4.metric(
                    "Indicative Max Loan (INR)",
                    f"{eligibility.get('indicative_max_loan_amount_inr', 0):,.2f}",
                )

                chart_df = pd.DataFrame({
                    "Component": ["Net Monthly Income", "Existing EMI", "Proposed EMI", "Available Headroom"],
                    "Amount (INR)": [
                        eligibility.get("monthly_net_income_inr", 0),
                        eligibility.get("existing_emi_inr", 0),
                        eligibility.get("proposed_emi_inr", 0),
                        eligibility.get("available_emi_headroom_inr", 0),
                    ],
                })
                st.bar_chart(
                    chart_df,
                    x="Component",
                    y="Amount (INR)",
                    alt="Monthly income versus existing EMI, proposed EMI, and available EMI headroom",
                )

                st.caption(
                    f"Rule checks — Income: {eligibility.get('income_rule_passed')} | "
                    f"Tenure: {eligibility.get('tenure_rule_passed')} | "
                    f"FOIR: {eligibility.get('foir_rule_passed')} | "
                    f"Credit Score: {eligibility.get('credit_score_rule_passed')} | "
                    f"Loan Amount: {eligibility.get('loan_amount_rule_passed')} | "
                    f"Age: {eligibility.get('age_rule_passed')}"
                )
                if eligibility.get("estimated_processing_fee_inr") is not None:
                    st.caption(
                        f"Interest Rate: {eligibility.get('annual_interest_rate_percent')}% p.a. | "
                        f"Estimated Processing Fee: INR {eligibility.get('estimated_processing_fee_inr'):,.2f}"
                    )
                if eligibility.get("disclaimer"):
                    st.caption(eligibility["disclaimer"])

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

    # --------------------------------------------------
    # 10A. OPTION 1: UPLOAD POLICY DOCUMENT (LOAN OFFICER)
    # --------------------------------------------------
    if loan_nav_option == "Upload Policy Document":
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
                    _record_module_audit(
                        "loan_processing",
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
                st.caption(f"Extracted via `{parsed.get('extraction_method')}` — Review & confirm criteria before activating.")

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
                        _record_module_audit(
                            "loan_processing",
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
        else:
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
                    _record_module_audit(
                        "loan_processing",
                        action="POLICY_ARCHIVED",
                        actor_role="Loan Officer",
                        target=archive_choice,
                        status="ARCHIVED",
                    )
                    st.rerun()

    # --------------------------------------------------
    # 10B. OPTION 2: USER UPLOAD & LOAN OFFICER QUEUE
    # --------------------------------------------------
    else:
        pending_count = len(list_applications(status="PENDING_VERIFICATION"))
        tab_submit, tab_queue = st.tabs([
            "User Document Upload",
            f"Loan Officer Verification Queue ({pending_count} pending)",
        ])

        with tab_submit:
            st.subheader("Submit Loan Application Documents")
            st.caption(
                "Upload multiple documents (Loan Application, PAN, Aadhaar, Voter ID, Salary Slip, Bank Statement). "
                "Submitted applications enter the Loan Officer queue for verification."
            )

            returned_apps = list_applications(status="RETURNED_FOR_REPROCESSING")
            submission_options = ["NEW"] + [app["application_id"] for app in returned_apps]
            selected_sub_target = st.selectbox(
                "Submission Type",
                options=submission_options,
                format_func=lambda val: (
                    "New Loan Application"
                    if val == "NEW"
                    else next(
                        f"Resubmit {a['application_id']} — {a['applicant_name']} (Returned)"
                        for a in returned_apps if a["application_id"] == val
                    )
                ),
                key="loan_submission_target",
            )

            resubmit_id = None if selected_sub_target == "NEW" else selected_sub_target
            if resubmit_id:
                returned_item = next(a for a in returned_apps if a["application_id"] == resubmit_id)
                st.warning(
                    f"**Returned by {returned_item.get('reviewed_by') or 'Loan Officer'}:** "
                    f"{returned_item.get('officer_comment') or 'Please review and re-upload documents.'}"
                )
                prior_docs_list = (returned_item.get("report") or {}).get("documents", [])
                if prior_docs_list:
                    doc_summary = ", ".join(
                        f"{d.get('filename')} ({d.get('document_type')})" for d in prior_docs_list
                    )
                    st.caption(
                        f"Existing documents kept on this application ({len(prior_docs_list)}): {doc_summary}. "
                        "Uploading a file replaces the matching file/document type and re-validates all documents together."
                    )

            active_policies = list_policies(include_archived=False)
            if not active_policies:
                selected_rules = load_rules()
                selected_policy_info = {
                    "policy_id": "DEFAULT",
                    "bank_name": "Standard Bank Policy",
                    "product_name": "Personal Loan",
                    "version": 1,
                    "offer_highlights": [],
                }
                display_policies = [{"bank_name": "Standard Bank Policy", "product_name": "Personal Loan", "rules": selected_rules, "offer_highlights": []}]
            else:
                pol_obj = active_policies[0]
                selected_rules = pol_obj["rules"]
                selected_policy_info = {
                    "policy_id": pol_obj["policy_id"],
                    "bank_name": pol_obj["bank_name"],
                    "product_name": pol_obj["product_name"],
                    "version": pol_obj["version"],
                    "offer_highlights": pol_obj.get("offer_highlights", []),
                }
                display_policies = active_policies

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

            if st.session_state.get("last_submit_notice"):
                st.success(st.session_state.pop("last_submit_notice"))

            uploaded_files = st.file_uploader(
                "Upload multiple documents (Application, PAN, Aadhaar, Voter ID, Salary Slip, Bank Statement)",
                type=["pdf", "png", "jpg", "jpeg", "webp"],
                accept_multiple_files=True,
                key="loan_file_uploader",
            )
            applicant_note = st.text_area(
                "Applicant comment / resubmission remarks",
                placeholder="Required when resubmitting without new documents; optional otherwise.",
                key="loan_applicant_note",
            )

            submit_label = (
                "Resubmit Application to Loan Officer Queue"
                if resubmit_id
                else "Submit Application to Loan Officer Queue"
            )
            if (uploaded_files or resubmit_id) and st.button(submit_label, type="primary", key="loan_submit_queue_btn"):
                if not uploaded_files and resubmit_id and not applicant_note.strip():
                    st.warning("Please enter a comment or upload updated documents before resubmitting.")
                elif not uploaded_files and not resubmit_id:
                    st.warning("Please upload at least one document.")
                else:
                    try:
                        audit_logger = AuditLogger(module="loan_processing")
                        if resubmit_id:
                            eval_rules = selected_rules
                            ret_pol_id = (returned_item.get("policy_info") or {}).get("policy_id")
                            if ret_pol_id and ret_pol_id != "DEFAULT":
                                ret_pol = get_policy(ret_pol_id)
                                if ret_pol and ret_pol.get("rules"):
                                    eval_rules = ret_pol["rules"]
                            progress_bar = st.progress(0.0, text="Re-validating full application document set...")
                            report = resubmit_loan_documents(
                                prior_report=returned_item.get("report") or {},
                                uploaded_files=uploaded_files or None,
                                applicant_note=applicant_note,
                                use_gemini=True,
                                rules=eval_rules,
                                progress_callback=_make_progress_callback(progress_bar),
                                run_banking_api_checks=True,
                                actor_role="Applicant",
                                audit_logger=audit_logger,
                            )
                            progress_bar.empty()
                        else:
                            progress_bar = st.progress(0.0, text="Extracting and validating uploaded documents...")
                            report = process_and_validate_loan_documents(
                                uploaded_files,
                                use_gemini=True,
                                rules=selected_rules,
                                progress_callback=_make_progress_callback(progress_bar),
                                run_banking_api_checks=True,
                                actor_role="Applicant",
                                audit_logger=audit_logger,
                            )
                            progress_bar.empty()

                        queued = submit_application(
                            report=report,
                            policy_info=selected_policy_info if not resubmit_id else (returned_item.get("policy_info") or selected_policy_info),
                            applicant_note=applicant_note.strip(),
                            application_id=resubmit_id,
                        )
                        audit_logger.record(
                            action="APPLICATION_RESUBMITTED" if resubmit_id else "APPLICATION_SUBMITTED",
                            actor_role="Applicant",
                            target=queued["application_id"],
                            status=queued["status"],
                            details={"policy_id": selected_policy_info["policy_id"], "doc_count": len(uploaded_files or [])},
                        )
                        st.session_state["last_submit_notice"] = (
                            f"Application **{queued['application_id']}** submitted for **{queued['applicant_name']}** "
                            f"and added to the Loan Officer verification queue (`{queued['status']}`)."
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Submission error: {exc}")

        with tab_queue:
            st.subheader("Loan Officer Verification Queue")
            st.caption("Applied Role: **Loan Officer** — Review validation results, correct fields if needed, send back for re-processing, or approve/reject.")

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
                st.info("No applications in this queue view yet. Upload documents in the **User Document Upload** tab first.")
            else:
                q_rows = []
                for app_item in queued_apps:
                    rep = app_item.get("report", {})
                    elig = rep.get("eligibility", {})
                    bureau = (rep.get("banking_checks") or {}).get("credit_bureau", {})
                    pol = app_item.get("policy_info") or {}
                    q_rows.append({
                        "Application ID": app_item.get("application_id"),
                        "Applicant": app_item.get("applicant_name"),
                        "Status": app_item.get("status"),
                        "Policy": f"{pol.get('bank_name', 'Default')} - {pol.get('product_name', '')}".strip(" -"),
                        "Submissions": app_item.get("submission_count", 1),
                        "Issues": len(rep.get("mismatch_issues", [])),
                        "Missing Docs": len(rep.get("missing_documents", [])),
                        "Credit Score": bureau.get("credit_score"),
                        "Eligibility": elig.get("status", "UNKNOWN"),
                        "Updated (UTC)": app_item.get("updated_at_utc"),
                    })
                st.dataframe(
                    pd.DataFrame(q_rows),
                    hide_index=True,
                    alt="Loan Officer verification queue summary",
                )

                selected_app_id = st.selectbox(
                    "Select application to verify",
                    options=[a["application_id"] for a in queued_apps],
                    format_func=lambda aid: next(
                        f"{a['application_id']} — {a['applicant_name']} ({a['status']})"
                        for a in queued_apps if a["application_id"] == aid
                    ),
                    key="loan_queue_selected_app",
                )
                selected_app = next(a for a in queued_apps if a["application_id"] == selected_app_id)
                pol_info = selected_app.get("policy_info") or {}
                app_rules = load_rules()
                if pol_info.get("policy_id") and pol_info.get("policy_id") != "DEFAULT":
                    from core.policy_store import get_policy
                    found_pol = get_policy(pol_info["policy_id"])
                    if found_pol and found_pol.get("rules"):
                        app_rules = found_pol["rules"]

                st.divider()
                st.markdown(
                    f"### Verification Details: `{selected_app['application_id']}` — "
                    f"**{selected_app['applicant_name']}** (`{selected_app['status']}`)"
                )
                st.caption(
                    f"Policy: {pol_info.get('bank_name', 'Default')} ({pol_info.get('product_name', 'Standard')}) | "
                    f"Submissions: {selected_app.get('submission_count', 1)}"
                )
                if selected_app.get("officer_comment"):
                    st.info(f"Last Officer Comment ({selected_app.get('reviewed_by') or 'Loan Officer'}): {selected_app['officer_comment']}")

                def _save_re_eval(new_report: dict) -> None:
                    update_application_decision(
                        application_id=selected_app["application_id"],
                        new_status=selected_app["status"],
                        officer_comment=selected_app.get("officer_comment", ""),
                        reviewed_by="Loan Officer",
                        updated_report=new_report,
                    )

                _render_loan_validation_panel(
                    report=selected_app["report"],
                    rules=app_rules,
                    key_prefix=f"queue_{selected_app['application_id']}",
                    mask_pii=mask_pii_officer,
                    run_banking_api=bool(selected_app["report"].get("banking_checks")),
                    actor_role="Loan Officer",
                    on_re_evaluated=_save_re_eval,
                )

                with st.expander("Application submission & decision history"):
                    st.dataframe(
                        pd.DataFrame(selected_app.get("history", [])),
                        hide_index=True,
                        alt="Submission and Loan Officer decision history for this application",
                    )

                st.markdown("### Loan Officer Verification Decision")
                with st.container(border=True):
                    officer_comment = st.text_area(
                        "Officer Review Comment",
                        value=selected_app.get("officer_comment", ""),
                        placeholder="Add verification notes, reasons for approval/rejection, or instructions for user re-processing...",
                        key=f"officer_comment_{selected_app['application_id']}",
                    )
                    d1, d2, d3 = st.columns(3)
                    if d1.button("Approve Application", type="primary", key=f"approve_btn_{selected_app['application_id']}"):
                        update_application_decision(
                            application_id=selected_app["application_id"],
                            new_status="APPROVED",
                            officer_comment=officer_comment or "Approved after verification.",
                            reviewed_by="Loan Officer",
                        )
                        _record_module_audit(
                            "loan_processing",
                            action="APPLICATION_APPROVED",
                            actor_role="Loan Officer",
                            target=selected_app["application_id"],
                            status="APPROVED",
                            details={"comment": officer_comment},
                        )
                        st.rerun()

                    if d2.button("Send Back for Re-processing", key=f"return_btn_{selected_app['application_id']}"):
                        if not officer_comment.strip():
                            st.error("Please enter a comment telling the applicant what to fix or re-upload.")
                        else:
                            update_application_decision(
                                application_id=selected_app["application_id"],
                                new_status="RETURNED_FOR_REPROCESSING",
                                officer_comment=officer_comment,
                                reviewed_by="Loan Officer",
                            )
                            _record_module_audit(
                                "loan_processing",
                                action="APPLICATION_RETURNED",
                                actor_role="Loan Officer",
                                target=selected_app["application_id"],
                                status="RETURNED_FOR_REPROCESSING",
                                details={"comment": officer_comment},
                            )
                            st.rerun()

                    if d3.button("Reject Application", key=f"reject_btn_{selected_app['application_id']}"):
                        if not officer_comment.strip():
                            st.error("Please enter a rejection reason in the comment box.")
                        else:
                            update_application_decision(
                                application_id=selected_app["application_id"],
                                new_status="REJECTED",
                                officer_comment=officer_comment,
                                reviewed_by="Loan Officer",
                            )
                            _record_module_audit(
                                "loan_processing",
                                action="APPLICATION_REJECTED",
                                actor_role="Loan Officer",
                                target=selected_app["application_id"],
                                status="REJECTED",
                                details={"comment": officer_comment},
                            )
                            st.rerun()


# ==================================================
# 11. FOOTER
# ==================================================

st.divider()

st.caption(
    f"GenAI Reusable Framework | Active Module: {MODULES[active_module]}"
)
