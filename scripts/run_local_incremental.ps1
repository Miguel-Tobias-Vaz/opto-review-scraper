# OPTO Review — scrape local incremental (Pichau / Terabyte)
# Requer: SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY em scraper/.env ou supabase/.env
#
# Exemplos:
#   .\scripts\run_local_incremental.ps1 -Store pichau
#   .\scripts\run_local_incremental.ps1 -Store terabyte -Limit 0
#   .\scripts\run_local_incremental.ps1 -Store pichau -Category mouse,teclado
#   .\scripts\run_local_incremental.ps1 -Store terabyte -Mode complete   # força todas as PDPs

param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("pichau", "terabyte", "kabum")]
    [string]$Store,

    [ValidateSet("incremental", "complete", "simple")]
    [string]$Mode = "incremental",

    [int]$Limit = 0,

    [string]$Category = "",

    [switch]$Fresh
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "`n=== Scraper local | $Store | $Mode ===`n" -ForegroundColor Cyan

$extra = @()
if ($Fresh) { $extra += "--fresh" }
if ($Category) { $extra += @("--category", $Category) }

# Evita & @cmd (no Windows PowerShell vira um único argumento inválido)
python -m scraper --store $Store --mode $Mode --limit $Limit @extra
$code = $LASTEXITCODE
if ($code -ne 0) {
    Write-Host "`nFalhou com codigo $code." -ForegroundColor Red
    exit $code
}
Write-Host "`nConcluido. Dados enviados ao Supabase no flush (upsert).`n" -ForegroundColor Green
exit 0
