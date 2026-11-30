"""Multi-language structural parser, secret redactor, and dependency graph extractor."""

from dataclasses import dataclass, field
from pathlib import Path
import re
import sys
from typing import Any

_PARENT_ROOT = Path(__file__).resolve().parents[2]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.privacy import redact_pii_text

EXTENSION_LANGUAGE_MAP: dict[str, str] = {
    ".java": "Java",
    ".cbl": "COBOL",
    ".cob": "COBOL",
    ".cpy": "COBOL Copybook",
    ".sql": "PL/SQL",
    ".pls": "PL/SQL",
    ".plb": "PL/SQL",
    ".pks": "PL/SQL",
    ".pkb": "PL/SQL",
    ".prc": "PL/SQL",
    ".fnc": "PL/SQL",
    ".trg": "PL/SQL",
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".xml": "Config/XML",
    ".yml": "Config/YAML",
    ".yaml": "Config/YAML",
    ".properties": "Config",
    ".json": "Config",
    ".md": "Documentation",
    ".txt": "Documentation",
    ".rst": "Documentation",
}

_SQL_KEYWORDS_IGNORE = frozenset({
    "SELECT", "FROM", "WHERE", "INTO", "VALUES", "SET", "AND", "OR", "NOT",
    "NULL", "DUAL", "SYSDATE", "SYSTIMESTAMP", "AS", "ON", "JOIN", "INNER",
    "LEFT", "RIGHT", "OUTER", "GROUP", "ORDER", "BY", "HAVING", "TABLE",
    "VIEW", "INDEX", "COMMIT", "ROLLBACK", "NUMBER", "VARCHAR2", "DATE",
})

_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"(jdbc:[a-zA-Z0-9:_.-]+?/)([^@\s\"']+)@"),
        r"\1[REDACTED_DB_CRED]@",
    ),
    (
        re.compile(r"(?i)\b(password|passwd|pwd|api_key|apikey|secret|token)\s*([:=])\s*([\"']?)([^\s\"';,)]+)\3"),
        r"\1\2\3[REDACTED_SECRET]\3",
    ),
    (
        re.compile(r"\b(?:sk|AIza|ghp|gho|xoxb)-[A-Za-z0-9_\-]{12,}\b"),
        "[REDACTED_TOKEN]",
    ),
]


def detect_language(rel_path: str) -> str:
    ext = Path(rel_path).suffix.lower()
    return EXTENSION_LANGUAGE_MAP.get(ext, "Other")


def redact_sensitive_code(text: str) -> tuple[str, int]:
    """Redact credentials, connection passwords, tokens, and PII per client confidentiality policy."""
    if not text:
        return "", 0
    redactions = 0
    sanitized = text
    for pattern, repl in _SECRET_PATTERNS:
        sanitized, count = pattern.subn(repl, sanitized)
        redactions += count

    pii_sanitized = redact_pii_text(sanitized)
    if pii_sanitized != sanitized:
        redactions += 1
        sanitized = pii_sanitized
    return sanitized, redactions


def _extract_sql_tables(text: str) -> list[str]:
    patterns = [
        r"(?i)\bFROM\s+([A-Za-z_][A-Za-z0-9_$.]*)",
        r"(?i)\bJOIN\s+([A-Za-z_][A-Za-z0-9_$.]*)",
        r"(?i)\bINSERT\s+INTO\s+([A-Za-z_][A-Za-z0-9_$.]*)",
        r"(?i)\bUPDATE\s+([A-Za-z_][A-Za-z0-9_$.]*)",
        r"(?i)\bDELETE\s+FROM\s+([A-Za-z_][A-Za-z0-9_$.]*)",
    ]
    tables: list[str] = []
    seen: set[str] = set()
    for pat in patterns:
        for match in re.findall(pat, text):
            name = match.strip().upper().split(".")[-1]
            if name and name not in _SQL_KEYWORDS_IGNORE and name not in seen and len(name) > 2:
                seen.add(name)
                tables.append(name)
    return tables


