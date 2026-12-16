@echo off
cd /d "%~dp0"
set REFLEX_SECRET_KEY=legacydoc-ai-local-session-key
..\..\.venv\Scripts\reflex.exe run --frontend-port 8502 --backend-port 8503
