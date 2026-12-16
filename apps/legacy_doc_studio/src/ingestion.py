"""Repository ingestion: GitHub URL (with commit metadata), ZIP archive upload, and Demo repo."""

import io
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from .parsers import EXTENSION_LANGUAGE_MAP, build_dependency_graph, parse_source_file
from .sample_repo import SAMPLE_COMMIT_HISTORY, SAMPLE_REPO_FILES

IGNORED_DIRS = frozenset({
    ".git", ".svn", ".hg", "node_modules", "__pycache__", ".venv", "venv",
    "target", "build", "dist", "out", "bin", "obj", ".idea", ".vscode",
    ".gradle", ".mvn",
})

ALLOWED_EXTENSIONS = frozenset(EXTENSION_LANGUAGE_MAP.keys()) | {".sh", ".bat", ".gradle", ".pom", ".cfg", ".ini"}
MAX_FILE_BYTES = 512 * 1024  # 512 KB per file guard for legacy large repos
MAX_FILES_DEFAULT = 250


def parse_github_url(url: str) -> dict[str, str]:
    """Normalize a GitHub repository URL into clone URL, owner, repo, optional branch & subdir."""
    raw = (url or "").strip()
    if not raw:
        raise ValueError("Please enter a GitHub repository URL.")
    if not raw.startswith(("https://", "http://")):
        raise ValueError("GitHub URL must start with https:// or http://.")

    parsed = urllib.parse.urlparse(raw)
    if parsed.netloc.lower() not in {"github.com", "www.github.com"}:
        raise ValueError("URL must point to github.com (e.g. https://github.com/owner/repo).")

    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) < 2:
        raise ValueError("Invalid GitHub URL. Expected https://github.com/<owner>/<repo>.")

    owner = parts[0]
    repo = parts[1][:-4] if parts[1].endswith(".git") else parts[1]
    if not re.fullmatch(r"[A-Za-z0-9._-]+", owner) or not re.fullmatch(r"[A-Za-z0-9._-]+", repo):
        raise ValueError("GitHub owner or repository name contains invalid characters.")

    branch = ""
    subdir = ""
    if len(parts) >= 4 and parts[2] == "tree":
        branch = parts[3]
        if len(parts) > 4:
            subdir = "/".join(parts[4:])

    return {
        "owner": owner,
        "repo": repo,
        "clone_url": f"https://github.com/{owner}/{repo}.git",
        "branch": branch,
        "subdir": subdir,
    }


def safe_extract_zip_bytes(
    zip_bytes: bytes,
    dest_dir: Path,
    strip_single_root: bool = True,
) -> Path:
    """Safely extract a ZIP payload with Zip-Slip path traversal protection."""
    dest_root = dest_dir.resolve()
    dest_root.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        members = zf.infolist()
        if not members:
            raise ValueError("The uploaded ZIP archive is empty.")

        # Detect optional single top-level directory (e.g., repo-main/)
        top_dirs: set[str] = set()
        for info in members:
            posix = PurePosixPath(info.filename.replace("\\", "/"))
            clean_parts = [p for p in posix.parts if p not in ("", ".")]
            if not clean_parts:
                continue
            top_dirs.add(clean_parts[0])

        strip_prefix = len(top_dirs) == 1 and strip_single_root and any(
            len([p for p in PurePosixPath(m.filename.replace("\\", "/")).parts if p not in ("", ".")]) > 1
            for m in members
        )

        for info in members:
            if info.is_dir():
                continue
            rel_parts = [p for p in PurePosixPath(info.filename.replace("\\", "/")).parts if p not in ("", ".")]
            if not rel_parts:
                continue
            if any(part == ".." for part in rel_parts) or ":" in rel_parts[0]:
                raise ValueError(f"Unsafe ZIP entry path rejected: {info.filename}")

            if strip_prefix and len(rel_parts) > 1:
                rel_parts = rel_parts[1:]

            if any(part in IGNORED_DIRS for part in rel_parts):
                continue

            target_path = (dest_root / Path(*rel_parts)).resolve()
            if not target_path.is_relative_to(dest_root):
                raise ValueError(f"Unsafe ZIP extraction path rejected: {info.filename}")

            target_path.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target_path.open("wb") as dst:
                shutil.copyfileobj(src, dst)

    return dest_root


