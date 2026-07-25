# OPTO Review — iniciar scraper (Windows PowerShell)
# Uso:
#   .\iniciar-scraper.ps1              → menu interativo
#   .\iniciar-scraper.ps1 -Setup       → instala dependências
#   .\iniciar-scraper.ps1 -Store kabum -Mode incremental -Limit 5 -Fresh
#   .\scripts\run_local_incremental.ps1 -Store pichau   → Pichau/Terabyte no PC

param(
    [switch]$Setup,
    [ValidateSet("kabum", "pichau", "terabyte", "all")]
    [string]$Store,
    [ValidateSet("simple", "complete", "incremental")]
    [string]$Mode,
    [int]$Limit = -1,
    [switch]$Fresh
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Set-Location $Root

function Test-Python {
    try {
        $null = Get-Command python -ErrorAction Stop
        return $true
    } catch {
        Write-Host "[Erro] Python nao encontrado. Instale Python 3." -ForegroundColor Red
        return $false
    }
}

if (-not (Test-Python)) { exit 1 }

if ($Setup) {
    Write-Host "`n=== Setup do scraper ===`n" -ForegroundColor Cyan
    python -m pip install -r requirements.txt
    python -m playwright install chromium
    if (-not (Test-Path "scraper\.env")) {
        Copy-Item "scraper\.env.example" "scraper\.env"
        Write-Host "`nCriado scraper\.env — ajuste API_URL e SCRAPER_API_KEY.`n" -ForegroundColor Yellow
    }
    Write-Host "Setup concluido. Rode: .\iniciar-scraper.ps1`n" -ForegroundColor Green
    exit 0
}

$extra = @()
if ($Store) { $extra += @("--store", $Store) }
if ($Mode) { $extra += @("--mode", $Mode) }
if ($Limit -ge 0) { $extra += @("--limit", "$Limit") }
if ($Fresh) { $extra += "--fresh" }

# Evita & @cmd (no Windows PowerShell vira um único argumento inválido)
python -m scraper @extra
$code = $LASTEXITCODE
if ($code -ne 0) {
    Write-Host "`nScraper encerrou com codigo $code." -ForegroundColor Red
    if (-not $Store) {
        Write-Host "Primeira vez? Rode: .\iniciar-scraper.ps1 -Setup`n" -ForegroundColor Yellow
    }
    Read-Host "Pressione Enter para fechar"
}
exit $code