def _count_lines_and_comments(text: str, language: str) -> tuple[int, int, int]:
    lines = text.splitlines()
    loc = len(lines)
    blank = sum(1 for ln in lines if not ln.strip())
    comment = 0
    in_block = False
    for ln in lines:
        stripped = ln.strip()
        if not stripped:
            continue
        if language == "Documentation":
            comment += 1
            continue
        if language in {"COBOL", "COBOL Copybook"}:
            if (len(ln) >= 7 and ln[6] == "*") or stripped.startswith("*>") or stripped.startswith("*"):
                comment += 1
        elif language == "Python":
            if stripped.startswith("#"):
                comment += 1
        else:
            if in_block:
                comment += 1
                if "*/" in stripped:
                    in_block = False
                continue
            if stripped.startswith("/*"):
                comment += 1
                if "*/" not in stripped:
                    in_block = True
            elif stripped.startswith("//") or stripped.startswith("--"):
                comment += 1
    code_lines = max(0, loc - blank - comment)
    return loc, code_lines, comment


def _parse_java(text: str) -> dict[str, Any]:
    pkg_m = re.search(r"^\s*package\s+([\w.]+)\s*;", text, re.MULTILINE)
    imports = re.findall(r"^\s*import\s+([\w.*]+)\s*;", text, re.MULTILINE)
    classes = re.findall(r"\b(?:class|interface|enum|record)\s+([A-Za-z_]\w*)", text)
    methods = re.findall(
        r"^\s*(?:public|private|protected)\s+(?:static\s+)?(?:final\s+)?[\w<>\[\], ?]+\s+([A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?:throws\s+[\w., ]+)?\{",
        text,
        re.MULTILINE,
    )
    proc_calls = re.findall(r"(?i)\{?\s*call\s+([A-Za-z_][A-Za-z0-9_$.]*)\s*\(", text)
    cobol_refs = re.findall(r"(?i)invokeCobol([A-Za-z0-9_]+)|CICS\s+([A-Za-z0-9_]+)", text)
    called_programs = [p[0] or p[1] for p in cobol_refs if (p[0] or p[1])]

    return {
        "package": pkg_m.group(1) if pkg_m else "",
        "symbols": list(dict.fromkeys(classes + methods)),
        "classes": list(dict.fromkeys(classes)),
        "methods": list(dict.fromkeys(methods)),
        "imports": list(dict.fromkeys(imports)),
        "calls": list(dict.fromkeys(proc_calls + called_programs)),
        "tables": _extract_sql_tables(text),
        "copybooks": [],
    }


def _parse_cobol(text: str) -> dict[str, Any]:
    prog_m = re.search(r"(?i)PROGRAM-ID\.\s*([A-Za-z0-9_-]+)", text)
    copybooks = re.findall(r"(?i)\bCOPY\s+([A-Za-z0-9_-]+)", text)
    calls = re.findall(r"(?i)\bCALL\s+['\"]([A-Za-z0-9_-]+)['\"]", text)
    paragraphs = re.findall(r"^\s{6,11}([0-9A-Z][0-9A-Z-]{2,})\.\s*$", text, re.MULTILINE)
    ignored_paras = {"IDENTIFICATION", "ENVIRONMENT", "DATA", "PROCEDURE", "WORKING-STORAGE", "LINKAGE", "CONFIGURATION"}
    clean_paras = [p for p in paragraphs if p.upper() not in ignored_paras and not p.upper().endswith("DIVISION") and not p.upper().endswith("SECTION")]
    records = re.findall(r"^\s*\d+\s+01\s+([A-Za-z0-9_-]+)", text, re.MULTILINE)
    symbols = ([prog_m.group(1)] if prog_m else []) + clean_paras + records
    return {
        "package": prog_m.group(1) if prog_m else "",
        "symbols": list(dict.fromkeys(symbols)),
        "classes": [prog_m.group(1)] if prog_m else [],
        "methods": list(dict.fromkeys(clean_paras)),
        "imports": [],
        "calls": list(dict.fromkeys(calls)),
        "tables": _extract_sql_tables(text),
        "copybooks": list(dict.fromkeys(copybooks)),
    }


