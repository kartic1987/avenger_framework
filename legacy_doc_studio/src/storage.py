"""Workspace persistence, stakeholder feedback log, and audit helper for Legacy Doc Studio."""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from typing import Any

_APP_ROOT = Path(__file__).resolve().parents[1]
_PARENT_ROOT = _APP_ROOT.parent
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.audit import AuditLogger


def _workspaces_dir(base_dir: Path | None = None) -> Path:
    d = base_dir if base_dir is not None else (_APP_ROOT / "data" / "workspaces")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _slugify(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", name.strip().lower()).strip("-")
    return cleaned or "workspace"


def save_workspace(bundle: dict[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    """Persist an analyzed repository bundle to disk and return saved metadata."""
    wdir = _workspaces_dir(base_dir)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    ws_id = bundle.get("workspace_id") or f"{_slugify(bundle.get('repo_name', 'repo'))}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    saved = {
        **bundle,
        "workspace_id": ws_id,
        "saved_at_utc": now,
    }
    path = wdir / f"{ws_id}.json"
    path.write_text(json.dumps(saved, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return saved


def list_workspaces(base_dir: Path | None = None) -> list[dict[str, Any]]:
    """Return saved workspace summaries ordered newest first."""
    wdir = _workspaces_dir(base_dir)
    records: list[dict[str, Any]] = []
    for fpath in wdir.glob("*.json"):
        try:
            data = json.loads(fpath.read_text(encoding="utf-8"))
            records.append(data)
        except Exception:
            continue
    records.sort(key=lambda r: r.get("saved_at_utc", ""), reverse=True)
    return records


def load_workspace(workspace_id: str, base_dir: Path | None = None) -> dict[str, Any] | None:
    path = _workspaces_dir(base_dir) / f"{workspace_id}.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def record_feedback(
    workspace_id: str,
    target_id: str,
    rating: int,
    comment: str = "",
    stakeholder_role: str = "Developer",
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Append stakeholder usefulness feedback (rating 0=thumbs down, 1=thumbs up) for a module or Q&A."""
    wdir = _workspaces_dir(base_dir)
    fb_path = wdir / "feedback.jsonl"
    entry = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "workspace_id": workspace_id,
        "target_id": target_id,
        "rating": int(rating),
        "comment": comment.strip(),
        "stakeholder_role": stakeholder_role,
    }
    with fb_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def list_feedback(workspace_id: str | None = None, base_dir: Path | None = None) -> list[dict[str, Any]]:
    fb_path = _workspaces_dir(base_dir) / "feedback.jsonl"
    if not fb_path.is_file():
        return []
    entries: list[dict[str, Any]] = []
    for line in fb_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
            if workspace_id is None or item.get("workspace_id") == workspace_id:
                entries.append(item)
        except Exception:
            continue
    entries.reverse()
    return entries


def log_studio_event(
    action: str,
    actor_role: str,
    target: str,
    status: str = "SUCCESS",
    details: dict[str, Any] | None = None,
) -> None:
    AuditLogger(module="legacy_doc_studio").record(
        action=action,
        actor_role=actor_role,
        target=target,
        status=status,
        details=details or {},
    )
