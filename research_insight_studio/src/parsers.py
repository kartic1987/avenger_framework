"""Multi-format scientific paper parser: JATS/PubMed XML, PDF text, IMRaD section segmentation & entity extraction."""

from pathlib import Path
import re
import sys
from typing import Any
import xml.etree.ElementTree as ET

_PARENT_ROOT = Path(__file__).resolve().parents[2]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.document_loader import extract_text
from core.privacy import redact_pii_text

_SECTION_HEADERS = (
    ("Abstract", r"(?:^|\n)\s*(?:ABSTRACT|SUMMARY(?:\s*/\s*ABSTRACT)?)\s*:?\s*(?:\n|$)"),
    ("Background / Introduction", r"(?:^|\n)\s*(?:\d+\.?\s*)?(?:BACKGROUND|INTRODUCTION)\s*:?\s*(?:\n|$)"),
    ("Methods / Study Design", r"(?:^|\n)\s*(?:\d+\.?\s*)?(?:MATERIALS?\s+AND\s+METHODS?|METHODS?|METHODOLOGY|EXPERIMENTAL\s+DESIGN)\s*:?\s*(?:\n|$)"),
    ("Results / Findings", r"(?:^|\n)\s*(?:\d+\.?\s*)?(?:RESULTS?|FINDINGS?|EFFICACY\s+AND\s+SAFETY)\s*:?\s*(?:\n|$)"),
    ("Discussion / Conclusions", r"(?:^|\n)\s*(?:\d+\.?\s*)?(?:DISCUSSION|CONCLUSIONS?|SUMMARY\s+AND\s+CONCLUSIONS?)\s*:?\s*(?:\n|$)"),
    ("References", r"(?:^|\n)\s*(?:REFERENCES|BIBLIOGRAPHY)\s*:?\s*(?:\n|$)"),
)

_DISEASE_TERMS = (
    "non-small cell lung cancer", "NSCLC", "glioblastoma", "NASH",
    "melanoma", "breast cancer", "leukemia", "alzheimer", "diabetes",
    "fibrosis", "asthma", "carcinoma", "tumor", "steatohepatitis",
)

_TARGET_BIOMARKER_PATTERNS = [
    r"\bKRAS\s*G12C\b",
    r"\bEGFR(?:vIII)?\b",
    r"\bPD-?1\b",
    r"\bPDCD1\b",
    r"\bPD-?L1\b",
    r"\bGLP-?1R?\b",
    r"\bGIPR\b",
    r"\bHER2\b",
    r"\bBRAF\b",
    r"\bTOX\b",
    r"\bCYP3A4\b",
    r"\bIFN-gamma\b",
    r"\bTIM-3\b",
    r"\bLAG-3\b",
    r"\bBRCA[12]\b",
    r"\bIL-6\b",
    r"\bTNF-alpha\b",
]

_COMPOUND_PATTERNS = [
    r"\b[A-Z]{2,5}-\d{2,5}\b",  # e.g., AVX-412, LY-908
    r"\b(?:CRISPR-Cas9|CAR-T|itraconazole|ketoconazole|pembrolizumab|osimertinib|sotorasib|semaglutide)\b",
]


def redact_proprietary_research_text(text: str) -> tuple[str, int]:
    """Redact personal researcher emails/phones/PII when proprietary protection is enabled."""
    if not text:
        return "", 0
    cleaned = redact_pii_text(text)
    count = 1 if cleaned != text else 0
    return cleaned, count


