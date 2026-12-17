"""AI section summarization, keyword highlighting, biomedical knowledge graph, and unified RAG Q&A."""

from pathlib import Path
import re
import sys
from typing import Any

_PARENT_ROOT = Path(__file__).resolve().parents[3]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.llm import LLMClient
from .vector_store import query_literature_and_internal_kb

STAKEHOLDER_ROLES = (
    "Principal Investigator",
    "Research Associate",
    "Data Scientist",
)


def _extractive_sentence_summary(text: str, max_sentences: int = 3, max_chars: int = 620) -> str:
    clean = " ".join((text or "").split())
    if not clean:
        return "No content available in this section."
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if s.strip()]
    if not sents:
        return clean[:max_chars]

    chosen: list[str] = []
    # Always open with the first informative sentence, then prefer high-signal factual sentences
    if len(sents) > max_sentences and len(clean) > 750:
        lead = sents[0]
        scored = []
        for idx, s in enumerate(sents[1:], start=1):
            signal = 0
            if re.search(r"\d+(?:\.\d+)?%|\bp\s*[=<]|IC50|EC50|ORR|PFS|AUC|n\s*=", s, re.IGNORECASE):
                signal += 3
            if any(w in s.lower() for w in ("cause", "risk", "result", "increase", "reduce", "treat", "insulin", "glucose", "gene", "patient", "clinical", "trial")):
                signal += 2
            if 45 <= len(s) <= 220:
                signal += 1
            scored.append((signal, -idx, idx, s))
        scored.sort(reverse=True)
        picked_indices = sorted([0] + [item[2] for item in scored[: max_sentences - 1]])
        chosen = [sents[i] for i in picked_indices]
    else:
        chosen = sents[:max_sentences]

    summary = ""
    for s in chosen:
        candidate = f"{summary} {s}".strip() if summary else s
        if len(candidate) > max_chars and summary:
            break
        summary = candidate
    return summary or clean[:max_chars]


def _deterministic_paper_insights(paper: dict[str, Any]) -> dict[str, Any]:
    exp = paper.get("experimental") or {}
    sections = paper.get("sections") or {}

    section_summaries = {
        sec_name: _extractive_sentence_summary(sec_body, max_sentences=2)
        for sec_name, sec_body in sections.items()
    }
    compounds = ", ".join(exp.get("compounds") or []) or "investigational intervention"
    targets = ", ".join(exp.get("targets_biomarkers") or []) or "primary biological target"
    metrics = ", ".join((exp.get("key_metrics") or [])[:4]) or "qualitative endpoints"
    cohort = exp.get("cohort_sample_size", "N/A")

    exec_summary = (
        f"This {exp.get('study_type', 'study')} evaluates **{compounds}** against **{targets}** "
        f"({cohort}). Key observed outcomes include {metrics}."
    )
    takeaways = {
        "Principal Investigator": (
            f"Strategic R&D signal: {exp.get('study_type')} evaluating {compounds} on {targets}; "
            f"evidence quote: {exp.get('evidence_quote', 'See results section.')}"
        ),
        "Research Associate": (
            f"Experimental protocol highlights ({cohort}): review {exp.get('safety_notes', '')} "
            f"and Methods/Assay details before replicating."
        ),
        "Data Scientist": (
            f"Structured endpoints extracted: {metrics}. Targets/biomarkers tagged: {targets}. "
            f"Available in ChromaDB across {len(sections)} segmented sections."
        ),
    }

    return {
        "executive_summary": exec_summary,
        "section_summaries": section_summaries,
        "stakeholder_takeaways": takeaways,
        "generation_mode": "Deterministic Biomedical Extractor",
    }


