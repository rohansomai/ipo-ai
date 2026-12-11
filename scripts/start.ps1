<#
  Starts the whole app for development: the Python API (with auto-reload) and the React dev server (with hot reload).
  The database is a SQLite file (data/ipo.db) opened by the API, so there is no separate database service to start.
  Run from anywhere:  powershell -File scripts\start.ps1
  Options:  -BackendPort 8000  -FrontendPort 5173  -NoScheduler (skip background collectors)  -NoFrontendDev (API only, serves frontend/dist)
#>
param(
  [int]$BackendPort = 8000,
  [int]$FrontendPort = 5173,
  [switch]$NoScheduler,
  [switch]$NoFrontendDev
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root "backend\.venv\Scripts\python.exe"
$logs = Join-Path $root "data\logs"
$pidFile = Join-Path $PSScriptRoot ".pids.json"
New-Item -ItemType Directory -Force $logs | Out-Null

# 1. Anything left from a previous start goes first, so a second start never fights for the ports.
& (Join-Path $PSScriptRoot "stop.ps1") -BackendPort $BackendPort -FrontendPort $FrontendPort -Quiet

# 2. First-run setup, only when something is missing.
if (-not (Test-Path $py)) {
  Write-Host "Creating the Python environment (first run only)..."
  python -m venv (Join-Path $root "backend\.venv")
  & $py -m pip install --quiet pypdf pdfplumber httpx pytest fastapi "uvicorn[standard]" apscheduler tzdata
}
if (-not $NoFrontendDev -and -not (Test-Path (Join-Path $root "frontend\node_modules"))) {
  Write-Host "Installing frontend packages (first run only)..."
  Push-Location (Join-Path $root "frontend"); npm install --silent; Pop-Location
}

# 3. API: uvicorn with --reload, watching backend\ only, so saving a Python file restarts it by itself.
if ($NoScheduler) { $env:IPO_NO_SCHEDULER = "1" } else { Remove-Item Env:\IPO_NO_SCHEDULER -ErrorAction SilentlyContinue }
# the working directory is backend\, so "." is backend\ (avoids quoting a path that contains spaces)
$api = Start-Process -PassThru -WindowStyle Hidden -WorkingDirectory (Join-Path $root "backend") -FilePath $py `
  -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port",$BackendPort,"--reload","--reload-dir","." `
  -RedirectStandardOutput (Join-Path $logs "backend.log") -RedirectStandardError (Join-Path $logs "backend.err.log")
$pids = @{ backend = $api.Id }

# 4. Frontend: Vite dev server, hot reload, forwards /api to the API.
if (-not $NoFrontendDev) {
  $env:VITE_API_PORT = "$BackendPort"
  $web = Start-Process -PassThru -WindowStyle Hidden -WorkingDirectory (Join-Path $root "frontend") -FilePath "npm.cmd" `
    -ArgumentList "run","dev","--","--host","127.0.0.1","--port",$FrontendPort,"--strictPort" `
    -RedirectStandardOutput (Join-Path $logs "frontend.log") -RedirectStandardError (Join-Path $logs "frontend.err.log")
  $pids.frontend = $web.Id
}
$pids | ConvertTo-Json | Set-Content $pidFile

# 5. Wait until both answer, so "started" means usable.
function Wait-Url($url, $seconds) {
  $end = (Get-Date).AddSeconds($seconds)
  while ((Get-Date) -lt $end) {
    try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 $url | Out-Null; return $true } catch { Start-Sleep -Milliseconds 600 }
  }
  return $false
}
$apiOk = Wait-Url "http://127.0.0.1:$BackendPort/api/health" 40
$webOk = $true
if (-not $NoFrontendDev) { $webOk = Wait-Url "http://127.0.0.1:$FrontendPort/" 40 }
Write-Host ""
Write-Host ("API       http://127.0.0.1:{0}   {1}" -f $BackendPort, $(if ($apiOk) { "running" } else { "NOT answering, see data\logs\backend.err.log" }))
if (-not $NoFrontendDev) { Write-Host ("Dashboard http://127.0.0.1:{0}   {1}" -f $FrontendPort, $(if ($webOk) { "running (open this one while developing)" } else { "NOT answering, see data\logs\frontend.err.log" })) }
else { Write-Host ("Dashboard http://127.0.0.1:{0}   served from frontend\dist (run npm run build after frontend changes)" -f $BackendPort) }
Write-Host "Database  data\ipo.db (SQLite, opened by the API)"
Write-Host "Stop with: powershell -File scripts\stop.ps1"
if (-not ($apiOk -and $webOk)) { exit 1 }
