"""Municipal knowledge base document & batch ingestion (PDF, TXT, MD, CSV, JSON, ZIP)."""

import csv
import io
import json
from pathlib import Path, PurePosixPath
import sys
from typing import Any
import uuid
import zipfile

_PARENT_ROOT = Path(__file__).resolve().parents[2]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.document_loader import extract_text


def _infer_department(text: str, default_department: str) -> str:
    if default_department and default_department != "Auto-Detect":
        return default_department
    low = (text or "").lower()
    if any(k in low for k in ("snap", "food", "utility", "liheap", "childcare", "senior", "welfare", "benefit")):
        return "Social Services"
    if any(k in low for k in ("housing", "tenant", "eviction", "rent", "section 8", "waitlist", "lease")):
        return "Housing"
    if any(k in low for k in ("permit", "zoning", "building", "renovation", "solar", "license", "festival")):
        return "Permits"
    return "Social Services"


def _parse_single_kb_file(filename: str, data: bytes, default_department: str) -> list[dict[str, Any]]:
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        decoded = data.decode("utf-8", errors="replace")
        reader = csv.DictReader(io.StringIO(decoded))
        articles: list[dict[str, Any]] = []
        for row in reader:
            content = (row.get("content") or row.get("body") or row.get("answer") or "").strip()
            title = (row.get("title") or row.get("topic") or filename).strip()
            if not content:
                continue
            dept = row.get("department") or _infer_department(f"{title} {content}", default_department)
            articles.append({
                "kb_id": (row.get("kb_id") or f"KB-{uuid.uuid4().hex[:6].upper()}").strip(),
                "department": dept,
                "category": (row.get("category") or "Uploaded CSV Policy").strip(),
                "title": title,
                "content": content,
                "sla_hours": int(row.get("sla_hours") or 48),
            })
        return articles

    if ext == ".json":
        payload = json.loads(data.decode("utf-8", errors="replace"))
        rows = payload if isinstance(payload, list) else [payload]
        articles = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            content = str(row.get("content") or row.get("body") or "").strip()
            if not content:
                continue
            title = str(row.get("title") or filename).strip()
            articles.append({
                "kb_id": str(row.get("kb_id") or f"KB-{uuid.uuid4().hex[:6].upper()}"),
                "department": str(row.get("department") or _infer_department(f"{title} {content}", default_department)),
                "category": str(row.get("category") or "Uploaded JSON Policy"),
                "title": title,
                "content": content,
                "sla_hours": int(row.get("sla_hours") or 48),
            })
        return articles

    text = extract_text(data, filename=filename).strip()
    if not text:
        return []
    first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), Path(filename).stem)
    return [{
        "kb_id": f"KB-{uuid.uuid4().hex[:6].upper()}",
        "department": _infer_department(text, default_department),
        "category": f"Uploaded {ext.lstrip('.').upper() or 'Document'}",
        "title": first_line[:110],
        "content": text,
        "sla_hours": 48,
    }]


def parse_uploaded_kb_files(uploaded_files: list[Any], default_department: str = "Auto-Detect") -> list[dict[str, Any]]:
    """Parse uploaded PDF/TXT/MD/CSV/JSON or ZIP municipal policy bundles with Zip-Slip protection."""
    parsed: list[dict[str, Any]] = []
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
                    if ext not in {".pdf", ".txt", ".md", ".csv", ".json"}:
                        continue
                    parsed.extend(_parse_single_kb_file(rel_parts[-1], zf.read(info), default_department))
        else:
            parsed.extend(_parse_single_kb_file(name, data, default_department))

    if not parsed:
        raise ValueError("No readable municipal policy articles found in the uploaded files.")
    return parsed
