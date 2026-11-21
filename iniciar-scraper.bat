@echo off
rem Scraper pela linha de comando. Sem argumentos: menu interativo.
rem   iniciar-scraper.bat --store pichau --mode incremental --limit 0
cd /d "%~dp0"

python -m scraper %*
if errorlevel 1 (
    echo.
    echo Primeira vez? Rode: instalar.bat
    pause
)