def segment_sections(text: str) -> dict[str, str]:
    """Segment scientific paper text into normalized IMRaD sections."""
    if not text.strip():
        return {"Full Text": ""}

    # Also recognize PubMed inline labels like "BACKGROUND: ..." / "METHODS: ..."
    matches: list[tuple[int, int, str]] = []
    for label, pattern in _SECTION_HEADERS:
        for m in re.finditer(pattern, text, flags=re.IGNORECASE):
            matches.append((m.start(), m.end(), label))

    inline_labels = re.finditer(
        r"(?:^|\n)(BACKGROUND|INTRODUCTION|METHODS|RESULTS|CONCLUSIONS?)\s*:\s+",
        text,
        flags=re.IGNORECASE,
    )
    for m in inline_labels:
        raw_lbl = m.group(1).upper()
        norm_lbl = (
            "Background / Introduction" if raw_lbl in {"BACKGROUND", "INTRODUCTION"}
            else "Methods / Study Design" if raw_lbl == "METHODS"
            else "Results / Findings" if raw_lbl == "RESULTS"
            else "Discussion / Conclusions"
        )
        matches.append((m.start(), m.end(), norm_lbl))

    if not matches:
        # Clean heuristic split if no explicit IMRaD headings exist
        stripped = text.strip()
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", stripped) if p.strip()]
        if len(stripped) > 1200:
            # Look for standalone topic / question headings (question lines or Title-Case headings, not wrapped body lines)
            lines = stripped.splitlines()
            heading_starts: list[tuple[int, str]] = []
            offset = 0
            for idx, ln in enumerate(lines):
                clean_ln = ln.strip()
                words = [w for w in re.findall(r"[A-Za-z]+", clean_ln) if len(w) >= 3]
                title_case_ratio = (
                    sum(1 for w in words if w[0].isupper()) / len(words)
                    if words else 0.0
                )
                is_heading = (
                    4 <= len(clean_ln) <= 72
                    and idx + 1 < len(lines)
                    and len(lines[idx + 1].strip()) > 25
                    and re.match(r"^[A-Z][A-Za-z0-9 ,:/()'’–-]+\??$", clean_ln)
                    and not clean_ln.endswith((".", ",", ";"))
                    and (clean_ln.endswith("?") or clean_ln.endswith(":") or (len(words) >= 1 and title_case_ratio >= 0.75))
                )
                if is_heading and (not heading_starts or offset - heading_starts[-1][0] > 700):
                    heading_starts.append((offset, clean_ln.rstrip(":").strip()))
                offset += len(ln) + 1

            if len(heading_starts) >= 2:
                sections: dict[str, str] = {}
                first_pos = heading_starts[0][0]
                if first_pos > 120:
                    sections["Abstract / Overview"] = stripped[:first_pos].strip()
                for idx, (pos, h_title) in enumerate(heading_starts[:8]):
                    end_pos = heading_starts[idx + 1][0] if idx + 1 < min(len(heading_starts), 8) else len(stripped)
                    chunk = stripped[pos:end_pos].strip()
                    sec_label = "Abstract / Overview" if (idx == 0 and not sections) else h_title
                    if sec_label in sections:
                        sections[sec_label] = f"{sections[sec_label]}\n\n{chunk}"
                    else:
                        sections[sec_label] = chunk
                return sections

            # Fallback chunking for dense single-block PDFs without double newlines or headings
            sentences = re.split(r"(?<=[.!?])\s+", " ".join(stripped.split()))
            overview = " ".join(sentences[:5]).strip()
            remainder = " ".join(sentences[5:]).strip()
            if remainder:
                return {
                    "Abstract / Overview": overview,
                    "Body & Experimental Findings": remainder,
                }
            return {"Abstract / Overview": overview or stripped}

        if len(paragraphs) <= 1:
            return {"Abstract / Overview": stripped}
        return {
            "Abstract / Overview": paragraphs[0],
            "Body & Experimental Findings": "\n\n".join(paragraphs[1:]),
        }

    matches.sort(key=lambda x: x[0])
    # Deduplicate overlapping matches
    deduped: list[tuple[int, int, str]] = []
    for m in matches:
        if not deduped or m[0] >= deduped[-1][1] - 2:
            deduped.append(m)

    sections: dict[str, str] = {}
    if deduped[0][0] > 40:
        preamble = text[:deduped[0][0]].strip()
        if preamble:
            sections["Title & Front Matter"] = preamble

    for idx, (_s, content_start, label) in enumerate(deduped):
        content_end = deduped[idx + 1][0] if idx + 1 < len(deduped) else len(text)
        body = text[content_start:content_end].strip()
        if body:
            if label in sections:
                sections[label] = f"{sections[label]}\n\n{body}"
            else:
                sections[label] = body

    return sections


