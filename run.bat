@echo off
if not exist .venv python -m venv .venv
call .venv\Scripts\activate
if not exist .env if exist .env.example copy .env.example .env
echo.
echo Registered Reflex AI Studios (apps\):
.venv\Scripts\python.exe -c "from core.studio_registry import discover_studios; [print(f'  {i}. {m.title:22} ({m.studio_id} -> http://localhost:{m.frontend_port})') for i, m in enumerate(discover_studios(), 1)]"
echo.
set /p CHOICE="Enter studio number [1-3] (default 2): "
if "%CHOICE%"=="1" (
  cd apps\legacy_doc_studio
  set REFLEX_SECRET_KEY=legacydoc-ai-local-session-key
  ..\..\.venv\Scripts\reflex.exe run --frontend-port 8502 --backend-port 8503
) else if "%CHOICE%"=="3" (
  cd apps\research_insight_studio
  set REFLEX_SECRET_KEY=bioinsight-ai-local-session-key
  ..\..\.venv\Scripts\reflex.exe run --frontend-port 8507 --backend-port 8508
) else (
  cd apps\retail_recommender_studio
  set REFLEX_SECRET_KEY=shopsense-ai-local-session-key
  ..\..\.venv\Scripts\reflex.exe run --frontend-port 8505 --backend-port 8506
)
