<#
.SYNOPSIS
    Starts AEGIS Asset Intelligence (FastAPI backend on :8000 + Next.js frontend on :3000).
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting AEGIS FastAPI Backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
$backend = Start-Process -FilePath "python" `
    -ArgumentList "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $Root -PassThru

Start-Sleep -Seconds 2

$NextBin = Join-Path $Root "frontend\node_modules\next\dist\bin\next"
if (-not (Test-Path (Join-Path $Root "frontend\.next\BUILD_ID"))) {
    Write-Host "Building Next.js production bundle..." -ForegroundColor Yellow
    Push-Location (Join-Path $Root "frontend")
    node ./node_modules/next/dist/bin/next build
    Pop-Location
}

Write-Host "Starting AEGIS Next.js Frontend on http://localhost:3000 ..." -ForegroundColor Cyan
$frontend = Start-Process -FilePath "node" `
    -ArgumentList $NextBin, "start", "-p", "3000" `
    -WorkingDirectory (Join-Path $Root "frontend") -PassThru

Write-Host ""
Write-Host "AEGIS Asset Intelligence is running:" -ForegroundColor Green
Write-Host "  Dashboard : http://localhost:3000"
Write-Host "  API Docs  : http://127.0.0.1:8000/docs"
Write-Host "Press Enter to stop both servers."
Read-Host | Out-Null

Stop-Process -Id $frontend.Id -ErrorAction SilentlyContinue
Stop-Process -Id $backend.Id -ErrorAction SilentlyContinue