def extract_experimental_details(text: str, sections: dict[str, str]) -> dict[str, Any]:
    """Extract compounds, targets/biomarkers, diseases, cohort/sample size, metrics, and evidence quote."""
    compounds: list[str] = []
    for pat in _COMPOUND_PATTERNS:
        compounds.extend(re.findall(pat, text, flags=re.IGNORECASE))
    compounds = list(dict.fromkeys(c.strip() for c in compounds if c.strip()))

    targets: list[str] = []
    for pat in _TARGET_BIOMARKER_PATTERNS:
        targets.extend(re.findall(pat, text, flags=re.IGNORECASE))
    targets = list(dict.fromkeys(t.strip() for t in targets if t.strip()))

    diseases = [d for d in _DISEASE_TERMS if re.search(rf"\b{re.escape(d)}\b", text, re.IGNORECASE)]

    # Cohort / sample size (e.g., n = 148)
    n_matches = re.findall(r"\bn\s*=\s*(\d{1,6})\b", text, flags=re.IGNORECASE)
    cohort_info = f"n = {', '.join(dict.fromkeys(n_matches[:3]))}" if n_matches else "Not explicitly stated"

    # Quantitative metrics (IC50, EC50, ORR, PFS, AUC, p-value, HR, percentages)
    metric_patterns = [
        r"\b(?:IC50|EC50)\s*(?:=|of)?\s*[0-9.]+\s*(?:nM|uM|µM|pM)\b",
        r"\b(?:ORR|objective response rate)\s*(?:was|of|=)?\s*[0-9.]+%",
        r"\b(?:PFS|progression-free survival)\s*(?:of|was)?\s*[0-9.]+\s*months\b",
        r"\b(?:AUC[^\s=]*)\s*=\s*[0-9,]+\s*[^\s,;)]+",
        r"\bp\s*[=<]\s*0\.\d+\b",
        r"\bHR\s*=\s*0\.\d+\b",
        r"\b[0-9.]+\s*%\s+(?:complete tumor regression|exposure|reduction|editing efficiency)\b",
    ]
    metrics_found: list[str] = []
    for pat in metric_patterns:
        metrics_found.extend(re.findall(pat, text, flags=re.IGNORECASE))
    metrics_found = list(dict.fromkeys(m.strip() for m in metrics_found))

    # Study type classification (prioritize title/background/methods over conclusions/future-work mentions)
    primary_scope = "\n".join(
        [
            text.splitlines()[0] if text.splitlines() else "",
            sections.get("Title & Front Matter", ""),
            sections.get("Background / Introduction", ""),
            sections.get("Methods / Study Design", ""),
        ]
    ).lower()
    low = text.lower()

    def _detect_phase(scope: str) -> str:
        if re.search(r"\bphase\s+(?:iii|3)\b", scope):
            return "Phase III Clinical Trial"
        if re.search(r"\bphase\s+(?:ii|2)\b", scope):
            return "Phase II Clinical Trial"
        if re.search(r"\bphase\s+(?:i|1)\b", scope):
            return "Phase I Clinical Trial"
        return ""

    study_type = _detect_phase(primary_scope) or _detect_phase(low)
    if not study_type:
        if any(k in low for k in ("xenograft", "mice", "beagle", "organoid", "microsomes", "in vitro")):
            study_type = "Preclinical / Translational Study"
        elif any(k in low for k in ("meta-analysis", "systematic review")):
            study_type = "Systematic Review / Meta-Analysis"
        else:
            study_type = "Scientific Article"

    # Best verbatim evidence quote (prefer Results sentence with numeric metric)
    results_txt = sections.get("Results / Findings") or text
    sentences = re.split(r"(?<=[.!?])\s+", results_txt.replace("\n", " "))
    evidence_quote = ""
    for sent in sentences:
        if any(tok in sent for tok in ("%", "p =", "p <", "IC50", "EC50", "ORR", "AUC", "HR =")):
            evidence_quote = sent.strip()
            break
    if not evidence_quote and sentences:
        evidence_quote = sentences[0].strip()

    # Safety / Adverse event cues
    safety_sents = [
        s.strip() for s in sentences
        if any(k in s.lower() for k in ("adverse", "toxicity", "safety", "grade 3", "nausea", "hepatic", "cyp3a4", "off-target"))
    ]

    return {
        "study_type": study_type,
        "compounds": compounds[:10],
        "targets_biomarkers": targets[:12],
        "diseases": list(dict.fromkeys(diseases))[:8],
        "cohort_sample_size": cohort_info,
        "key_metrics": metrics_found[:10],
        "safety_notes": safety_sents[0] if safety_sents else "No major safety flags noted in excerpt.",
        "evidence_quote": evidence_quote[:450],
    }


