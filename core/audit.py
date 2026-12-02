from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
import uuid

from core.vector_db import (
    COLLECTION_AUDIT_EVENTS,
    delete_records,
    get_records,
    upsert_records,
)


@dataclass
class AuditEvent:
    timestamp_utc: str
    module: str
    action: str
    actor_role: str
    target: str
    status: str
    details: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_MODULE_LOG_ALIASES: dict[str, tuple[str, ...]] = {
    "loan": ("loan", "loan_processing"),
}


def _migrate_legacy_audit_logs_once() -> None:
    from core.config import DATA_DIR
    log_dir = DATA_DIR / "audit_logs"
    if not log_dir.is_dir():
        return
    jsonl_files = sorted(log_dir.glob("*.jsonl"))
    if not jsonl_files:
        return

    ids: list[str] = []
    docs: list[str] = []
    metas: list[dict[str, Any]] = []
    embeds: list[str] = []
    for jf in jsonl_files:
        for idx, line in enumerate(jf.read_text(encoding="utf-8", errors="ignore").splitlines()):
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
                mod = str(ev.get("module") or jf.stem)
                eid = f"legacy::{mod}::{idx}::{uuid.uuid4().hex[:8]}"
                ids.append(eid)
                docs.append(json.dumps(ev, ensure_ascii=False, default=str))
                embeds.append(f"{mod} {ev.get('action', '')} {ev.get('target', '')} {ev.get('status', '')}")
                metas.append({
                    "module": mod,
                    "action": str(ev.get("action", "")),
                    "actor_role": str(ev.get("actor_role", "")),
                    "status": str(ev.get("status", "")),
                    "timestamp_utc": str(ev.get("timestamp_utc", "")),
                })
            except json.JSONDecodeError:
                continue
        try:
            jf.unlink()
        except Exception:
            pass

    if ids:
        upsert_records(
            COLLECTION_AUDIT_EVENTS,
            ids=ids,
            documents=docs,
            metadatas=metas,
            texts_to_embed=embeds,
            prefer_gemini=False,
            base_dir=None,
        )


class AuditLogger:
    """Reusable cross-module audit logger persisted in ChromaDB (or custom JSONL path when provided)."""

    def __init__(self, module: str, log_path: Path | None = None):
        self.module = module
        self.events: list[AuditEvent] = []
        self.log_path = log_path

    def record(
        self,
        action: str,
        actor_role: str = "System",
        target: str = "",
        status: str = "SUCCESS",
        details: dict[str, Any] | None = None,
        persist: bool = True,
    ) -> AuditEvent:
        event = AuditEvent(
            timestamp_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            module=self.module,
            action=action,
            actor_role=actor_role,
            target=target,
            status=status,
            details=details or {},
        )
        self.events.append(event)
        if persist:
            if self.log_path is not None:
                self.log_path.parent.mkdir(parents=True, exist_ok=True)
                with self.log_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(event.to_dict(), ensure_ascii=False, default=str) + "\n")
            else:
                payload = event.to_dict()
                upsert_records(
                    COLLECTION_AUDIT_EVENTS,
                    ids=[f"aud-{uuid.uuid4().hex[:12]}"],
                    documents=[json.dumps(payload, ensure_ascii=False, default=str)],
                    metadatas=[{
                        "module": str(self.module),
                        "action": str(action),
                        "actor_role": str(actor_role),
                        "status": str(status),
                        "timestamp_utc": event.timestamp_utc,
                    }],
                    texts_to_embed=[f"{self.module} {action} {target} {status}"],
                    prefer_gemini=False,
                    base_dir=None,
                )
        return event

    def to_dicts(self) -> list[dict[str, Any]]:
        return [e.to_dict() for e in self.events]


def read_audit_events(
    module: str | None = None,
    log_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Read persisted audit events from ChromaDB (or custom JSONL directory when log_dir is passed)."""
    if log_dir is not None:
        if not log_dir.is_dir():
            return []
        if module:
            names = _MODULE_LOG_ALIASES.get(module, (module,))
            paths = [log_dir / f"{name}.jsonl" for name in names if (log_dir / f"{name}.jsonl").is_file()]
        else:
            paths = sorted(log_dir.glob("*.jsonl"))

        events: list[dict[str, Any]] = []
        for path in paths:
            for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        events.sort(key=lambda item: item.get("timestamp_utc", ""), reverse=True)
        return events

    _migrate_legacy_audit_logs_once()
    where = None
    if module:
        names = _MODULE_LOG_ALIASES.get(module, (module,))
        where = {"module": names[0]} if len(names) == 1 else {"module": {"$in": list(names)}}

    res = get_records(COLLECTION_AUDIT_EVENTS, where=where, include=["documents"], base_dir=None)
    events = []
    for doc_txt in res.get("documents") or []:
        if not doc_txt:
            continue
        try:
            events.append(json.loads(doc_txt))
        except Exception:
            continue
    events.sort(key=lambda item: item.get("timestamp_utc", ""), reverse=True)
    return events


def clear_audit_events(
    module: str | None = None,
    log_dir: Path | None = None,
) -> int:
    """Delete persisted audit events from ChromaDB (or custom JSONL directory when log_dir is passed)."""
    if log_dir is not None:
        if not log_dir.is_dir():
            return 0
        if module:
            names = _MODULE_LOG_ALIASES.get(module, (module,))
            paths = [log_dir / f"{name}.jsonl" for name in names if (log_dir / f"{name}.jsonl").is_file()]
        else:
            paths = sorted(log_dir.glob("*.jsonl"))

        removed = 0
        for path in paths:
            path.unlink()
            removed += 1
        return removed

    where = None
    if module:
        names = _MODULE_LOG_ALIASES.get(module, (module,))
        where = {"module": names[0]} if len(names) == 1 else {"module": {"$in": list(names)}}
    return delete_records(COLLECTION_AUDIT_EVENTS, where=where, base_dir=None)