def enrich_paper_insights(paper: dict[str, Any], use_ai: bool = True) -> dict[str, Any]:
    """Attach section-level summaries, executive brief, and stakeholder takeaways to a paper record."""
    insights = _deterministic_paper_insights(paper)
    if not use_ai:
        return {**paper, "ai_insights": insights}

    try:
        client = LLMClient()
        if not client.is_live:
            return {**paper, "ai_insights": insights}

        exp = paper.get("experimental") or {}
        sec_items = list((paper.get("sections") or {}).items())[:6]
        sec_digest = "\n".join(
            f"[SEC_{idx} | {sec_name}]: {body[:900]}"
            for idx, (sec_name, body) in enumerate(sec_items)
        )
        sec_prompt_lines = "\n".join(
            f"SEC_{idx}: <2-3 sentence crisp summary of '{sec_name}'>"
            for idx, (sec_name, _) in enumerate(sec_items)
        )
        prompt = (
            f"Analyze scientific paper `{paper.get('title')}` ({paper.get('paper_id')}).\n"
            f"Extracted Entities -> Study Type: {exp.get('study_type')}, Compounds: {exp.get('compounds')}, "
            f"Targets: {exp.get('targets_biomarkers')}, Metrics: {exp.get('key_metrics')}.\n\n"
            f"Sections:\n{sec_digest}\n\n"
            "Write concise, strictly text-grounded summaries using exact keys:\n"
            "EXECUTIVE: <2-3 sentence executive synthesis>\n"
            "PI_TAKEAWAY: <1 sentence for Principal Investigator on portfolio/efficacy impact>\n"
            "RA_TAKEAWAY: <1 sentence for Research Associate on assay/methods/safety>\n"
            "DS_TAKEAWAY: <1 sentence for Data Scientist on cohort/metrics/biomarker signals>\n"
            f"{sec_prompt_lines}"
        )
        reply = client.generate(
            prompt,
            system_instruction="You are a pharmaceutical R&D scientific literature analyst. Summarize concisely using only facts present in the text.",
            use_case="Paper AI Insights",
            studio="research_insight_studio",
            query_summary=f"Paper insights: {paper.get('title') or paper.get('paper_id')}",
        )
        if reply and "DEMO MODE" not in reply:
            for line in reply.splitlines():
                if line.startswith("EXECUTIVE:"):
                    insights["executive_summary"] = line.split(":", 1)[1].strip()
                elif line.startswith("PI_TAKEAWAY:"):
                    insights["stakeholder_takeaways"]["Principal Investigator"] = line.split(":", 1)[1].strip()
                elif line.startswith("RA_TAKEAWAY:"):
                    insights["stakeholder_takeaways"]["Research Associate"] = line.split(":", 1)[1].strip()
                elif line.startswith("DS_TAKEAWAY:"):
                    insights["stakeholder_takeaways"]["Data Scientist"] = line.split(":", 1)[1].strip()
                elif line.startswith("SEC_"):
                    m_sec = re.match(r"SEC_(\d+):\s*(.+)", line)
                    if m_sec:
                        idx = int(m_sec.group(1))
                        if 0 <= idx < len(sec_items):
                            sec_key = sec_items[idx][0]
                            insights["section_summaries"][sec_key] = m_sec.group(2).strip()
            insights["generation_mode"] = f"Gemini AI ({client.model})"
    except Exception:
        pass

    return {**paper, "ai_insights": insights}


def highlight_keywords_markdown(text: str, keywords: list[str]) -> str:
    """Highlight matched biomedical keywords using background color Markdown tokens."""
    if not text:
        return ""
    clean_kws = sorted({k.strip() for k in keywords if k and len(k.strip()) >= 2}, key=len, reverse=True)
    if not clean_kws:
        return text

    pattern = re.compile(r"(" + "|".join(re.escape(k) for k in clean_kws) + r")", flags=re.IGNORECASE)

    def _repl(match: re.Match[str]) -> str:
        token = match.group(0).replace("[", "(").replace("]", ")")
        return f":yellow-background[**{token}**]"

    return pattern.sub(_repl, text)


def build_biomed_graph(papers: list[dict[str, Any]]) -> dict[str, Any]:
    """Construct interactive Paper <-> Compound <-> Target/Biomarker <-> Disease network for ECharts."""
    nodes_map: dict[str, dict[str, Any]] = {}
    links: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()

    def _add_node(nid: str, label: str, cat: str, size: int) -> None:
        if nid not in nodes_map:
            nodes_map[nid] = {
                "id": nid,
                "name": label,
                "category": cat,
                "symbolSize": size,
                "draggable": True,
            }

    def _add_link(src: str, tgt: str, rel: str) -> None:
        key = (src, tgt, rel)
        if key not in seen_edges:
            seen_edges.add(key)
            links.append({"source": src, "target": tgt, "value": rel})

    for p in papers:
        pid = str(p["paper_id"])
        short_title = (p.get("title", pid)[:34] + "...") if len(p.get("title", pid)) > 34 else p.get("title", pid)
        _add_node(f"PAPER:{pid}", f"{pid}: {short_title}", "Paper / Study", 26)
        exp = p.get("experimental") or {}

        for comp in exp.get("compounds", [])[:6]:
            cid = f"COMP:{comp.upper()}"
            _add_node(cid, comp, "Compound / Intervention", 22)
            _add_link(f"PAPER:{pid}", cid, "evaluates")

        for tgt in exp.get("targets_biomarkers", [])[:8]:
            tid = f"TARGET:{tgt.upper()}"
            _add_node(tid, tgt, "Target / Biomarker", 22)
            _add_link(f"PAPER:{pid}", tid, "targets")
            for comp in exp.get("compounds", [])[:4]:
                _add_link(f"COMP:{comp.upper()}", tid, "modulates")

        for dis in exp.get("diseases", [])[:5]:
            did = f"DIS:{dis.lower()}"
            _add_node(did, dis, "Disease / Indication", 20)
            _add_link(f"PAPER:{pid}", did, "investigates")

    categories = ["Paper / Study", "Compound / Intervention", "Target / Biomarker", "Disease / Indication"]
    cat_idx = {c: idx for idx, c in enumerate(categories)}
    nodes = [{**n, "category": cat_idx[n["category"]]} for n in nodes_map.values()]
    return {"nodes": nodes, "links": links, "categories": categories}


