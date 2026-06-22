@echo off
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo [Erro] Python nao encontrado.
    pause
    exit /b 1
)

if /I "%~1"=="setup" (
    echo.
    echo === Setup do scraper ===
    echo.
    python -m pip install -r requirements.txt
    python -m playwright install chromium
    if not exist "scraper\.env" copy "scraper\.env.example" "scraper\.env"
    echo.
    echo Setup concluido.
    pause
    exit /b 0
)

python -m scraper %*
if errorlevel 1 (
    echo.
    echo Primeira vez? Rode: iniciar-scraper.bat setup
    pause
)
