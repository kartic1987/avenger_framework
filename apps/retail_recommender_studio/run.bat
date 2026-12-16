@echo off
cd /d "%~dp0"
set REFLEX_SECRET_KEY=shopsense-ai-local-session-key
..\..\.venv\Scripts\reflex.exe run --frontend-port 8505 --backend-port 8506
