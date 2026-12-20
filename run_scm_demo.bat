@echo off
rem SCM demo launcher — starts the standalone FastAPI demo on 127.0.0.1:8765
cd /d "%~dp0"
where conda >nul 2>nul
if %errorlevel%==0 (
    call conda activate bio_erp 2>nul
)
echo Starting SCM demo — press Ctrl+C to stop
python scripts\scm_demo_app.py
pause
