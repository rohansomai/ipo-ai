<#
  Stops everything scripts\start.ps1 started: the API (and its auto-reload child) and the React dev server.
  Safe to run when nothing is running.
#>
param(
  [int]$BackendPort = 8000,
  [int]$FrontendPort = 5173,
  [switch]$Quiet
)
$pidFile = Join-Path $PSScriptRoot ".pids.json"
$killed = @()

function Stop-Tree($id) {
  if ($id -and (Get-Process -Id $id -ErrorAction SilentlyContinue)) {
    & taskkill.exe /PID $id /T /F 2>&1 | Out-Null          # /T takes the reload child and npm's node child with it
    $script:killed += $id
  }
}

# 1. The processes recorded by start.ps1.
if (Test-Path $pidFile) {
  try { $p = Get-Content $pidFile -Raw | ConvertFrom-Json; Stop-Tree $p.backend; Stop-Tree $p.frontend } catch { }
  Remove-Item $pidFile -ErrorAction SilentlyContinue
}
# 2. Anything still listening on the two ports (a server started by hand, or a child that outlived its parent).
foreach ($port in $BackendPort, $FrontendPort) {
  Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Tree $_.OwningProcess }
}
if (-not $Quiet) {
  if ($killed.Count) { Write-Host ("Stopped {0} process(es)." -f $killed.Count) } else { Write-Host "Nothing was running." }
}
