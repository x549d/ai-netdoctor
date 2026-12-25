@echo off
setlocal
if exist "%~dp0.venv\Scripts\ai-netdoctor.exe" (
    "%~dp0.venv\Scripts\ai-netdoctor.exe" menu
    if errorlevel 1 pause
    exit /b
)
where ai-netdoctor.exe >nul 2>nul
if not errorlevel 1 (
    ai-netdoctor.exe menu
    if errorlevel 1 pause
    exit /b
)
echo AI NetDoctor 0.2.0 or later is required.
echo Install with: py -3 -m pip install --upgrade ai-netdoctor
echo Or follow the source installation steps in README.md.
pause