def _read_git_commits(repo_dir: Path, limit: int = 25) -> list[dict[str, Any]]:
    try:
        proc = subprocess.run(
            [
                "git", "-C", str(repo_dir), "log",
                f"-n{limit}", "--date=short",
                "--pretty=format:__COMMIT__%h|%an|%ad|%s", "--name-only",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode != 0:
            return []
    except Exception:
        return []

    commits: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in proc.stdout.splitlines():
        if line.startswith("__COMMIT__"):
            if current is not None:
                commits.append(current)
            payload = line[len("__COMMIT__"):]
            parts = payload.split("|", 3)
            if len(parts) == 4:
                current = {
                    "commit": parts[0],
                    "author": parts[1],
                    "date": parts[2],
                    "message": parts[3],
                    "files_changed": [],
                }
            else:
                current = None
        elif current is not None and line.strip():
            current["files_changed"].append(line.strip())
    if current is not None:
        commits.append(current)
    return commits


def _collect_parsed_files_from_dir(
    root_dir: Path,
    max_files: int = MAX_FILES_DEFAULT,
    progress_cb: Callable[[float, str], None] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    candidates: list[Path] = []
    skipped = {"ignored_ext_or_dir": 0, "oversized": 0, "binary_decode_error": 0, "truncated_limit": 0}

    for path in sorted(root_dir.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root_dir).parts
        if any(part in IGNORED_DIRS for part in rel_parts):
            skipped["ignored_ext_or_dir"] += 1
            continue
        if path.suffix.lower() not in ALLOWED_EXTENSIONS and path.name.lower() not in {"readme", "dockerfile", "makefile"}:
            skipped["ignored_ext_or_dir"] += 1
            continue
        if path.stat().st_size > MAX_FILE_BYTES:
            skipped["oversized"] += 1
            continue
        candidates.append(path)

    if len(candidates) > max_files:
        skipped["truncated_limit"] = len(candidates) - max_files
        candidates = candidates[:max_files]

    parsed_files: list[dict[str, Any]] = []
    total = max(1, len(candidates))
    for idx, fpath in enumerate(candidates, start=1):
        rel = fpath.relative_to(root_dir).as_posix()
        if progress_cb:
            progress_cb(0.2 + 0.4 * (idx / total), f"Parsing {rel} ({idx}/{len(candidates)})...")
        try:
            raw = fpath.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            try:
                raw = fpath.read_text(encoding="latin-1")
            except Exception:
                skipped["binary_decode_error"] += 1
                continue
        if "\x00" in raw:
            skipped["binary_decode_error"] += 1
            continue
        parsed_files.append(parse_source_file(rel, raw))

    return parsed_files, skipped


def ingest_from_demo_repo(
    progress_cb: Callable[[float, str], None] | None = None,
) -> dict[str, Any]:
    """Ingest the built-in multi-language legacy banking demo repository."""
    if progress_cb:
        progress_cb(0.25, "Parsing built-in Java, COBOL, and PL/SQL demo modules...")
    parsed_files = [parse_source_file(path, text) for path, text in SAMPLE_REPO_FILES.items()]
    dep_graph = build_dependency_graph(parsed_files)
    return {
        "repo_name": "corebank-legacy-settlement (Synthetic Demo)",
        "source_type": "Synthetic Demo Repository",
        "source_ref": "built-in://corebank-legacy-settlement",
        "files": parsed_files,
        "dependency_graph": dep_graph,
        "commits": SAMPLE_COMMIT_HISTORY,
        "skipped": {"ignored_ext_or_dir": 0, "oversized": 0, "binary_decode_error": 0, "truncated_limit": 0},
    }


def ingest_from_zip_bytes(
    zip_bytes: bytes,
    filename: str,
    max_files: int = MAX_FILES_DEFAULT,
    progress_cb: Callable[[float, str], None] | None = None,
) -> dict[str, Any]:
    """Ingest a complete legacy codebase uploaded as a ZIP archive."""
    if progress_cb:
        progress_cb(0.1, f"Safely extracting {filename}...")
    with tempfile.TemporaryDirectory() as td:
        root = safe_extract_zip_bytes(zip_bytes, Path(td) / "repo", strip_single_root=True)
        parsed_files, skipped = _collect_parsed_files_from_dir(root, max_files=max_files, progress_cb=progress_cb)
        if not parsed_files:
            raise ValueError("No supported source code or documentation files were found in the ZIP archive.")
        dep_graph = build_dependency_graph(parsed_files)
        return {
            "repo_name": Path(filename).stem,
            "source_type": "Uploaded ZIP Archive",
            "source_ref": filename,
            "files": parsed_files,
            "dependency_graph": dep_graph,
            "commits": [],
            "skipped": skipped,
        }


def ingest_from_github_url(
    url: str,
    max_files: int = MAX_FILES_DEFAULT,
    progress_cb: Callable[[float, str], None] | None = None,
) -> dict[str, Any]:
    """Ingest a legacy codebase directly from a public GitHub URL (git clone or archive fallback)."""
    info = parse_github_url(url)
    if progress_cb:
        progress_cb(0.1, f"Fetching GitHub repository {info['owner']}/{info['repo']}...")

    with tempfile.TemporaryDirectory() as td:
        clone_dir = Path(td) / "repo"
        commits: list[dict[str, Any]] = []
        cloned = False

        cmd = ["git", "clone", "--depth", "25"]
        if info["branch"]:
            cmd.extend(["--branch", info["branch"]])
        cmd.extend([info["clone_url"], str(clone_dir)])
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45, env=env, check=False)
            if proc.returncode == 0 and clone_dir.is_dir():
                cloned = True
                commits = _read_git_commits(clone_dir)
        except Exception:
            cloned = False

        if not cloned:
            branches_to_try = [info["branch"]] if info["branch"] else ["main", "master"]
            downloaded = False
            last_err = ""
            for br in branches_to_try:
                zip_url = f"https://github.com/{info['owner']}/{info['repo']}/archive/refs/heads/{br}.zip"
                try:
                    req = urllib.request.Request(zip_url, headers={"User-Agent": "LegacyDocStudio/1.0"})
                    with urllib.request.urlopen(req, timeout=25) as resp:
                        archive_bytes = resp.read()
                    safe_extract_zip_bytes(archive_bytes, clone_dir, strip_single_root=True)
                    downloaded = True
                    break
                except (urllib.error.URLError, urllib.error.HTTPError, ValueError) as exc:
                    last_err = str(exc)
            if not downloaded:
                raise RuntimeError(
                    f"Could not fetch GitHub repository {info['owner']}/{info['repo']}. "
                    f"Ensure the repository is public and reachable ({last_err or 'git clone failed'})."
                )

        target_root = clone_dir / info["subdir"] if info["subdir"] else clone_dir
        if not target_root.is_dir():
            raise ValueError(f"Subdirectory '{info['subdir']}' was not found inside {info['owner']}/{info['repo']}.")

        parsed_files, skipped = _collect_parsed_files_from_dir(target_root, max_files=max_files, progress_cb=progress_cb)
        if not parsed_files:
            raise ValueError("No supported source code or documentation files were found in the GitHub repository.")

        dep_graph = build_dependency_graph(parsed_files)
        return {
            "repo_name": f"{info['owner']}/{info['repo']}",
            "source_type": "GitHub Repository",
            "source_ref": url.strip(),
            "files": parsed_files,
            "dependency_graph": dep_graph,
            "commits": commits,
            "skipped": skipped,
        }
