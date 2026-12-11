@echo off
REM Starts the FastAPI backend (run setup steps in README.md first)
cd /d "%~dp0backend"
call venv\Scripts\activate
uvicorn app.main:app --reload
pause
