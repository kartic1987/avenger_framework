@echo off
cd /d "%~dp0"
set REFLEX_SECRET_KEY=bioinsight-ai-local-session-key
..\..\.venv\Scripts\reflex.exe run --frontend-port 8507 --backend-port 8508
