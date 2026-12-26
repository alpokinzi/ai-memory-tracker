@echo off
rem Double-click to put the AI Memory Tracker on GitHub (and open Streamlit Cloud to deploy it).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0publish_to_github.ps1"
echo.
pause
