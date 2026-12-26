@echo off
rem Double-click to start the AI Memory Tracker in your browser.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo First run: installing what the app needs. This takes a few minutes...
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_windows.ps1"
  if errorlevel 1 (
    echo.
    echo Setup failed. Take a screenshot of this window and send it to Claude.
    pause
    exit /b 1
  )
)
echo Starting the app - it will open in your browser. Close this window to stop it.
.venv\Scripts\python -m streamlit run app.py
if errorlevel 1 pause
