"""Plugin registry and scaffolding utilities for `apps/*` Reflex studios."""

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import shutil

from core.config import PROJECT_ROOT

APPS_DIR = PROJECT_ROOT / "apps"
TEMPLATES_DIR = PROJECT_ROOT / "templates"


@dataclass
class StudioManifest:
    studio_id: str
    title: str
    subtitle: str
    app_name: str
    frontend_port: int
    backend_port: int
    secret_key: str
    directory: str

    def to_dict(self) -> dict:
        return asdict(self)


def discover_studios(apps_dir: Path | None = None) -> list[StudioManifest]:
    """Scan `apps/*/studio.json` and return all registered Reflex studio plugins."""
    root = Path(apps_dir) if apps_dir is not None else APPS_DIR
    if not root.is_dir():
        return []
    manifests: list[StudioManifest] = []
    for sub in sorted(root.iterdir()):
        manifest_file = sub / "studio.json"
        if not (sub.is_dir() and manifest_file.is_file()):
            continue
        data = json.loads(manifest_file.read_text(encoding="utf-8"))
        manifests.append(
            StudioManifest(
                studio_id=str(data.get("studio_id") or sub.name),
                title=str(data.get("title") or sub.name.replace("_", " ").title()),
                subtitle=str(data.get("subtitle") or "AI Studio"),
                app_name=str(data.get("app_name") or f"{sub.name}_app"),
                frontend_port=int(data.get("frontend_port", 8500)),
                backend_port=int(data.get("backend_port", 8501)),
                secret_key=str(data.get("secret_key") or f"{sub.name}-local-session-key"),
                directory=str(sub),
            )
        )
    manifests.sort(key=lambda m: (m.frontend_port, m.studio_id))
    return manifests


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9_]+", "_", (value or "").strip().lower()).strip("_")
    if not slug or not slug[0].isalpha():
        raise ValueError(f"Invalid studio identifier '{value}'; use lowercase letters, digits, and underscores.")
    return slug


def scaffold_studio(
    studio_id: str,
    title: str,
    subtitle: str = "Modular Reflex AI Studio",
    frontend_port: int = 8510,
    apps_dir: Path | None = None,
    template_dir: Path | None = None,
) -> Path:
    """Create a new pluggable Reflex studio under `apps/<studio_id>` from `templates/starter_studio`."""
    sid = _slugify(studio_id)
    app_name = f"{sid}_app"
    backend_port = frontend_port + 1
    secret_key = f"{sid}-local-session-key"

    dest_root = (Path(apps_dir) if apps_dir is not None else APPS_DIR) / sid
    src_tmpl = Path(template_dir) if template_dir is not None else (TEMPLATES_DIR / "starter_studio")
    if dest_root.exists():
        raise FileExistsError(f"Studio directory already exists: {dest_root}")
    if not src_tmpl.is_dir():
        raise FileNotFoundError(f"Starter template not found: {src_tmpl}")

    dest_root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src_tmpl / "starter_app", dest_root / app_name)

    replacements = {
        "__STUDIO_ID__": sid,
        "__TITLE__": title,
        "__SUBTITLE__": subtitle,
        "__APP_NAME__": app_name,
        "__FRONTEND_PORT__": str(frontend_port),
        "__BACKEND_PORT__": str(backend_port),
        "__SECRET_KEY__": secret_key,
    }

    # Rename entrypoint starter_app.py -> <app_name>.py
    old_entry = dest_root / app_name / "starter_app.py"
    new_entry = dest_root / app_name / f"{app_name}.py"
    if old_entry.is_file():
        old_entry.rename(new_entry)

    # Render template text files
    for root_file in ("studio.json", "rxconfig.py", "run.bat", "README.md"):
        tmpl_file = src_tmpl / root_file
        if tmpl_file.is_file():
            content = tmpl_file.read_text(encoding="utf-8")
            for k, v in replacements.items():
                content = content.replace(k, v)
            (dest_root / root_file).write_text(content, encoding="utf-8")

    for py_file in (dest_root / app_name).glob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        for k, v in replacements.items():
            content = content.replace(k, v)
        py_file.write_text(content, encoding="utf-8")

    # Sync shared pastel-frosted stylesheet cleanly
    from shared_ui.styles import sync_shared_theme

    sync_shared_theme(dest_root)
    return dest_root
