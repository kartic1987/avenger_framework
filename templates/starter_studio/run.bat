@echo off
cd /d "%~dp0"
set REFLEX_SECRET_KEY=__SECRET_KEY__
..\..\.venv\Scripts\reflex.exe run --frontend-port __FRONTEND_PORT__ --backend-port __BACKEND_PORT__
