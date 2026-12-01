param([switch]$Analytics, [switch]$Retrain)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Invoke-Checked([string]$Command, [string[]]$Arguments) {
    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Command failed (exit $LASTEXITCODE). See docs/SETUP.md." }
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw 'Install uv: winget install --id astral-sh.uv -e ; reopen VS Code.' }
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw 'Install Node.js LTS: winget install --id OpenJS.NodeJS.LTS -e ; reopen VS Code.' }
$sync = @('sync','--python','3.12','--extra','dev')
if ($Analytics) { $sync += @('--extra','analytics') }
Invoke-Checked 'uv' $sync
if ($Retrain -or -not (Test-Path 'data/workspace/metrics.json')) {
    $prep = @('run','ringguard','prepare')
    if ($Analytics) { $prep += '--mlflow' }
    Invoke-Checked 'uv' $prep
}
Push-Location frontend
try { Invoke-Checked 'npm.cmd' @('install','--no-audit','--no-fund'); Invoke-Checked 'npm.cmd' @('run','build') } finally { Pop-Location }
Write-Host 'Open http://127.0.0.1:8000 in your browser. Press Ctrl+C to stop.' -ForegroundColor Cyan
Invoke-Checked 'uv' @('run','uvicorn','app.api:app','--host','127.0.0.1','--port','8000')
