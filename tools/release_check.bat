@echo off
:: TRAKKART — release gate (local, sin CI). Falla en voz alta en la primera puerta roja.
set "QT_QPA_PLATFORM=offscreen"

echo [RELEASE] 1/3 pytest (not slow)...
C:\venvs\dev\Scripts\python.exe -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov
if errorlevel 1 (
    echo [RELEASE] ERROR: puerta pytest en rojo.
    exit /b 1
)

echo [RELEASE] 2/3 fuzz presets...
C:\venvs\dev\Scripts\python.exe tools/audit/fuzz_presets.py --cases 120 --seed 7
if errorlevel 1 (
    echo [RELEASE] ERROR: puerta fuzz en rojo.
    exit /b 1
)

echo [RELEASE] 3/3 flake8 (trackeados, 120)...
set "FLAKE8_FAIL="
for /f "delims=" %%f in ('git ls-files "app/*.py" "tests/*.py" "tools/*.py"') do (
    C:\venvs\dev\Scripts\flake8 --max-line-length=120 "%%f"
    if errorlevel 1 set "FLAKE8_FAIL=1"
)
if defined FLAKE8_FAIL (
    echo [RELEASE] ERROR: puerta flake8 en rojo.
    exit /b 1
)

echo [RELEASE] TODO VERDE — se puede publicar.
exit /b 0
