@echo off
setlocal
cd /d "%~dp0"
title OPTO Review - Instalacao
echo.
echo === OPTO Review - Instalacao ===
echo.

rem --- 1. Python e Node (instala via winget se faltar) ---
set "REABRIR="
python --version >nul 2>&1
if errorlevel 1 (
    echo Instalando Python 3.13...
    winget install -e --id Python.Python.3.13 --scope user --accept-source-agreements --accept-package-agreements
    if errorlevel 1 goto :sem_winget
    set "REABRIR=1"
)
node --version >nul 2>&1
if errorlevel 1 (
    echo Instalando Node.js LTS...
    winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements
    if errorlevel 1 goto :sem_winget
    set "REABRIR=1"
)
if defined REABRIR (
    echo.
    echo Python/Node instalados. FECHE esta janela e rode instalar.bat de novo
    echo para o Windows reconhecer os programas novos.
    pause
    exit /b 0
)

rem --- 2. Arquivos de configuracao (so cria se nao existir) ---
if not exist "scraper\.env" copy "scraper\.env.example" "scraper\.env" >nul
if not exist "supabase\.env" copy "supabase\.env.example" "supabase\.env" >nul
if not exist "local-viewer\public\config.js" copy "local-viewer\config.example.js" "local-viewer\public\config.js" >nul

rem --- 3. Dependencias do scraper ---
echo.
echo [1/3] Bibliotecas Python...
python -m pip install --disable-pip-version-check -r requirements.txt || goto :erro
echo.
echo [2/3] Navegador do scraper (Chromium)...
python -m playwright install chromium || goto :erro

rem --- 4. Dashboard ---
echo.
echo [3/3] Dashboard (npm install + build)...
pushd local-viewer
call npm install --no-audit --no-fund || (popd & goto :erro)
call npm run build || (popd & goto :erro)
popd

rem --- 5. Chaves ---
echo.
echo Agora preencha as chaves do Supabase nos arquivos que vao abrir
echo (salve e feche cada um para continuar):
echo   - supabase\.env               SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY
echo   - scraper\.env                API_URL e SCRAPER_API_KEY
echo   - local-viewer\public\config.js  SUPABASE_URL e SUPABASE_ANON_KEY
echo.
pause
start /wait notepad "supabase\.env"
start /wait notepad "scraper\.env"
start /wait notepad "local-viewer\public\config.js"

echo.
echo === Instalacao concluida! ===
echo Para usar, de dois cliques em iniciar.bat
echo.
pause
exit /b 0

:sem_winget
echo.
echo [Erro] Nao consegui instalar automaticamente (winget indisponivel?).
echo Instale manualmente e rode instalar.bat de novo:
echo   Python: https://www.python.org/downloads/  (marque "Add python.exe to PATH")
echo   Node:   https://nodejs.org/  (versao LTS)
pause
exit /b 1

:erro
echo.
echo [Erro] A instalacao falhou na etapa acima. Mande um print desta janela.
pause
exit /b 1
