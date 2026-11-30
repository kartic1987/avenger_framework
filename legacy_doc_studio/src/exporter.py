"""Export generated codebase documentation to Markdown, PDF, and JSON formats."""

from pathlib import Path
import sys
from typing import Any

_PARENT_ROOT = Path(__file__).resolve().parents[2]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.reporting import build_pdf_report, report_to_json


def export_markdown_bundle(bundle: dict[str, Any], stakeholder_role: str = "Developer") -> str:
    metrics = bundle.get("metrics", {})
    module_docs = bundle.get("module_docs", {})
    edges = bundle.get("dependency_graph", {}).get("edges", [])
    diagrams = bundle.get("diagrams", {})

    lines: list[str] = [
        f"# Legacy Codebase Documentation — {bundle.get('repo_name', 'Repository')}",
        "",
        f"- **Source Type:** {bundle.get('source_type')}",
        f"- **Source Reference:** `{bundle.get('source_ref')}`",
        f"- **Tailored Stakeholder View:** {stakeholder_role}",
        f"- **Generator Mode:** {bundle.get('ai_mode')}",
        f"- **Coverage:** Before `{metrics.get('before_doc_coverage_pct', 0)}%` -> After `{metrics.get('after_doc_coverage_pct', 0)}%`",
        f"- **Total Files / LoC:** {metrics.get('total_files', 0)} files / {metrics.get('total_loc', 0):,} LoC",
        "",
        bundle.get("overview_markdown", ""),
        "",
        "## Architecture Diagram",
        "```mermaid",
        diagrams.get("architecture_mermaid", ""),
        "```",
        "",
        "## Cross-Module Dependencies",
    ]
    for edge in edges:
        lines.append(f"- `{edge['source']}` --*{edge['relation']}*--> `{edge['target']}`")

    lines.extend(["", "## Module Documentation"])
    for pf in bundle.get("files", []):
        doc = module_docs.get(pf["path"], {})
        lines.extend([
            f"### `{pf['path']}` ({pf['language']} — {pf['loc']} LoC)",
            doc.get("summary", ""),
            f"- **Stakeholder Note ({stakeholder_role}):** {doc.get('stakeholder_notes', {}).get(stakeholder_role, '')}",
            f"- **Symbols:** {', '.join(pf.get('symbols', [])[:10]) or 'None'}",
            f"- **Tables:** {', '.join(pf.get('tables', [])) or 'None'}",
            f"- **Calls / Copybooks:** {', '.join((pf.get('calls', []) + pf.get('copybooks', []))) or 'None'}",
            f"- **Risks:** {'; '.join(doc.get('risks', []))}",
            f"- **Modernization Hint:** {doc.get('modernization_hint', '')}",
            "",
        ])
    return "\n".join(lines)


def export_pdf_bundle(bundle: dict[str, Any], stakeholder_role: str = "Developer") -> bytes:
    metrics = bundle.get("metrics", {})
    module_docs = bundle.get("module_docs", {})
    edges = bundle.get("dependency_graph", {}).get("edges", [])

    summary_items = [
        ("Repository", str(bundle.get("repo_name", ""))),
        ("Source Type", str(bundle.get("source_type", ""))),
        ("Stakeholder View", stakeholder_role),
        ("AI Engine", str(bundle.get("ai_mode", ""))),
        ("Files / Total LoC", f"{metrics.get('total_files', 0)} files / {metrics.get('total_loc', 0):,} LoC"),
        ("Doc Coverage", f"Before: {metrics.get('before_doc_coverage_pct', 0)}% -> After: {metrics.get('after_doc_coverage_pct', 0)}%"),
        ("Secrets Redacted", str(metrics.get('redacted_secrets_count', 0))),
        ("Estimated KT Saved", f"{metrics.get('estimated_kt_hours_saved', 0)} hrs"),
    ]

    mod_rows = [
        [
            pf["path"],
            pf["language"],
            pf["loc"],
            module_docs.get(pf["path"], {}).get("summary", "")[:220],
            ", ".join(pf.get("tables", [])[:4]) or "None",
        ]
        for pf in bundle.get("files", [])
    ]
    edge_rows = [[e["source"], e["relation"], e["target"]] for e in edges[:50]]

    return build_pdf_report(
        title=f"Legacy Codebase Documentation: {bundle.get('repo_name', '')}",
        subtitle=f"Stakeholder View: {stakeholder_role} | Generated via Legacy Doc Studio",
        summary_items=summary_items,
        tables=[
            ("Documented Modules", ["Path", "Language", "LoC", "Summary", "DB Tables"], mod_rows),
            ("Dependency Graph Edges", ["Source Module", "Relation", "Target"], edge_rows),
        ],
        notice="Confidential client documentation — credentials and PII redacted automatically during ingestion.",
    )


def export_json_bundle(bundle: dict[str, Any]) -> str:
    sanitized = {
        k: v for k, v in bundle.items()
        if k != "files"
    }
    sanitized["files"] = [
        {k: v for k, v in f.items() if k != "redacted_text"}
        for f in bundle.get("files", [])
    ]
    return report_to_json(sanitized)
