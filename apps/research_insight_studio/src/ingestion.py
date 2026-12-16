"""Multi-source scientific literature ingestion: PubMed API, bioRxiv API, PDF/XML/ZIP uploads, and synthetic R&D demo."""

from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path, PurePosixPath
from typing import Any
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from .parsers import build_paper_record, parse_pubmed_xml_articles, parse_uploaded_paper
from .sample_papers import SAMPLE_INTERNAL_AND_PREPRINT_DOCS, SAMPLE_PUBMED_XML


def ingest_demo_literature() -> list[dict[str, Any]]:
    """Load the synthetic multi-source pharmaceutical R&D paper corpus (PubMed XML + bioRxiv + Internal)."""
    papers = parse_pubmed_xml_articles(
        SAMPLE_PUBMED_XML,
        source_label="PubMed (Synthetic Demo)",
        license_tier="Open Access Demo",
    )
    for item in SAMPLE_INTERNAL_AND_PREPRINT_DOCS:
        kw = [k.strip() for k in item.get("keywords", "").split(",") if k.strip()]
        papers.append(
            build_paper_record(
                raw_text=item["text"],
                filename=item["filename"],
                authors=item["authors"],
                journal=item["source_type"],
                publication_date=item["publication_date"],
                doi_or_id=item["doi_or_id"],
                keywords=kw,
                source_type=item["source_type"],
                fmt="Preprint/Text",
                license_tier=item["license_tier"],
            )
        )
    return papers


SORT_OPTIONS = {
    "Relevance": "relevance",
    "Most recent (publication date)": "pub_date",
}


def _normalize_sort_by(sort_by: str) -> str:
    val = (sort_by or "relevance").strip().lower()
    if val in ("pub_date", "date", "most recent", "most recent (publication date)", "newest"):
        return "pub_date"
    return "relevance"