def parse_pubmed_xml_articles(
    xml_text: str,
    source_label: str = "PubMed",
    license_tier: str = "PubMed Open Metadata",
) -> list[dict[str, Any]]:
    """Parse PubMed/JATS XML into normalized structured research paper records."""
    root = ET.fromstring(xml_text)
    articles: list[dict[str, Any]] = []

    for art_el in root.findall(".//PubmedArticle"):
        pmid = (art_el.findtext(".//MedlineCitation/PMID") or "").strip()
        title = "".join(art_el.find(".//ArticleTitle").itertext()).strip() if art_el.find(".//ArticleTitle") is not None else "Untitled Article"
        journal = (art_el.findtext(".//Journal/Title") or "PubMed Indexed Journal").strip()

        year = (art_el.findtext(".//PubDate/Year") or art_el.findtext(".//PubDate/MedlineDate") or "2026").strip()[:4]
        month = (art_el.findtext(".//PubDate/Month") or "01").strip()
        day = (art_el.findtext(".//PubDate/Day") or "01").strip()
        pub_date = f"{year}-{month.zfill(2) if month.isdigit() else month}-{day.zfill(2) if day.isdigit() else day}"

        author_names: list[str] = []
        for a in art_el.findall(".//AuthorList/Author"):
            fore = (a.findtext("ForeName") or "").strip()
            last = (a.findtext("LastName") or "").strip()
            coll = (a.findtext("CollectiveName") or "").strip()
            full = f"{fore} {last}".strip() or coll
            if full:
                author_names.append(full)

        keywords = [kw.text.strip() for kw in art_el.findall(".//KeywordList/Keyword") if kw.text and kw.text.strip()]
        doi = ""
        for aid in art_el.findall(".//ArticleIdList/ArticleId"):
            if aid.attrib.get("IdType") == "doi" and aid.text:
                doi = aid.text.strip()

        abs_parts: list[str] = []
        for abs_el in art_el.findall(".//Abstract/AbstractText"):
            lbl = abs_el.attrib.get("Label", "").strip()
            body = "".join(abs_el.itertext()).strip()
            if body:
                abs_parts.append(f"{lbl}: {body}" if lbl else body)

        full_text = f"{title}\n\n" + "\n\n".join(abs_parts)
        redacted_text, redactions = redact_proprietary_research_text(full_text)
        sections = segment_sections(redacted_text)
        experimental = extract_experimental_details(redacted_text, sections)

        if not keywords:
            keywords = list(dict.fromkeys(experimental["targets_biomarkers"] + experimental["compounds"] + experimental["diseases"]))[:8]

        paper_id = f"PMID:{pmid}" if pmid else f"XML-{abs(hash(title)) % 1000000}"
        articles.append({
            "paper_id": paper_id,
            "pmid_or_doi": doi or paper_id,
            "title": title,
            "authors": ", ".join(author_names) or "Authors Listed in XML",
            "journal": journal,
            "publication_date": pub_date,
            "source_type": source_label,
            "format": "XML (PubMed)",
            "license_tier": license_tier,
            "keywords": keywords,
            "sections": sections,
            "experimental": experimental,
            "redacted_text": redacted_text,
            "redaction_count": redactions,
            "char_count": len(redacted_text),
        })

    return articles


