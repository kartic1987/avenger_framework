"""Conversational AI triage, department routing, multi-turn synthesis & human escalation engine."""

from pathlib import Path
import re
import sys
import time
from typing import Any

_PARENT_ROOT = Path(__file__).resolve().parents[2]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.llm import LLMClient
from .privacy_normalizer import anonymize_citizen_text, normalize_inquiry_text
from .vector_store import log_civic_event, query_kb_articles, save_crm_case

_DEPT_KEYWORDS = {
    "Social Services": ("snap", "food", "utility", "liheap", "shut-off", "childcare", "senior", "welfare", "benefit", "care", "waiver", "custody"),
    "Housing": ("housing", "tenant", "eviction", "rent", "rental", "section 8", "waitlist", "lease", "landlord", "court"),
    "Permits": ("permit", "zoning", "building", "renovation", "solar", "license", "food truck", "festival", "closure", "inspection"),
}

_ESCALATION_TRIGGERS = (
    ("Eviction / Court Deadline", ("eviction", "pay-or-quit", "court", "condemnation")),
    ("Utility Shut-Off Crisis", ("shut-off", "shutoff", "disconnect tomorrow", "no heat", "emergency utility")),
    ("Legal / Custody / Formal Appeal", ("appeal", "custody", "dispute", "disability waiver", "legal")),
    ("Repeat Unresolved Contact", ("called twice", "multiple times", "nobody called", "repeat", "speak to agent", "human agent")),
    ("Multi-Department Sign-Off", ("street closure", "two closed blocks", "400 people", "manager sign-off")),
)


def classify_department(text: str, conversation_history: list[dict[str, str]] | None = None) -> tuple[str, list[str]]:
    """Route an inquiry to the right municipal department using current turn + recent context."""
    combined = text or ""
    if conversation_history:
        prior_user = " ".join(m.get("content", "") for m in conversation_history[-4:] if m.get("role") == "user")
        combined = f"{prior_user} {combined}".strip()
    low = combined.lower()

    scores = {dept: sum(1 for kw in kws if kw in low) for dept, kws in _DEPT_KEYWORDS.items()}
    best_dept = max(scores, key=lambda d: scores[d])
    if scores[best_dept] == 0:
        return "General Citizen Services", []

    matched_depts = [d for d, sc in scores.items() if sc > 0]
    return best_dept, matched_depts


def evaluate_escalation(
    redacted_text: str,
    kb_hits: list[dict[str, Any]],
    is_repeat_contact: bool = False,
) -> dict[str, Any]:
    """Determine if a human specialist must handle the case and set priority/SLA."""
    low = (redacted_text or "").lower()
    reasons: list[str] = []
    for label, triggers in _ESCALATION_TRIGGERS:
        if any(t in low for t in triggers):
            reasons.append(label)

    if is_repeat_contact and "Repeat Unresolved Contact" not in reasons:
        reasons.append("Repeat Unresolved Contact")

    top_sim = kb_hits[0]["similarity"] if kb_hits else 0.0
    if not kb_hits or top_sim < 0.20:
        reasons.append("Low KB Coverage")

    escalated = bool(reasons)
    if any(r in reasons for r in ("Eviction / Court Deadline", "Utility Shut-Off Crisis")):
        priority = "High (Immediate SLA)"
        sla_hours = 4
    elif escalated:
        priority = "Medium (Agent Review)"
        sla_hours = 12
    else:
        priority = "Normal (AI Resolved)"
        sla_hours = int(kb_hits[0].get("sla_hours", 48)) if kb_hits else 48

    return {
        "escalated": escalated,
        "reasons": reasons,
        "priority": priority,
        "sla_hours": sla_hours,
        "confidence_pct": round(min(99.0, max(25.0, top_sim * 100.0 + (22.0 if kb_hits else 0.0))), 1),
    }


def _build_deterministic_reply(
    redacted_query: str,
    department: str,
    kb_hits: list[dict[str, Any]],
    triage: dict[str, Any],
) -> str:
    if not kb_hits:
        return (
            f"I could not find an approved policy in the municipal knowledge base matching this inquiry "
            f"(*{department}*). Rather than guessing outside official policy, I have escalated your anonymized "
            f"request to a **Human Service Agent** for review (**{triage['sla_hours']}-hour SLA**)."
        )

    lead = kb_hits[0]
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", lead.get("content", "")) if s.strip()]
    policy_summary = " ".join(sentences[:3])
    lines = [
        f"Based on **{lead.get('department', department)}** policy **`{lead.get('kb_id')}`** (*{lead.get('title')}*):",
        "",
        policy_summary,
    ]
    if len(kb_hits) > 1:
        sec = kb_hits[1]
        lines.extend(["", f"- Related guidance (**`{sec.get('kb_id')}`**): {sec.get('title')}"])

    if triage["escalated"]:
        reason_str = ", ".join(triage["reasons"])
        lines.extend([
            "",
            f"**Human Agent Handoff Triggered ({triage['priority']}):** Because this request involves *{reason_str}*, "
            f"a CRM ticket has been routed to the **{department}** specialist queue with a **{triage['sla_hours']}-hour SLA**.",
        ])
    else:
        lines.extend([
            "",
            f"*Estimated self-service confidence: {triage['confidence_pct']}% · Feel free to ask a follow-up question.*",
        ])
    return "\n".join(lines)


