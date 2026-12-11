@echo off
REM Starts the React frontend on http://localhost:5173
cd /d "%~dp0frontend"
npm run dev
pause
