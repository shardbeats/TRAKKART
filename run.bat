@echo off
:: TRAKKART — launch (local .venv)
set "APP_DIR=%~dp0"
cd /d "%APP_DIR%"

if not exist ".venv\Scripts\python.exe" (
    echo [TRAKKART] No venv found, running start.bat...
    call "%APP_DIR%start.bat"
    exit /b %ERRORLEVEL%
)

:: Windowless launch: pythonw has no console, and `start` returns at once,
:: so neither this window nor an app console stays on screen. Logs still
:: go to data/trakkart.log (Help > Show logs folder); crash dialog on error.
set "PYW=.venv\Scripts\pythonw.exe"
if exist "%PYW%" (
    start "" "%PYW%" main.py
) else (
    ".venv\Scripts\python.exe" main.py
)
