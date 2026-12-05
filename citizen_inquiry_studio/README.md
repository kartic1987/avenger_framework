# CivicAssist AI — Public Service Citizen Inquiry Assistant

A standalone Streamlit application under `avenger_framework` for municipal citizen inquiry triage, multi-turn conversational assistance, PII anonymization, CRM escalation handoffs, and departmental monitoring backed by the shared `core` framework (`core.vector_db`, `core.llm`, `core.privacy`, `core.audit`, `core.reporting`).

## Capabilities
- **Multi-Channel Citizen Chat & Triage:** Supports Web Portal, Mobile App, and Voice Transcript normalization with automatic PII redaction (`core.privacy`), department classification (**Social Services**, **Housing**, **Permits**), policy-grounded answers (`civic_kb`), and thumbs feedback (`civic_feedback`).
- **Automated Human Escalation & CRM Queue:** Escalates high-urgency, complex, or repeat-contact inquiries with structured SLA priorities, anonymized handoff briefs, status updates, and PDF dossier exports (`civic_cases`).
- **Knowledge Base & Benchmark Simulator:** Ingests PDF, TXT, MD, CSV, JSON, and ZIP policy bundles (with Zip-Slip protection), supports live policy authoring, and runs a multi-channel 8-inquiry simulation batch.
- **Monitoring & Audit Dashboard:** Interactive ECharts department/channel analytics, SLA/deflection metrics, citizen satisfaction scores, audit trail logs, and downloadable PDF operational reports.

## Running Locally
From `d:\ai_workspace\avenger_framework`:
```powershell
.\.venv\Scripts\python.exe -m streamlit run citizen_inquiry_studio\streamlit_app.py --server.port 8504
```
Or from `citizen_inquiry_studio\`:
```powershell
python -m streamlit run streamlit_app.py --server.port 8504
```
Or double-click `run.bat`.
