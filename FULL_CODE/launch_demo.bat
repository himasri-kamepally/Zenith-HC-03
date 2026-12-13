@echo off
setlocal
set "SCRIPT_DIR=%~dp0"
set "ROOT_DIR=%SCRIPT_DIR%.."
set "VENV_PY=%ROOT_DIR%\.venv\Scripts\python.exe"

if not exist "%VENV_PY%" (
    echo ERROR: Virtual environment not found at "%VENV_PY%".
    echo Run setup first: python -m venv .venv ^&^& .venv\Scripts\pip install -r FULL_CODE\requirements-lock.txt
    pause
    exit /b 1
)

set "PYTHONPATH=%SCRIPT_DIR%src"
echo Starting ZENITH'26 HC-03 Offline Care Coordination Workbench...
"%VENV_PY%" "%SCRIPT_DIR%scripts\launch_app.py"
if errorlevel 1 (
    echo.
    echo Launch failed. See error details above.
    pause
    exit /b 1
)
