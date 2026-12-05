"""Export extracted scientific insights and evidence tables to Markdown, PDF, and JSON."""

from pathlib import Path
import sys
from typing import Any

_PARENT_ROOT = Path(__file__).resolve().parents[2]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.reporting import build_pdf_report, report_to_json


def _resolve_takeaway(insights: dict[str, Any], stakeholder_role: str) -> str:
    takeaways = insights.get("stakeholder_takeaways") or {}
    return (
        takeaways.get(stakeholder_role)
        or takeaways.get("Principal Investigator")
        or insights.get("executive_summary", "")
    )


def export_research_markdown(papers: list[dict[str, Any]], stakeholder_role: str = "Research Team") -> str:
    lines = [
        "# Life Sciences Research Insight Dossier",
        "",
        f"- **Stakeholder View:** {stakeholder_role}",
        f"- **Papers Included:** {len(papers)}",
        "",
        "## Experimental Evidence Matrix",
        "| Paper ID | Study Type | Compounds | Targets / Biomarkers | Key Metrics |",
        "|---|---|---|---|---|",
    ]
    for p in papers:
        exp = p.get("experimental") or {}
        lines.append(
            f"| `{p.get('paper_id')}` | {exp.get('study_type', '')} | "
            f"{', '.join(exp.get('compounds', [])) or '—'} | "
            f"{', '.join(exp.get('targets_biomarkers', [])) or '—'} | "
            f"{', '.join(exp.get('key_metrics', [])[:4]) or '—'} |"
        )

    lines.extend(["", "## Detailed Paper Insights"])
    for p in papers:
        exp = p.get("experimental") or {}
        insights = p.get("ai_insights") or {}
        lines.extend([
            f"### {p.get('title', '')}",
            f"- **ID / DOI:** `{p.get('pmid_or_doi')}` | **Source:** {p.get('source_type')} | **License:** {p.get('license_tier')}",
            f"- **Authors & Journal:** {p.get('authors')} — *{p.get('journal')}* ({p.get('publication_date')})",
            f"- **Executive Summary:** {insights.get('executive_summary', '')}",
            f"- **{stakeholder_role} Takeaway:** {_resolve_takeaway(insights, stakeholder_role)}",
            f"- **Cohort / Model:** {exp.get('cohort_sample_size', '')} | **Safety:** {exp.get('safety_notes', '')}",
            f"- **Traceable Evidence Quote:** > {exp.get('evidence_quote', '')}",
            "",
        ])
    return "\n".join(lines)


def export_research_pdf(papers: list[dict[str, Any]], stakeholder_role: str = "Research Team") -> bytes:
    summary_items = [
        ("Stakeholder Role", stakeholder_role),
        ("Total Papers Indexed", str(len(papers))),
        ("Sources Represented", ", ".join(sorted({p.get("source_type", "") for p in papers})) or "None"),
    ]
    matrix_rows = []
    for p in papers:
        exp = p.get("experimental") or {}
        matrix_rows.append([
            p.get("paper_id", ""),
            p.get("title", "")[:90],
            exp.get("study_type", ""),
            ", ".join(exp.get("compounds", [])[:4]) or "—",
            ", ".join(exp.get("targets_biomarkers", [])[:4]) or "—",
            ", ".join(exp.get("key_metrics", [])[:3]) or "—",
        ])

    evidence_rows = []
    for p in papers:
        exp = p.get("experimental") or {}
        insights = p.get("ai_insights") or {}
        evidence_rows.append([
            p.get("paper_id", ""),
            p.get("license_tier", ""),
            _resolve_takeaway(insights, stakeholder_role)[:180],
            exp.get("evidence_quote", "")[:220],
        ])

    return build_pdf_report(
        title="Life Sciences Research Paper Insight Dossier",
        subtitle=f"Stakeholder Perspective: {stakeholder_role} | Powered by ChromaDB + Gemini AI",
        summary_items=summary_items,
        tables=[
            ("Experimental Insights Matrix", ["ID", "Title", "Study Type", "Compounds", "Targets", "Metrics"], matrix_rows),
            ("Provenance, Licensing & Evidence Traceability", ["Paper ID", "License / Agreement", "Stakeholder Insight", "Verbatim Evidence"], evidence_rows),
        ],
        notice="All extracted insights preserve exact source traceability and license classification.",
    )


def export_research_json(papers: list[dict[str, Any]]) -> str:
    sanitized = [
        {k: v for k, v in p.items() if k != "redacted_text"}
        for p in papers
    ]
    return report_to_json(sanitized)
