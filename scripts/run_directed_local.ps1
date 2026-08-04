# Pipeline local no estilo Kabum diário: analista → incremental dirigido.
# Pichau/Terabyte: use perfil local (scraper/profiles/<loja>) e, se tiver, proxy.
#
# Exemplos:
#   .\scripts\run_directed_local.ps1 -Store kabum
#   .\scripts\run_directed_local.ps1 -Store pichau -Category "mouse,teclado"
#   .\scripts\run_directed_local.ps1 -Store terabyte -SkipAnalyst  # só dirigido do latest

param(
    [ValidateSet("kabum", "pichau", "terabyte")]
    [string]$Store = "kabum",

    [string]$Category = "",

    [int]$Limit = 0,

    [switch]$SkipAnalyst,

    [switch]$Fresh
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "=== Pipeline dirigido: $Store ===" -ForegroundColor Cyan

if ($env:SCRAPER_CI -eq "1" -and $Store -ne "kabum" -and -not $env:SCRAPER_PROXY_URL) {
    Write-Error "CI sem proxy: use só kabum, ou defina SCRAPER_PROXY_URL."
}

$limitArg = @("--limit", "$Limit")
$catArg = @()
if ($Category) { $catArg = @("--category", $Category) }
$freshArg = @()
if ($Fresh) { $freshArg = @("--fresh") } else { $freshArg = @("--resume") }

if (-not $SkipAnalyst) {
    Write-Host "`n[1/2] Analista (vitrine × hash)..." -ForegroundColor Yellow
    $analystCmd = @("python", "-m", "scraper", "--store", $Store, "--mode", "analyst") + $limitArg + $catArg
    & $analystCmd[0] $analystCmd[1..($analystCmd.Length-1)]
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
    Write-Host "`n[1/2] Analista pulado (usando latest)" -ForegroundColor DarkYellow
}

$latest = Join-Path $Root "scraper\data\analyst_${Store}_latest.json"
if (-not (Test-Path $latest)) {
    Write-Error "Relatório não encontrado: $latest — rode sem -SkipAnalyst."
}

Write-Host "`n[2/2] Incremental dirigido (sem re-crawl)..." -ForegroundColor Yellow
$incCmd = @(
    "python", "-m", "scraper",
    "--store", $Store,
    "--mode", "incremental",
    "--only-changed-from", "latest"
) + $limitArg + $catArg + $freshArg
& $incCmd[0] $incCmd[1..($incCmd.Length-1)]
exit $LASTEXITCODE
