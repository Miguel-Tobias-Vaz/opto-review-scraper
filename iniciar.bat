@echo off
cd /d "%~dp0local-viewer"
title OPTO Review - Dashboard

if not exist "dist\index.html" (
    echo Dashboard nao instalado. Rode instalar.bat primeiro.
    pause
    exit /b 1
)

rem Abre o navegador e mantem a API rodando nesta janela (feche para parar).
start "" http://localhost:8088
python server.py
if errorlevel 1 (
    echo.
    echo A API parou. Se a porta 8088 ja estiver em uso, o dashboard ja esta aberto.
    pause
)
