@echo off
REM One-time setup. Requires Python, Node.js and MySQL to be installed (see README.md).
cd /d "%~dp0backend"
python -m venv venv
call venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
if not exist .env copy .env.example .env
echo.
echo ==== Edit backend\.env now (MySQL password, Gemini key), then press a key ====
pause
python seed.py --yes
cd /d "%~dp0frontend"
call npm install
echo.
echo Setup complete. Run start_backend.bat and start_frontend.bat
pause
