"""AI-assisted documentation, Mermaid diagram, KPI coverage, and grounded Q&A generator."""

from collections import Counter
from pathlib import Path
import re
import sys
from typing import Any, Callable

_PARENT_ROOT = Path(__file__).resolve().parents[3]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.llm import LLMClient
from .vector_store import query_chunks_semantic

STAKEHOLDER_ROLES = (
    "Developer",
    "Project Manager",
    "QA Team",
    "Client Representative",
)


def _offline_module_doc(pf: dict[str, Any], dep_edges: list[dict[str, Any]]) -> dict[str, Any]:
    path = pf["path"]
    lang = pf["language"]
    methods = pf.get("methods") or []
    classes = pf.get("classes") or []
    tables = pf.get("tables") or []
    calls = pf.get("calls") or []
    copybooks = pf.get("copybooks") or []

    outbound = [e for e in dep_edges if e["source"] == path]
    inbound = [e for e in dep_edges if e["target"] == path]

    if lang == "Documentation":
        summary = f"Existing project documentation file ({pf['loc']} lines) describing partial system context."
    elif lang == "Java":
        cls_txt = ", ".join(classes[:4]) or pf["name"]
        summary = (
            f"Java component defining {cls_txt} with {len(methods)} method(s). "
            + (f"Interacts with database tables ({', '.join(tables[:4])}). " if tables else "")
            + (f"Triggers external/package calls ({', '.join(calls[:4])})." if calls else "Handles domain/data access operations.")
        )
    elif lang in {"COBOL", "COBOL Copybook"}:
        if lang == "COBOL Copybook":
            summary = f"Shared COBOL copybook defining record layout ({', '.join(pf.get('symbols', [])[:4]) or pf['name']}) used across batch programs."
        else:
            summary = (
                f"Mainframe COBOL program ({pf.get('package') or pf['name']}) containing {len(methods)} procedure paragraph(s). "
                + (f"Includes copybooks ({', '.join(copybooks)}). " if copybooks else "")
                + (f"Calls subprograms ({', '.join(calls)}). " if calls else "")
                + (f"Executes embedded SQL on {', '.join(tables[:4])}." if tables else "")
            )
    elif lang == "PL/SQL":
        summary = (
            f"Oracle PL/SQL module ({pf.get('package') or pf['name']}) exposing {len(methods)} procedure/function unit(s). "
            + (f"Reads/writes database tables ({', '.join(tables[:5])}). " if tables else "")
            + (f"Invokes downstream packages ({', '.join(calls)})." if calls else "")
        )
    else:
        summary = (
            f"{lang} module with {pf['loc']} lines and {len(pf.get('symbols', []))} extracted symbol(s)."
        )

    risks: list[str] = []
    if not pf.get("has_existing_docs"):
        risks.append("Low inline comment coverage (<2 lines); high onboarding/KT risk.")
    if pf.get("redaction_count", 0) > 0:
        risks.append(f"Detected and masked {pf['redaction_count']} hardcoded credential/PII pattern(s).")
    if tables and lang in {"Java", "COBOL"}:
        risks.append(f"Direct SQL coupling to table(s): {', '.join(tables[:4])}.")
    if not risks:
        risks.append("Standard maintainability profile; verify regression coverage before refactoring.")

    qa_focus = (
        f"Validate edge cases for {', '.join(methods[:4]) or pf['name']}"
        + (f" and DB integrity on {', '.join(tables[:3])}." if tables else ".")
    )

    return {
        "path": path,
        "summary": summary.strip(),
        "stakeholder_notes": {
            "Developer": f"Key units: {', '.join((classes + methods)[:6]) or 'N/A'}. Inbound refs: {len(inbound)}, Outbound refs: {len(outbound)}.",
            "Project Manager": f"Stack: {lang} ({pf['loc']} LoC). Existing doc coverage: {pf['existing_doc_ratio_pct']}%. Risks: {risks[0]}",
            "QA Team": qa_focus,
            "Client Representative": f"Business capability module in {lang}; documented with full dependency traceability.",
        },
        "risks": risks,
        "modernization_hint": (
            "Externalize credentials/connection settings to vault/config."
            if pf.get("redaction_count", 0) > 0
            else (
                "Consider wrapping legacy SQL/COBOL interface behind versioned REST/API boundary."
                if lang in {"COBOL", "PL/SQL"}
                else "Add unit tests and structured docstrings prior to service extraction."
            )
        ),
        "generation_mode": "Deterministic Structural Analyzer",
    }