def _parse_plsql(text: str) -> dict[str, Any]:
    packages = re.findall(r"(?i)CREATE\s+(?:OR\s+REPLACE\s+)?PACKAGE\s+(?:BODY\s+)?([A-Za-z_][A-Za-z0-9_$#]*)", text)
    procs = re.findall(r"(?i)\bPROCEDURE\s+([A-Za-z_][A-Za-z0-9_$#]*)", text)
    funcs = re.findall(r"(?i)\bFUNCTION\s+([A-Za-z_][A-Za-z0-9_$#]*)", text)
    cursors = re.findall(r"(?i)\bCURSOR\s+([A-Za-z_][A-Za-z0-9_$#]*)", text)
    triggers = re.findall(r"(?i)CREATE\s+(?:OR\s+REPLACE\s+)?TRIGGER\s+([A-Za-z_][A-Za-z0-9_$#]*)", text)
    pkg_calls = re.findall(r"\b(PKG_[A-Za-z0-9_]+)\.[A-Za-z0-9_]+\s*\(", text, re.IGNORECASE)
    own_pkgs = {p.upper() for p in packages}
    ext_calls = [c.upper() for c in pkg_calls if c.upper() not in own_pkgs]

    return {
        "package": packages[0] if packages else "",
        "symbols": list(dict.fromkeys(packages + procs + funcs + triggers + cursors)),
        "classes": list(dict.fromkeys(packages + triggers)),
        "methods": list(dict.fromkeys(procs + funcs)),
        "imports": [],
        "calls": list(dict.fromkeys(ext_calls)),
        "tables": _extract_sql_tables(text),
        "copybooks": [],
    }


def _parse_python_or_js(text: str, language: str) -> dict[str, Any]:
    if language == "Python":
        classes = re.findall(r"^\s*class\s+([A-Za-z_]\w*)", text, re.MULTILINE)
        funcs = re.findall(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)", text, re.MULTILINE)
        imports = re.findall(r"^\s*(?:from|import)\s+([\w.]+)", text, re.MULTILINE)
    else:
        classes = re.findall(r"\b(?:class|interface)\s+([A-Za-z_]\w*)", text)
        funcs = re.findall(r"\bfunction\s+([A-Za-z_]\w*)|(?:const|let)\s+([A-Za-z_]\w*)\s*=\s*(?:async\s*)?\(", text)
        funcs = [f[0] or f[1] for f in funcs if (f[0] or f[1])]
        imports = re.findall(r"import\s+.*?\s+from\s+['\"]([^'\"]+)['\"]", text)
    return {
        "package": "",
        "symbols": list(dict.fromkeys(classes + funcs)),
        "classes": list(dict.fromkeys(classes)),
        "methods": list(dict.fromkeys(funcs)),
        "imports": list(dict.fromkeys(imports)),
        "calls": [],
        "tables": _extract_sql_tables(text),
        "copybooks": [],
    }


def parse_source_file(rel_path: str, raw_text: str) -> dict[str, Any]:
    """Parse a single repository file into normalized structural metadata and redacted source."""
    language = detect_language(rel_path)
    loc, code_lines, comment_lines = _count_lines_and_comments(raw_text, language)
    redacted_text, redaction_count = redact_sensitive_code(raw_text)

    if language == "Java":
        parsed = _parse_java(raw_text)
    elif language in {"COBOL", "COBOL Copybook"}:
        parsed = _parse_cobol(raw_text)
    elif language == "PL/SQL":
        parsed = _parse_plsql(raw_text)
    elif language in {"Python", "JavaScript", "TypeScript"}:
        parsed = _parse_python_or_js(raw_text, language)
    else:
        headings = re.findall(r"^\s*#{1,3}\s+(.+)$", raw_text, re.MULTILINE) if language == "Documentation" else []
        parsed = {
            "package": "",
            "symbols": headings[:20],
            "classes": [],
            "methods": [],
            "imports": [],
            "calls": [],
            "tables": [],
            "copybooks": [],
        }

    doc_ratio = round((comment_lines / max(1, code_lines + comment_lines)) * 100.0, 1)
    has_existing_docs = comment_lines >= 2 or language == "Documentation"

    return {
        "path": rel_path.replace("\\", "/"),
        "name": Path(rel_path).name,
        "language": language,
        "loc": loc,
        "code_lines": code_lines,
        "comment_lines": comment_lines,
        "existing_doc_ratio_pct": doc_ratio,
        "has_existing_docs": has_existing_docs,
        "redaction_count": redaction_count,
        "redacted_text": redacted_text,
        **parsed,
    }


