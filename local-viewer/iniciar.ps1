# Dashboard local OPTO Review (React + API do scraper)
#   .\iniciar.ps1        → dev (Vite em :5173 + API em :8088)
#   .\iniciar.ps1 -Build → build de produção e serve tudo em :8088

param([switch]$Build)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Set-Location $Root

if (-not (Test-Path "public\config.js")) {
    New-Item -ItemType Directory -Force "public" | Out-Null
    Copy-Item "config.example.js" "public\config.js"
    Write-Host "`nCriado public\config.js — edite com URL e anon key do Supabase.`n" -ForegroundColor Yellow
    notepad "public\config.js"
    Read-Host "Pressione Enter apos salvar config.js"
}

if (-not (Test-Path "node_modules")) {
    Write-Host "Instalando dependencias (npm install)..." -ForegroundColor Cyan
    npm install
}

# API do scraper (porta 8088) em janela propria
$apiRunning = Get-NetTCPConnection -LocalPort 8088 -State Listen -ErrorAction SilentlyContinue
if (-not $apiRunning) {
    Start-Process python -ArgumentList "server.py" -WorkingDirectory $Root
    Write-Host "API do scraper iniciada em http://localhost:8088" -ForegroundColor Green
} else {
    Write-Host "Porta 8088 ja em uso — assumindo que a API ja esta rodando." -ForegroundColor Yellow
}

if ($Build) {
    Write-Host "Gerando build de producao..." -ForegroundColor Cyan
    npm run build
    Start-Process "http://localhost:8088"
    Write-Host "`nDashboard em http://localhost:8088 (servido pelo server.py)`n" -ForegroundColor Cyan
} else {
    Start-Process "http://localhost:5173"
    Write-Host "`nDashboard dev em http://localhost:5173`n" -ForegroundColor Cyan
    npm run dev
}