def handle_citizen_inquiry(
    raw_inquiry: str,
    channel: str = "Web Portal",
    conversation_history: list[dict[str, str]] | None = None,
    use_ai: bool = True,
    is_repeat_contact: bool = False,
    persist_case: bool = True,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Normalize, anonymize PII, retrieve municipal KB, generate grounded reply, and create CRM case."""
    t0 = time.perf_counter()
    normalized = normalize_inquiry_text(raw_inquiry, channel=channel)
    if not normalized:
        raise ValueError("Please enter a citizen inquiry before submitting.")

    redacted_inquiry, redactions = anonymize_citizen_text(normalized)
    department, matched_depts = classify_department(redacted_inquiry, conversation_history=conversation_history)

    # Search scoped department KB when matched; otherwise search all departments with relevance threshold
    kb_hits: list[dict[str, Any]] = []
    if matched_depts:
        kb_hits = query_kb_articles(
            redacted_inquiry,
            department=department,
            top_k=3,
            min_similarity=0.20,
            base_dir=base_dir,
        )
    if not kb_hits:
        kb_hits = query_kb_articles(
            redacted_inquiry,
            department="All Departments",
            top_k=3,
            min_similarity=0.20,
            base_dir=base_dir,
        )
        if kb_hits and not matched_depts:
            department = str(kb_hits[0].get("department") or department)

    triage = evaluate_escalation(redacted_inquiry, kb_hits, is_repeat_contact=is_repeat_contact)
    if len(matched_depts) >= 2 and not triage["escalated"]:
        triage["reasons"].append("Cross-Department Coordination")

    reply_text = ""
    mode = "Municipal ChromaDB RAG (Deterministic)"
    if use_ai and kb_hits:
        try:
            client = LLMClient()
            if client.is_live:
                kb_context = "\n\n".join(
                    f"[{h.get('kb_id')} | {h.get('department')} | {h.get('title')}]\n{h.get('content', '')}"
                    for h in kb_hits
                )
                history_txt = "\n".join(
                    f"{m.get('role', 'user').upper()}: {anonymize_citizen_text(m.get('content', ''))[0]}"
                    for m in (conversation_history or [])[-4:]
                )
                prompt = (
                    f"Channel: {channel}\n"
                    f"Primary Department: {department}\n"
                    f"Escalation Flag: {triage['escalated']} (Reasons: {triage['reasons']})\n\n"
                    f"Recent Conversation:\n{history_txt or 'First turn'}\n\n"
                    f"Current Anonymized Citizen Inquiry:\n{redacted_inquiry}\n\n"
                    f"Municipal Knowledge Base Policies:\n{kb_context}\n\n"
                    "Provide a clear, empathetic, accessible citizen response grounded strictly in the KB policies above. "
                    "Only cite policy IDs directly relevant to the citizen's question. If the policies above do NOT answer "
                    "their question, clearly state that the topic is not covered and that a human agent will follow up "
                    "(do not list unrelated policies)."
                )
                ai_reply = client.generate(
                    prompt,
                    system_instruction=(
                        "You are CivicAssist AI, a transparent municipal government public service assistant. "
                        "Never fabricate eligibility thresholds or fees outside the provided KB context, and never cite unrelated policies."
                    ),
                )
                if ai_reply and "DEMO MODE" not in ai_reply:
                    reply_text = ai_reply
                    mode = f"ChromaDB + Gemini AI ({client.model})"
                    low_rep = ai_reply.lower()
                    if any(tok in low_rep for tok in ("do not have information", "outside our", "not covered", "not found in")):
                        triage["escalated"] = True
                        if "Outside Municipal KB Scope" not in triage["reasons"]:
                            triage["reasons"].append("Outside Municipal KB Scope")
                        triage["priority"] = "Medium (Agent Review)"
                        triage["sla_hours"] = min(triage["sla_hours"], 12)
        except Exception:
            pass

    if not reply_text:
        reply_text = _build_deterministic_reply(redacted_inquiry, department, kb_hits, triage)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    status = "Escalated to Agent" if triage["escalated"] else "AI Resolved"
    handoff_brief = (
        f"Department: {department} | Priority: {triage['priority']} | Channel: {channel}. "
        f"Triggers: {', '.join(triage['reasons']) or 'Self-service resolution'}. "
        f"Citizen context: {redacted_inquiry[:240]}"
    )

    case_record = {
        "department": department,
        "matched_departments": matched_depts or [department],
        "channel": channel,
        "status": status,
        "escalated": triage["escalated"],
        "escalation_reasons": triage["reasons"],
        "priority": triage["priority"],
        "sla_hours": triage["sla_hours"],
        "confidence_pct": triage["confidence_pct"],
        "response_latency_ms": elapsed_ms,
        "pii_redactions": redactions,
        "is_repeat_contact": is_repeat_contact,
        "redacted_inquiry": redacted_inquiry,
        "ai_response": reply_text,
        "agent_handoff_brief": handoff_brief,
        "cited_kb_ids": [h.get("kb_id") for h in kb_hits],
        "generation_mode": mode,
        "dialogue_turns": len(conversation_history or []) + 1,
    }

    if persist_case:
        case_id = save_crm_case(case_record, base_dir=base_dir)
        case_record["case_id"] = case_id
        log_civic_event(
            "CITIZEN_INQUIRY_TRIAGED",
            channel,
            case_id,
            details={
                "department": department,
                "escalated": triage["escalated"],
                "pii_redactions": redactions,
                "cited_kb_ids": case_record["cited_kb_ids"],
            },
            base_dir=base_dir,
        )

    return {
        "case": case_record,
        "citations": kb_hits,
    }