def answer_research_question(
    question: str,
    papers: list[dict[str, Any]],
    stakeholder_role: str = "Principal Investigator",
    use_ai: bool = True,
    include_internal_rag: bool = True,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Answer literature queries across ChromaDB external papers and internal RAG knowledge base."""
    hits = query_literature_and_internal_kb(
        query=question,
        top_k=6,
        source_filter="All",
        include_internal_rag=include_internal_rag,
        base_dir=base_dir,
    )

    if not hits and papers:
        tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9_-]{2,}", question)]
        fallback_ranked = []
        for p in papers:
            blob = f"{p.get('title')} {p.get('redacted_text', '')[:3000]}".lower()
            sc = sum(1 for tok in tokens if tok in blob)
            fallback_ranked.append((sc, p))
        fallback_ranked.sort(key=lambda x: x[0], reverse=True)
        for sc, p in fallback_ranked[:4]:
            hits.append({
                "origin": "Scientific Literature",
                "paper_id": p["paper_id"],
                "title": p["title"],
                "section": "Abstract / Full Text",
                "source_type": p.get("source_type", ""),
                "license_tier": p.get("license_tier", ""),
                "text": p.get("redacted_text", "")[:1200],
                "similarity": round(min(1.0, 0.25 + sc * 0.1), 3),
            })

    if not hits:
        return {
            "answer": "No indexed scientific papers or internal knowledge chunks matched this query yet.",
            "citations": [],
            "mode": "ChromaDB Unified Retrieval",
        }

    context_blocks = [
        f"[{h['paper_id']} | {h['origin']} | Section: {h['section']} | License: {h['license_tier']}]\n{h['text'][:1200]}"
        for h in hits[:5]
    ]
    citations = [
        {
            "paper_id": h["paper_id"],
            "title": h["title"],
            "section": h["section"],
            "origin": h["origin"],
            "license_tier": h["license_tier"],
            "similarity": h["similarity"],
        }
        for h in hits[:5]
    ]

    if use_ai:
        try:
            client = LLMClient()
            if client.is_live:
                prompt = (
                    f"Stakeholder Role: {stakeholder_role}\n"
                    f"Question: {question}\n\n"
                    f"Retrieved Literature & Internal KB Context:\n\n" + "\n\n".join(context_blocks) + "\n\n"
                    "Synthesize an accurate, evidence-backed answer tailored for this stakeholder role. "
                    "Always cite exact paper IDs (`PMID:...`, `bioRxiv:...`, `INT-RPT-...`, or `KB:...`) and quantitative metrics."
                )
                ai_ans = client.generate(
                    prompt,
                    system_instruction="You are a life sciences R&D assistant. Base claims strictly on the retrieved passages and cite sources.",
                    use_case="Research Literature Q&A",
                    studio="research_insight_studio",
                    query_summary=question,
                )
                if ai_ans and "DEMO MODE" not in ai_ans:
                    return {
                        "answer": ai_ans,
                        "citations": citations,
                        "mode": f"ChromaDB + Gemini AI ({client.model})",
                    }
        except Exception:
            pass

    bullets = []
    for h in hits[:4]:
        excerpt = _extractive_sentence_summary(h["text"].replace("\n", " "), max_sentences=2)
        bullets.append(
            f"- **`{h['paper_id']}`** ({h['origin']} · *{h['section']}* · Similarity `{round(h['similarity']*100, 1)}%`): {excerpt}"
        )
    return {
        "answer": f"**Grounded Research Synthesis ({stakeholder_role} View):**\n\n" + "\n".join(bullets),
        "citations": citations,
        "mode": "ChromaDB Unified Grounding (Offline)",
    }
