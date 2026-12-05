"""Export CRM agent handoff briefs & municipal monitoring reports to PDF via core.reporting."""

from pathlib import Path
import sys
from typing import Any

_PARENT_ROOT = Path(__file__).resolve().parents[2]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.reporting import build_pdf_report


def export_crm_case_pdf(case_record: dict[str, Any]) -> bytes:
    """Build a downloadable PDF CRM handoff dossier for human agents."""
    summary_items = [
        ("Case ID", str(case_record.get("case_id", ""))),
        ("Department", str(case_record.get("department", ""))),
        ("Channel", str(case_record.get("channel", ""))),
        ("Status / Priority", f"{case_record.get('status')} · {case_record.get('priority')}"),
        ("SLA Target", f"{case_record.get('sla_hours', 48)} hours"),
        ("PII Redactions Applied", str(case_record.get("pii_redactions", 0))),
        ("Cited Policies", ", ".join(case_record.get("cited_kb_ids") or []) or "None"),
    ]
    rows = [[
        case_record.get("case_id", ""),
        case_record.get("redacted_inquiry", "")[:260],
        case_record.get("agent_handoff_brief", "")[:260],
        case_record.get("ai_response", "")[:260],
    ]]
    return build_pdf_report(
        title="CivicAssist AI — CRM Case Escalation Brief",
        subtitle=f"Department: {case_record.get('department')} | Engine: {case_record.get('generation_mode', '')}",
        summary_items=summary_items,
        tables=[("Anonymized Inquiry & Agent Handoff Context", ["Case ID", "Citizen Inquiry (Redacted)", "Handoff Brief", "AI Response"], rows)],
        notice="All personal identifiers were anonymized prior to CRM storage and audit logging.",
    )


def export_monitoring_pdf(cases: list[dict[str, Any]], feedback: list[dict[str, Any]]) -> bytes:
    """Build an executive municipal service monitoring PDF report."""
    total = len(cases)
    escalated = sum(1 for c in cases if c.get("escalated"))
    avg_ms = round(sum(float(c.get("response_latency_ms") or 0.0) for c in cases) / max(1, total), 1)
    pos_fb = sum(1 for f in feedback if int(f.get("rating", 0)) > 0)
    csat = f"{round(pos_fb / len(feedback) * 100.0, 1)}% ({len(feedback)} responses)" if feedback else "No ratings yet"

    summary_items = [
        ("Total Inquiries Processed", str(total)),
        ("AI Self-Service Resolved", str(total - escalated)),
        ("Escalated to Human Agent", str(escalated)),
        ("Average Triage Latency", f"{avg_ms} ms"),
        ("Citizen Satisfaction", csat),
    ]
    rows = [
        [
            c.get("case_id", ""),
            c.get("department", ""),
            c.get("channel", ""),
            c.get("status", ""),
            c.get("priority", ""),
            ", ".join(c.get("cited_kb_ids") or []) or "—",
        ]
        for c in cases[:25]
    ]
    return build_pdf_report(
        title="CivicAssist AI — Municipal Operations & Audit Report",
        subtitle="Department Routing, Escalation SLA & Knowledge Grounding Overview",
        summary_items=summary_items,
        tables=[("Recent Citizen Cases & Routing Outcomes", ["Case ID", "Department", "Channel", "Status", "Priority", "KB Citations"], rows)],
        notice="Generated directly from ChromaDB operational case logs with PII anonymization enforced.",
    )