@dataclass
class DependencyGraph:
    nodes: list[dict[str, Any]] = field(default_factory=list)
    edges: list[dict[str, Any]] = field(default_factory=list)


def build_dependency_graph(parsed_files: list[dict[str, Any]]) -> dict[str, Any]:
    """Construct cross-file, cross-language, and DB table dependency graph from parsed modules."""
    file_by_stem: dict[str, str] = {}
    file_by_fqn: dict[str, str] = {}
    for pf in parsed_files:
        path = pf["path"]
        stem = Path(path).stem.upper()
        file_by_stem[stem] = path
        if pf.get("package") and pf.get("classes"):
            for cls in pf["classes"]:
                file_by_fqn[f"{pf['package']}.{cls}".lower()] = path
        for sym in pf.get("classes", []):
            file_by_stem[sym.upper()] = path

    nodes_map: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()

    for pf in parsed_files:
        if pf["language"] == "Documentation":
            continue
        nodes_map[pf["path"]] = {
            "id": pf["path"],
            "label": pf["name"],
            "category": pf["language"],
            "loc": pf["loc"],
            "is_external": False,
        }

    def _add_edge(src: str, tgt: str, rel: str, tgt_cat: str = "Database / External") -> None:
        if src == tgt:
            return
        if tgt not in nodes_map:
            nodes_map[tgt] = {
                "id": tgt,
                "label": tgt.split(":")[-1],
                "category": tgt_cat,
                "loc": 20,
                "is_external": True,
            }
        key = (src, tgt, rel)
        if key not in seen_edges:
            seen_edges.add(key)
            edges.append({"source": src, "target": tgt, "relation": rel})

    for pf in parsed_files:
        src = pf["path"]
        if src not in nodes_map:
            continue

        # 1. Java/Python imports -> match repo files
        for imp in pf.get("imports", []):
            imp_low = imp.lower()
            target_file = file_by_fqn.get(imp_low)
            if not target_file:
                tail = imp.split(".")[-1].upper()
                target_file = file_by_stem.get(tail)
            if target_file:
                _add_edge(src, target_file, "imports")

        # 2. Implicit same-package Java class references
        if pf["language"] == "Java":
            for other in parsed_files:
                if other["path"] != src and other["language"] == "Java":
                    for cls in other.get("classes", []):
                        if re.search(rf"\b{re.escape(cls)}\b", pf.get("redacted_text", "")):
                            _add_edge(src, other["path"], "uses_class")

        # 3. Copybooks (COBOL COPY)
        for cpy in pf.get("copybooks", []):
            target_file = file_by_stem.get(cpy.upper())
            _add_edge(src, target_file or f"COPYBOOK:{cpy.upper()}", "includes_copybook", "COBOL Copybook")

        # 4. Calls (COBOL CALL, PL/SQL package calls, Java CallableStatement -> PL/SQL or COBOL)
        for call_name in pf.get("calls", []):
            head = call_name.split(".")[0].upper()
            target_file = file_by_stem.get(head)
            _add_edge(src, target_file or f"EXT:{call_name.upper()}", "calls")

        # 5. Database tables
        for tbl in pf.get("tables", []):
            _add_edge(src, f"TABLE:{tbl}", "reads_writes_table", "Database Table")

    return {
        "nodes": list(nodes_map.values()),
        "edges": edges,
    }