def parse_generic_xml_article(raw_xml: str, filename: str) -> list[dict[str, Any]]:
    """Parse PubMed XML or fallback JATS/BioC/generic XML scientific articles."""
    if "<PubmedArticle" in raw_xml:
        parsed = parse_pubmed_xml_articles(raw_xml, source_label="Uploaded XML", license_tier="Uploaded / Check Agreement")
        if parsed:
            return parsed

    root = ET.fromstring(raw_xml)
    title = (
        root.findtext(".//article-title")
        or root.findtext(".//title")
        or Path(filename).stem.replace("_", " ").title()
    ).strip()
    text_body = "\n\n".join(t.strip() for t in root.itertext() if t and t.strip())
    return [build_paper_record(
        raw_text=text_body,
        filename=filename,
        title=title,
        source_type="Uploaded XML",
        fmt="XML",
        license_tier="Uploaded / Check Agreement",
    )]


def build_paper_record(
    raw_text: str,
    filename: str,
    title: str = "",
    authors: str = "",
    journal: str = "",
    publication_date: str = "",
    doi_or_id: str = "",
    keywords: list[str] | None = None,
    source_type: str = "Uploaded PDF / Document",
    fmt: str = "PDF",
    license_tier: str = "Internal / Check License",
) -> dict[str, Any]:
    """Normalize plain text extracted from PDF, bioRxiv, or internal reports into a paper record."""
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    detected_title = title
    if not detected_title:
        for ln in lines[:6]:
            m = re.match(r"(?i)^Title\s*:\s*(.+)$", ln)
            if m:
                detected_title = m.group(1).strip()
                break
        if not detected_title and lines:
            detected_title = lines[0][:180]
    if not detected_title:
        detected_title = Path(filename).stem.replace("_", " ").title()

    redacted_text, redactions = redact_proprietary_research_text(raw_text)
    sections = segment_sections(redacted_text)
    experimental = extract_experimental_details(redacted_text, sections)

    kw_list = keywords or list(dict.fromkeys(
        experimental["targets_biomarkers"] + experimental["compounds"] + experimental["diseases"]
    ))[:8]

    pid = doi_or_id or Path(filename).stem
    return {
        "paper_id": pid,
        "pmid_or_doi": doi_or_id or pid,
        "title": detected_title,
        "authors": authors or "Extracted / Internal Authors",
        "journal": journal or source_type,
        "publication_date": publication_date or "2026-11-01",
        "source_type": source_type,
        "format": fmt,
        "license_tier": license_tier,
        "keywords": kw_list,
        "sections": sections,
        "experimental": experimental,
        "redacted_text": redacted_text,
        "redaction_count": redactions,
        "char_count": len(redacted_text),
    }


def parse_uploaded_paper(filename: str, raw_bytes: bytes) -> list[dict[str, Any]]:
    """Parse an uploaded PDF, XML, TXT, or Markdown research document."""
    ext = Path(filename).suffix.lower()
    if ext == ".xml":
        xml_str = raw_bytes.decode("utf-8", errors="replace")
        return parse_generic_xml_article(xml_str, filename=filename)

    text = extract_text(raw_bytes, filename)
    if not text.strip():
        raise ValueError(f"No readable text could be extracted from {filename}.")
    fmt = ext.lstrip(".").upper() or "TEXT"
    return [build_paper_record(raw_text=text, filename=filename, fmt=fmt)]
