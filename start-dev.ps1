<#
.SYNOPSIS
Start VibeVisualizer locally: FastAPI backend (port 8000) + Next.js frontend (port 3000).
#>
$ErrorActionPreference = "Stop"

$RootDir = $PSScriptRoot
$PyCandidates = @(
    (Join-Path $RootDir ".venv\Scripts\python.exe"),
    (Join-Path $RootDir "backend\.venv\Scripts\python.exe")
)

$SelectedPython = $null
foreach ($cand in $PyCandidates) {
    if (Test-Path $cand) {
        & $cand -c "import _ctypes, fastapi, uvicorn" 2>$null
        if ($LASTEXITCODE -eq 0) {
            $SelectedPython = $cand
            break
        }
    }
}

if (-not $SelectedPython) {
    Write-Error "No working Python venv with fastapi/uvicorn/langgraph passed system checks. Ensure .venv (Python 3.14) has backend dependencies installed or use 'docker compose up --build'."
    exit 1
}

Write-Host "Starting FastAPI backend on http://127.0.0.1:8000 using $SelectedPython ..." -ForegroundColor Cyan
$BackendProc = Start-Process -FilePath $SelectedPython `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--app-dir", (Join-Path $RootDir "backend"), "--host", "127.0.0.1", "--port", "8000" `
    -PassThru -NoNewWindow

try {
    Write-Host "Starting Next.js frontend on http://localhost:3000 ..." -ForegroundColor Cyan
    Push-Location (Join-Path $RootDir "frontend")
    cmd /c "npm run dev -- -p 3000"
} finally {
    Pop-Location -ErrorAction SilentlyContinue
    if ($BackendProc -and -not $BackendProc.HasExited) {
        Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue
    }
}