def _generate_mermaid_diagrams(parsed_files: list[dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, str]:
    """Generate clean Mermaid architecture and data-flow diagrams from parsed cross-language edges."""
    id_map: dict[str, str] = {}

    def _safe_id(raw: str) -> str:
        if raw not in id_map:
            cleaned = re.sub(r"[^A-Za-z0-9_]", "_", raw)
            id_map[raw] = f"N{len(id_map)}_{cleaned[:20]}"
        return id_map[raw]

    by_lang: dict[str, list[dict[str, Any]]] = {}
    for pf in parsed_files:
        if pf["language"] == "Documentation":
            continue
        by_lang.setdefault(pf["language"], []).append(pf)

    arch_lines = ["flowchart LR"]
    for lang, mods in sorted(by_lang.items()):
        sg_id = re.sub(r"[^A-Za-z0-9_]", "_", lang)
        arch_lines.append(f'    subgraph {sg_id}["{lang}"]')
        for m in mods[:8]:
            nid = _safe_id(m["path"])
            label = m["name"].replace('"', "'")
            arch_lines.append(f'        {nid}["{label}"]')
        arch_lines.append("    end")

    db_nodes = sorted({e["target"] for e in edges if e["target"].startswith("TABLE:")})[:10]
    if db_nodes:
        arch_lines.append('    subgraph Oracle_DB["Database Tables"]')
        for tbl in db_nodes:
            nid = _safe_id(tbl)
            tname = tbl.replace("TABLE:", "")
            arch_lines.append(f'        {nid}[("{tname}")]')
        arch_lines.append("    end")

    edge_count = 0
    for edge in edges:
        if edge["source"] not in id_map:
            continue
        if edge["target"] not in id_map and edge["target"].startswith("EXT:"):
            tid = _safe_id(edge["target"])
            arch_lines.append(f'    {tid}["{edge["target"][4:]}"]')
        if edge["target"] not in id_map:
            continue
        src_id = id_map[edge["source"]]
        tgt_id = id_map[edge["target"]]
        rel_lbl = edge["relation"].replace("_", " ")
        arch_lines.append(f'    {src_id} -->|"{rel_lbl}"| {tgt_id}')
        edge_count += 1
        if edge_count >= 28:
            break

    # Flow / interaction sequence diagram across top tiers
    seq_lines = ["sequenceDiagram"]
    java_mods = [p for p in parsed_files if p["language"] == "Java"]
    cobol_mods = [p for p in parsed_files if p["language"] == "COBOL"]
    plsql_mods = [p for p in parsed_files if p["language"] == "PL/SQL"]

    if java_mods and (cobol_mods or plsql_mods):
        j_name = java_mods[0]["name"].replace(".java", "")
        seq_lines.append(f"    participant J as {j_name} (Java)")
        if cobol_mods:
            c_name = cobol_mods[0]["name"]
            seq_lines.append(f"    participant C as {c_name} (COBOL)")
            seq_lines.append(f"    J->>C: Dispatch batch / calculation payload")
            seq_lines.append(f"    C-->>J: Return computed fee / status")
        if plsql_mods:
            p_name = plsql_mods[0].get("package") or plsql_mods[0]["name"]
            seq_lines.append(f"    participant P as {p_name} (PL/SQL)")
            seq_lines.append(f"    J->>P: Invoke stored procedure")
            seq_lines.append(f"    P-->>J: Commit / return output parameter")
        if db_nodes:
            seq_lines.append(f"    participant D as {db_nodes[0].replace('TABLE:', '')} (DB)")
            target_actor = "P" if plsql_mods else "C"
            seq_lines.append(f"    {target_actor}->>D: Read / update records")
    else:
        for edge in edges[:10]:
            s_lbl = Path(edge["source"]).name.replace(".", "_")
            t_lbl = edge["target"].split(":")[-1].replace(".", "_")
            seq_lines.append(f"    {s_lbl}->>{t_lbl}: {edge['relation'].replace('_', ' ')}")
        if len(seq_lines) == 1:
            seq_lines.append("    App->>Module: Execute documented component flow")

    return {
        "architecture_mermaid": "\n".join(arch_lines),
        "sequence_mermaid": "\n".join(seq_lines),
    }


def compute_coverage_metrics(
    parsed_files: list[dict[str, Any]],
    module_docs: dict[str, dict[str, Any]],
    dep_graph: dict[str, Any],
    commits: list[dict[str, Any]],
) -> dict[str, Any]:
    code_files = [f for f in parsed_files if f["language"] != "Documentation"]
    total_loc = sum(f["loc"] for f in parsed_files)
    total_code_lines = sum(f["code_lines"] for f in parsed_files)
    total_comments = sum(f["comment_lines"] for f in parsed_files)
    previously_documented = sum(1 for f in code_files if f.get("has_existing_docs"))
    before_cov = round((previously_documented / max(1, len(code_files))) * 100.0, 1)
    after_cov = round((sum(1 for f in code_files if f["path"] in module_docs) / max(1, len(code_files))) * 100.0, 1)
    redacted_total = sum(f.get("redaction_count", 0) for f in parsed_files)
    lang_counts = Counter(f["language"] for f in parsed_files)
    lang_loc = Counter()
    for f in parsed_files:
        lang_loc[f["language"]] += f["loc"]

    est_manual_hours = round(max(1.5, total_loc / 120.0), 1)
    return {
        "total_files": len(parsed_files),
        "code_file_count": len(code_files),
        "total_loc": total_loc,
        "total_code_lines": total_code_lines,
        "total_comment_lines": total_comments,
        "before_doc_coverage_pct": before_cov,
        "after_doc_coverage_pct": after_cov,
        "dependency_edges": len(dep_graph.get("edges", [])),
        "commit_count": len(commits),
        "redacted_secrets_count": redacted_total,
        "estimated_kt_hours_saved": est_manual_hours,
        "language_file_counts": dict(lang_counts),
        "language_loc": dict(lang_loc),
    }


def _enrich_with_gemini(
    client: LLMClient,
    repo_name: str,
    parsed_files: list[dict[str, Any]],
    dep_graph: dict[str, Any],
    module_docs: dict[str, dict[str, Any]],
    progress_cb: Callable[[float, str], None] | None = None,
) -> dict[str, Any]:
    """Generate executive summary and refine top module summaries via Gemini using redacted chunks."""
    if progress_cb:
        progress_cb(0.7, "Synthesizing architecture & stakeholder executive brief with Gemini AI...")

    lang_counts = Counter(f["language"] for f in parsed_files)
    file_digest_lines = [
        f"- {f['path']} [{f['language']}, {f['loc']} LoC] classes={f.get('classes', [])[:3]} methods={f.get('methods', [])[:6]} tables={f.get('tables', [])[:5]}"
        for f in parsed_files[:40]
    ]
    edge_digest = [
        f"- {e['source']} --({e['relation']})--> {e['target']}"
        for e in dep_graph.get("edges", [])[:35]
    ]

    exec_prompt = (
        f"You are documenting legacy enterprise repository '{repo_name}' for an IT services delivery team.\n"
        f"Languages detected: {dict(lang_counts)}\n"
        f"Modules:\n" + "\n".join(file_digest_lines) + "\n\n"
        f"Dependencies:\n" + "\n".join(edge_digest) + "\n\n"
        "Provide 4 concise, crisp sections separated clearly with markdown headings:\n"
        "## Executive Summary\n"
        "## Developer Onboarding Guide\n"
        "## QA Test Priorities & Edge Cases\n"
        "## Modernization & Risk Assessment\n"
        "Ground every point ONLY in the modules, symbols, and database tables listed above."
    )
    ai_overview = client.generate(
        exec_prompt,
        system_instruction="Produce accurate, concise IT-services technical documentation grounded strictly in observed codebase metadata.",
        use_case="Repo Architecture Overview",
        studio="legacy_doc_studio",
        query_summary=f"Repository overview: {repo_name}",
    )

    # Batch up to top 8 code modules for richer AI per-module narrative (keeping prompts bounded)
    code_modules = sorted(
        [f for f in parsed_files if f["language"] != "Documentation"],
        key=lambda x: x["loc"],
        reverse=True,
    )[:8]

    for idx, mod in enumerate(code_modules, start=1):
        if progress_cb:
            progress_cb(0.75 + 0.2 * (idx / max(1, len(code_modules))), f"Generating AI summary for {mod['name']}...")
        snippet = "\n".join(mod.get("redacted_text", "").splitlines()[:140])
        prompt = (
            f"Summarize legacy module `{mod['path']}` ({mod['language']}, {mod['loc']} lines).\n"
            f"Detected classes/packages: {mod.get('classes', [])}\n"
            f"Detected methods/paragraphs/procedures: {mod.get('methods', [])}\n"
            f"Tables accessed: {mod.get('tables', [])}\n"
            f"External calls: {mod.get('calls', [])}\n\n"
            f"Code excerpt (secrets masked):\n```\n{snippet}\n```\n\n"
            "Write a tight 3-sentence technical explanation covering business purpose, inputs/outputs/side-effects, and maintenance caution."
        )
        try:
            ai_summary = client.generate(
                prompt,
                use_case="Module Technical Summary",
                studio="legacy_doc_studio",
                query_summary=f"Module summary: {mod['path']}",
            )
            if ai_summary and "DEMO MODE" not in ai_summary:
                module_docs[mod["path"]]["summary"] = ai_summary.strip()
                module_docs[mod["path"]]["generation_mode"] = f"Gemini AI ({client.model})"
        except Exception:
            # Keep deterministic structural summary on transient API issue
            pass

    return {"overview_markdown": ai_overview, "mode": f"Gemini AI ({client.model})"}


def build_documentation_bundle(
    ingested: dict[str, Any],
    use_ai: bool = True,
    progress_cb: Callable[[float, str], None] | None = None,
) -> dict[str, Any]:
    """Build complete documentation, Mermaid diagrams, KPIs, and search index from an ingested repo."""
    parsed_files = ingested["files"]
    dep_graph = ingested["dependency_graph"]
    dep_edges = dep_graph.get("edges", [])
    commits = ingested.get("commits", [])

    if progress_cb:
        progress_cb(0.62, "Analyzing module structure, dependencies, and doc coverage...")

    module_docs: dict[str, dict[str, Any]] = {
        pf["path"]: _offline_module_doc(pf, dep_edges)
        for pf in parsed_files
    }
    diagrams = _generate_mermaid_diagrams(parsed_files, dep_edges)
    metrics = compute_coverage_metrics(parsed_files, module_docs, dep_graph, commits)

    ai_mode_label = "Offline Structural Analyzer"
    overview_markdown = _build_deterministic_overview(ingested["repo_name"], parsed_files, dep_edges, metrics)

    if use_ai:
        try:
            client = LLMClient()
            if client.is_live:
                ai_res = _enrich_with_gemini(
                    client,
                    ingested["repo_name"],
                    parsed_files,
                    dep_graph,
                    module_docs,
                    progress_cb=progress_cb,
                )
                overview_markdown = ai_res["overview_markdown"]
                ai_mode_label = ai_res["mode"]
        except Exception:
            pass

    if progress_cb:
        progress_cb(1.0, "Documentation bundle ready.")

    return {
        **ingested,
        "module_docs": module_docs,
        "diagrams": diagrams,
        "metrics": metrics,
        "overview_markdown": overview_markdown,
        "ai_mode": ai_mode_label,
    }


def _build_deterministic_overview(
    repo_name: str,
    parsed_files: list[dict[str, Any]],
    dep_edges: list[dict[str, Any]],
    metrics: dict[str, Any],
) -> str:
    langs = ", ".join(f"{k} ({v})" for k, v in metrics["language_file_counts"].items())
    tables = sorted({e["target"].replace("TABLE:", "") for e in dep_edges if e["target"].startswith("TABLE:")})
    top_mods = sorted([f for f in parsed_files if f["language"] != "Documentation"], key=lambda x: x["loc"], reverse=True)[:5]
    mod_list = "\n".join(f"- `{m['path']}` ({m['language']}, {m['loc']} LoC) — methods/units: {', '.join(m.get('methods', [])[:4]) or 'N/A'}" for m in top_mods)

    return (
        f"## Executive Summary\n"
        f"**{repo_name}** comprises **{metrics['total_files']}** analyzed files totaling **{metrics['total_loc']:,} LoC** across {langs}. "
        f"Initial inline documentation coverage was **{metrics['before_doc_coverage_pct']}%**; automated structural + AI documentation raised coverage to **{metrics['after_doc_coverage_pct']}%**.\n\n"
        f"## Developer Onboarding Guide\n"
        f"Start by tracing the highest-complexity entry points and cross-language integration seams:\n{mod_list}\n\n"
        f"## QA Test Priorities & Edge Cases\n"
        f"- Verify transactional consistency across shared tables: `{', '.join(tables) if tables else 'N/A'}`.\n"
        f"- Test boundary values and error paths across **{metrics['dependency_edges']}** cross-module dependency link(s).\n\n"
        f"## Modernization & Risk Assessment\n"
        f"- Redacted **{metrics['redacted_secrets_count']}** sensitive credential/PII pattern(s) during secure ingestion.\n"
        f"- Estimated **{metrics['estimated_kt_hours_saved']} hours** of manual KT and code-reading saved."
    )


def search_codebase(
    bundle: dict[str, Any],
    query: str,
    language_filter: str = "All",
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Hybrid ChromaDB semantic vector + exact symbol/line search across repository files."""
    q = (query or "").strip().lower()
    if not q:
        return []

    ws_id = bundle.get("workspace_id", "")
    prefer_gemini = str(bundle.get("embedding_backend", "")).startswith("gemini:")
    semantic_hits_by_path: dict[str, dict[str, Any]] = {}
    if ws_id:
        try:
            vec_hits = query_chunks_semantic(
                workspace_id=ws_id,
                query=query,
                top_k=15,
                language_filter=language_filter,
                prefer_gemini_embeddings=prefer_gemini,
                base_dir=base_dir,
            )
            for vh in vec_hits:
                meta = vh.get("metadata") or {}
                fpath = meta.get("path", "")
                if not fpath:
                    continue
                prev = semantic_hits_by_path.get(fpath)
                if prev is None or vh["similarity"] > prev["similarity"]:
                    semantic_hits_by_path[fpath] = {
                        "similarity": vh["similarity"],
                        "chunk_type": meta.get("chunk_type", "code"),
                        "start_line": meta.get("start_line", 1),
                        "end_line": meta.get("end_line", 1),
                        "snippet": vh.get("text", ""),
                    }
        except Exception:
            pass

    results: list[dict[str, Any]] = []
    module_docs = bundle.get("module_docs", {})
    for pf in bundle.get("files", []):
        if language_filter != "All" and pf["language"] != language_filter:
            continue

        doc_info = module_docs.get(pf["path"], {})
        lexical_score = 0.0
        matched_lines: list[tuple[int, str]] = []

        if q in pf["path"].lower():
            lexical_score += 8.0
        for sym in pf.get("symbols", []):
            if q in sym.lower():
                lexical_score += 6.0
        if q in doc_info.get("summary", "").lower():
            lexical_score += 4.0

        for lineno, line in enumerate(pf.get("redacted_text", "").splitlines(), start=1):
            if q in line.lower():
                lexical_score += 2.0
                if len(matched_lines) < 5:
                    matched_lines.append((lineno, line.strip()))

        sem_info = semantic_hits_by_path.get(pf["path"])
        sem_sim = sem_info["similarity"] if sem_info else 0.0
        combined_score = lexical_score + (sem_sim * 10.0)

        if lexical_score > 0 or sem_sim >= 0.12:
            results.append({
                "path": pf["path"],
                "language": pf["language"],
                "loc": pf["loc"],
                "score": round(combined_score, 3),
                "semantic_similarity": round(sem_sim * 100.0, 1) if sem_sim > 0 else 0.0,
                "matched_range": (
                    f"L{sem_info['start_line']}-L{sem_info['end_line']}"
                    if sem_info and sem_info.get("chunk_type") == "code"
                    else None
                ),
                "summary": doc_info.get("summary", ""),
                "matched_lines": matched_lines,
                "symbols": pf.get("symbols", [])[:8],
            })

    results.sort(key=lambda r: r["score"], reverse=True)
    return results


def answer_codebase_question(
    bundle: dict[str, Any],
    question: str,
    stakeholder_role: str = "Developer",
    use_ai: bool = True,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Answer stakeholder questions grounded via ChromaDB semantic chunks, module docs, and dependencies."""
    tokens = [t for t in re.findall(r"[A-Za-z0-9_]{2,}", question.lower()) if t not in {"what", "where", "when", "does", "this", "that", "with", "from", "which", "have", "about", "explain", "show"}]
    ws_id = bundle.get("workspace_id", "")
    prefer_gemini = str(bundle.get("embedding_backend", "")).startswith("gemini:")

    vector_chunks_by_path: dict[str, list[dict[str, Any]]] = {}
    used_vectordb = False
    if ws_id:
        try:
            vec_hits = query_chunks_semantic(
                workspace_id=ws_id,
                query=question,
                top_k=8,
                prefer_gemini_embeddings=prefer_gemini,
                base_dir=base_dir,
            )
            if vec_hits:
                used_vectordb = True
                for vh in vec_hits:
                    fpath = (vh.get("metadata") or {}).get("path", "")
                    if fpath:
                        vector_chunks_by_path.setdefault(fpath, []).append(vh)
        except Exception:
            pass

    ranked: list[tuple[float, dict[str, Any]]] = []
    module_docs = bundle.get("module_docs", {})
    edges = bundle.get("dependency_graph", {}).get("edges", [])

    for pf in bundle.get("files", []):
        haystack = " ".join([
            pf["path"],
            pf["language"],
            " ".join(pf.get("symbols", [])),
            " ".join(pf.get("tables", [])),
            " ".join(pf.get("calls", [])),
            module_docs.get(pf["path"], {}).get("summary", ""),
            pf.get("redacted_text", "")[:2500],
        ]).lower()
        lex_score = sum(3.0 if tok in pf["path"].lower() else (2.0 if tok in haystack else 0.0) for tok in tokens)
        vec_hits_for_file = vector_chunks_by_path.get(pf["path"], [])
        vec_boost = max((h["similarity"] for h in vec_hits_for_file), default=0.0) * 8.0
        total_score = lex_score + vec_boost + (1.0 if pf["language"] != "Documentation" else 0.0)
        ranked.append((total_score, pf))

    ranked.sort(key=lambda item: item[0], reverse=True)
    top_files = [pf for _, pf in ranked[:4]]
    citations = [pf["path"] for pf in top_files]

    context_blocks: list[str] = []
    for pf in top_files:
        doc_summary = module_docs.get(pf["path"], {}).get("summary", "")
        related_edges = [
            f"{e['source']} --{e['relation']}--> {e['target']}"
            for e in edges if e["source"] == pf["path"] or e["target"] == pf["path"]
        ][:6]
        retrieved_chunks = vector_chunks_by_path.get(pf["path"], [])
        if retrieved_chunks:
            excerpt = "\n...\n".join(c["text"][:1600] for c in retrieved_chunks[:2])
        else:
            excerpt = "\n".join(pf.get("redacted_text", "").splitlines()[:70])
        context_blocks.append(
            f"### {pf['path']} ({pf['language']})\n"
            f"Doc Summary: {doc_summary}\n"
            f"Dependencies: {related_edges}\n"
            f"Retrieved Context:\n```\n{excerpt}\n```"
        )

    vdb_prefix = "ChromaDB + " if used_vectordb else ""
    if use_ai:
        try:
            client = LLMClient()
            if client.is_live:
                prompt = (
                    f"Stakeholder Role: {stakeholder_role}\n"
                    f"Repository: {bundle.get('repo_name')}\n"
                    f"Question: {question}\n\n"
                    f"Grounded Repository Context:\n\n" + "\n\n".join(context_blocks) + "\n\n"
                    "Answer accurately for this stakeholder role. Cite exact file paths, method/procedure names, "
                    "and database tables from the context above. Never invent unprinted symbols."
                )
                ai_ans = client.generate(
                    prompt,
                    system_instruction="You are an enterprise legacy codebase architect. Answer strictly from provided source excerpts and parsed dependencies.",
                    use_case="Codebase Q&A",
                    studio="legacy_doc_studio",
                    query_summary=question,
                )
                if ai_ans and "DEMO MODE" not in ai_ans:
                    return {
                        "answer": ai_ans,
                        "citations": citations,
                        "mode": f"{vdb_prefix}Gemini AI ({client.model})",
                    }
        except Exception:
            pass

    bullets = []
    for pf in top_files:
        doc = module_docs.get(pf["path"], {})
        syms = ", ".join(pf.get("symbols", [])[:5]) or "N/A"
        tbls = ", ".join(pf.get("tables", [])[:4]) or "None"
        bullets.append(
            f"- **`{pf['path']}`** ({pf['language']}): {doc.get('summary', '')}\n"
            f"  - *Symbols*: `{syms}` | *DB Tables*: `{tbls}`"
        )
    answer = (
        f"**Grounded Answer ({stakeholder_role} View — {vdb_prefix}Structural Engine):**\n\n"
        f"Based on your query **\"{question}\"**, the most relevant modules in `{bundle.get('repo_name')}` are:\n\n"
        + "\n".join(bullets)
    )
    return {
        "answer": answer,
        "citations": citations,
        "mode": f"{vdb_prefix}Offline Structural Grounding",
    }
