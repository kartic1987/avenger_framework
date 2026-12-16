# GenAI Modular Application Framework (Reflex Python)

A modular Python + **Reflex (`0.12.0`)** framework organized into shared core services (`core/`), a reusable frosted pastel UI component library (`shared_ui/`), a starter blueprint (`templates/starter_studio/`), and pluggable applications under `apps/`.

## Folder Architecture

```text
avenger_framework/
├── core/                         # Reusable AI, LLM, OCR, ChromaDB, privacy, PDF, and registry utilities
│   ├── audit.py
│   ├── config.py
│   ├── document_loader.py
│   ├── llm.py
│   ├── privacy.py
│   ├── reporting.py
│   ├── studio_registry.py        # Discovers `apps/*/studio.json` & scaffolds new studio plugins
│   └── vector_db.py
├── shared_ui/                    # Reusable Reflex UI kit & single-source pastel-frosted theme
│   ├── theme/framework.css       # Shared 50%-softened pastel aura & floating frosted cards/sidebar
│   ├── styles.py                 # `create_studio_config()`, `create_studio_app()`, `sync_shared_theme()`
│   └── components/               # `sidebar.py`, `layout.py`, `chat.py`, `charts.py`, `upload.py`
├── apps/                         # Pluggable Reflex studio applications (`studio.json` + domain `src/`)
│   ├── legacy_doc_studio/        # http://localhost:8502
│   ├── retail_recommender_studio/# http://localhost:8505
│   └── research_insight_studio/  # http://localhost:8507
├── templates/starter_studio/     # Blueprint used to scaffold new studios
├── scripts/new_studio.py         # CLI generator for creating new studio plugins
└── tests/                        # Core, modularity & scaffolding test suites
```

## Running an Existing Studio (Windows)
Use the project virtual environment (`.venv`):

```powershell
# Legacy Doc Studio (http://localhost:8502)
cd apps\legacy_doc_studio; ..\..\.venv\Scripts\reflex.exe run

# ShopSense AI (http://localhost:8505)
cd apps\retail_recommender_studio; ..\..\.venv\Scripts\reflex.exe run

# BioInsight Studio (http://localhost:8507)
cd apps\research_insight_studio; ..\..\.venv\Scripts\reflex.exe run
```

Or run `.\run.bat` from the repository root.

## Creating & Plugging In a New Application
Run the generator script to scaffold a new Reflex app under `apps/<studio_id>/`, pre-wired to `core/` and `shared_ui/`:

```powershell
.\.venv\Scripts\python.exe scripts\new_studio.py support_copilot --title "Support Copilot" --subtitle "Customer Escalation Hub" --port 8510
cd apps\support_copilot
..\..\.venv\Scripts\reflex.exe run
```

Every new studio gets:
- `studio.json` manifest (automatically discovered by `core.studio_registry.discover_studios()`)
- `rxconfig.py` using `shared_ui.create_studio_config(...)`
- `<studio_id>_app/` using `shared_ui.create_studio_app(...)`, `sidebar_shell`, `studio_shell`, `metric_card`, `chat_scroll_box`, and synced `/theme.css`

## Run Tests
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m unittest discover -s apps\legacy_doc_studio\tests -v
.\.venv\Scripts\python.exe -m unittest discover -s apps\retail_recommender_studio\tests -v
.\.venv\Scripts\python.exe -m unittest discover -s apps\research_insight_studio\tests -v
```
