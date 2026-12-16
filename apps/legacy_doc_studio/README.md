# Legacy Doc Studio — AI-Assisted Legacy Codebase Documentation Generator

A standalone **Reflex (Python)** application under `avenger_framework` built with a metallic titanium silver & sapphire blue UI for IT services teams maintaining heterogeneous legacy codebases (**Java**, **COBOL**, **PL/SQL**, Python, JS/TS, SQL).

## Key Features
- **3-Way Repository Ingestion:**
  1. **GitHub Repository URL** (`git clone` + live commit timeline, with automatic ZIP archive fallback)
  2. **Entire Codebase ZIP Upload** (Zip-Slip protected extraction, automatic root folder stripping, binary/build filtering)
  3. **Built-in Multi-Language Demo Repo** (Java + COBOL + Copybooks + Oracle PL/SQL + partial legacy docs + commit log)
- **Multi-Language Structural Parsing & Dependency Graph:**
  - Extracts classes, methods, COBOL `PROGRAM-ID`/`COPY`/`CALL`/`PROCEDURE` paragraphs, PL/SQL packages/procedures/cursors/triggers, and SQL table operations.
  - Builds interactive **Apache ECharts** force-directed dependency graphs (`on_select` node impact analysis) and **Mermaid** architecture & execution sequence diagrams.
- **Role-Based Technical Documentation & Export:**
  - Tailored perspectives for **Developer**, **Project Manager**, **QA Team**, and **Client Representative**.
  - Export complete documentation packages to **Markdown (`.md`)**, **PDF (`.pdf`)**, and **JSON**.
- **Client Confidentiality & Governance:**
  - Automatically redacts hardcoded DB credentials, API tokens, and PII patterns before previews and LLM prompts.
  - Persists workspaces, audit logs (`legacy_doc_studio`), and developer feedback (`thumbs` + notes).
- **Local ChromaDB Vector Database (`chroma_db/`):**
  - Stores workspace snapshots, semantic code & documentation chunks (384-d Gemini embeddings with deterministic local hash fallback), and stakeholder feedback in persistent local ChromaDB collections (`legacy_workspaces`, `legacy_code_chunks`, `legacy_feedback`).
- **Interactive Search & Grounded AI Q&A:**
  - Hybrid ChromaDB semantic + exact symbol/line search and conversational Q&A backed by Gemini (`LLMClient`) with offline structural grounding fallback.

## Running Locally
From `d:\ai_workspace\avenger_framework\legacy_doc_studio`:

```powershell
$env:REFLEX_SECRET_KEY="legacydoc-ai-local-session-key"; ..\.venv\Scripts\reflex.exe run --frontend-port 8502 --backend-port 8503
```

Or double-click `run.bat`.