def ingest_from_pubmed_query(query: str, max_results: int = 5, sort_by: str = "relevance") -> list[dict[str, Any]]:
    """Query live NCBI PubMed E-utilities (esearch + efetch XML) and parse articles."""
    q = (query or "").strip()
    if not q:
        raise ValueError("Enter a PubMed search query (e.g. KRAS G12C inhibitor).")

    sort_mode = _normalize_sort_by(sort_by)
    esearch_url = (
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?"
        + urllib.parse.urlencode({"db": "pubmed", "term": q, "retmax": int(max_results), "retmode": "json", "sort": sort_mode})
    )
    try:
        req = urllib.request.Request(esearch_url, headers={"User-Agent": "LifeSciInsightStudio/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            search_data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
        raise RuntimeError(f"Could not reach PubMed API: {exc}") from exc

    pmids = (search_data.get("esearchresult") or {}).get("idlist") or []
    if not pmids:
        raise ValueError(f"No PubMed articles found for '{q}'.")

    efetch_url = (
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?"
        + urllib.parse.urlencode({"db": "pubmed", "id": ",".join(pmids), "retmode": "xml"})
    )
    try:
        req2 = urllib.request.Request(efetch_url, headers={"User-Agent": "LifeSciInsightStudio/1.0"})
        with urllib.request.urlopen(req2, timeout=20) as resp2:
            xml_text = resp2.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
        raise RuntimeError(f"Failed fetching PubMed XML details: {exc}") from exc

    papers = parse_pubmed_xml_articles(xml_text, source_label="PubMed Live API", license_tier="PubMed Public Abstract")
    if not papers:
        raise ValueError("PubMed XML response contained no readable article abstracts.")
    rank = {f"PMID:{pid}": idx for idx, pid in enumerate(pmids)}
    papers.sort(key=lambda p: rank.get(str(p.get("paper_id", "")), len(rank)))
    return papers


def _fetch_biorxiv_page(start_iso: str, end_iso: str, cursor: int) -> dict[str, Any]:
    api_url = f"https://api.biorxiv.org/details/biorxiv/{start_iso}/{end_iso}/{int(cursor)}/json"
    req = urllib.request.Request(api_url, headers={"User-Agent": "LifeSciInsightStudio/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ingest_from_biorxiv_query(
    query: str,
    max_results: int = 5,
    days_back: int = 30,
    sort_by: str = "relevance",
) -> list[dict[str, Any]]:
    """Query live bioRxiv preprint API over recent days, filter matching preprints, and rank by sort_by."""
    q = (query or "").strip().lower()
    if not q:
        raise ValueError("Enter a keyword to search recent bioRxiv preprints (e.g. CRISPR, oncology, lipid).")

    sort_mode = _normalize_sort_by(sort_by)
    end_dt = datetime.now(timezone.utc).date()
    start_dt = end_dt - timedelta(days=max(7, int(days_back)))
    start_iso, end_iso = start_dt.isoformat(), end_dt.isoformat()

    try:
        payload = _fetch_biorxiv_page(start_iso, end_iso, cursor=0)
        collection = list(payload.get("collection") or [])
        messages = payload.get("messages") or []
        total_avail = int((messages[0] or {}).get("total", len(collection))) if messages else len(collection)
        if sort_mode == "pub_date" and total_avail > len(collection):
            tail_cursor = ((total_avail - 1) // 100) * 100
            if tail_cursor > 0:
                tail_payload = _fetch_biorxiv_page(start_iso, end_iso, cursor=tail_cursor)
                collection.extend(tail_payload.get("collection") or [])
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
        raise RuntimeError(f"Could not reach bioRxiv API: {exc}") from exc

    tokens = [t for t in q.split() if len(t) >= 2] or [q]
    scored_items: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    seen_dois: set[str] = set()
    for item in collection:
        doi = str(item.get("doi", ""))
        if doi and doi in seen_dois:
            continue
        title_low = str(item.get("title", "")).lower()
        abs_low = str(item.get("abstract", "")).lower()
        cat_low = str(item.get("category", "")).lower()
        blob = f"{title_low} {abs_low} {cat_low}"
        if not any(tok in blob for tok in tokens):
            continue
        if doi:
            seen_dois.add(doi)

        # Weight title matches higher than abstract-only hits for relevance ranking
        score = sum((3 if tok in title_low else 0) + (1 if tok in blob else 0) for tok in tokens)
        date_str = str(item.get("date", end_iso))
        sort_key = (date_str, score) if sort_mode == "pub_date" else (score, date_str)
        scored_items.append((sort_key, item))

    scored_items.sort(key=lambda pair: pair[0], reverse=True)
    matched: list[dict[str, Any]] = []
    for _, item in scored_items[: int(max_results)]:
        abstract_txt = f"Title: {item.get('title', '')}\n\nAbstract\n{item.get('abstract', '')}"
        matched.append(
            build_paper_record(
                raw_text=abstract_txt,
                filename=f"biorxiv_{item.get('doi', 'preprint').replace('/', '_')}.txt",
                title=str(item.get("title", "bioRxiv Preprint")),
                authors=str(item.get("authors", "")),
                journal=f"bioRxiv ({item.get('category', 'Preprint')})",
                publication_date=str(item.get("date", end_iso)),
                doi_or_id=f"bioRxiv:{item.get('doi', '')}",
                keywords=[str(item.get("category", "Preprint"))],
                source_type="bioRxiv Live API",
                fmt="Preprint JSON/Text",
                license_tier=str(item.get("license") or "bioRxiv Preprint License"),
            )
        )

    if not matched:
        raise ValueError(f"No recent bioRxiv preprints matched '{query}' in the last {days_back} days.")
    return matched


def ingest_uploaded_files_or_zip(uploaded_files: list[Any]) -> list[dict[str, Any]]:
    """Ingest uploaded PDF, XML, TXT/MD papers or ZIP batches cleanly with Zip-Slip protection."""
    all_papers: list[dict[str, Any]] = []
    for uf in uploaded_files:
        name = uf.name
        data = uf.getvalue()
        if Path(name).suffix.lower() == ".zip":
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    rel_parts = [p for p in PurePosixPath(info.filename.replace("\\", "/")).parts if p not in ("", ".")]
                    if not rel_parts or ".." in rel_parts or ":" in rel_parts[0]:
                        raise ValueError(f"Unsafe ZIP entry path rejected: {info.filename}")
                    ext = Path(rel_parts[-1]).suffix.lower()
                    if ext not in {".pdf", ".xml", ".txt", ".md"}:
                        continue
                    all_papers.extend(parse_uploaded_paper(rel_parts[-1], zf.read(info)))
        else:
            all_papers.extend(parse_uploaded_paper(name, data))

    if not all_papers:
        raise ValueError("No supported research articles (PDF, XML, TXT, MD) were found in the upload.")
    return all_papers
