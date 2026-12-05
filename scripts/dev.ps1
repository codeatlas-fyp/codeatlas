<#
.SYNOPSIS
  Start CodeAtlas locally: Docker Compose (default) or a SQLite fallback.

.EXAMPLE
  ./scripts/dev.ps1                      # Docker Compose, mode taken from .env
  ./scripts/dev.ps1 -Mode fixtures       # Docker Compose in fixture mode
  ./scripts/dev.ps1 -Local -Build        # SQLite + uv, rebuild the React app first
  ./scripts/dev.ps1 -Local -BundleDir D:\runs\v2\store -Mode fixtures

.NOTES
  Reads secrets only from .env (never committed). Prints no secret values.
  Docker: rebuild after every code change (this script always passes --build).
#>
[CmdletBinding()]
param(
  [switch]$Docker,
  [switch]$Local,
  [ValidateSet("fixtures", "live")][string]$Mode,
  [string]$DatabaseUrl = "sqlite:///./local-dev.db",
  [string]$BundleDir = "bundles",
  [switch]$Build
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if ($Docker -and $Local) { throw "Choose -Docker or -Local, not both." }
if (-not (Test-Path .env)) { throw ".env is missing. Copy .env.example to .env and set its values (see docs/local-dev.md)." }
git check-ignore -q .env
if ($LASTEXITCODE -ne 0) { throw ".env is not git-ignored. Stop and fix .gitignore before continuing." }

function Assert-PortFree([int]$Port, [switch]$AllowDocker) {
  $owners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
  foreach ($id in $owners) {
    $name = (Get-Process -Id $id -ErrorAction SilentlyContinue).ProcessName
    if ($AllowDocker -and $name -match "^(com\.docker\.backend|wslrelay|vpnkit)") { continue }
    throw "Port $Port is in use by process $id ($name). Stop it first."
  }
}

if (-not $Local) {
  # ----- Docker Compose (Areej's recipe) -----
  docker version --format "{{.Server.Version}}" *> $null
  if ($LASTEXITCODE -ne 0) { throw "Docker Desktop is not running. Start it and run this script again." }
  Assert-PortFree 8000 -AllowDocker
  # A shell variable wins over .env in Compose, so -Mode overrides .env for this run only.
  if ($PSBoundParameters.ContainsKey("Mode")) { $env:CODEATLAS_SOURCE_MODE = $Mode }
  docker compose up --build -d
  if ($LASTEXITCODE -ne 0) { throw "docker compose up failed. See: docker compose logs migrate api worker --tail 80" }
  docker compose ps -a
  Write-Host "`nOpen http://localhost:8000/app (React) or http://localhost:8000/ (classic). Login: CODEATLAS_WEB_USER from .env."
  return
}

# ----- Local fallback: uv + SQLite (or any URL passed with -DatabaseUrl) -----
Assert-PortFree 8000
if (-not $Mode) { $Mode = "fixtures" }
$runEnv = [ordered]@{
  CODEATLAS_DATABASE_URL = $DatabaseUrl
  CODEATLAS_SOURCE_MODE  = $Mode
  CODEATLAS_BUNDLE_DIR   = $BundleDir
}
foreach ($k in $runEnv.Keys) { Set-Item "Env:$k" $runEnv[$k] }

uv sync
if ($LASTEXITCODE -ne 0) { throw "uv sync failed." }
# alembic reads CODEATLAS_DATABASE_URL from the environment only (migrations/env.py), not from .env.
uv run alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "alembic upgrade head failed." }

if ($Build) {
  Push-Location frontend
  try {
    npm ci
    if ($LASTEXITCODE -ne 0) { throw "npm ci failed." }
    npm run build:local
    if ($LASTEXITCODE -ne 0) { throw "npm run build:local failed." }
  } finally { Pop-Location }
}

# Both windows get the same variables. .env still supplies the key and web login.
$prefix = ($runEnv.Keys | ForEach-Object { "`$env:$_ = '$($runEnv[$_] -replace "'", "''")'" }) -join "; "
$cd = "Set-Location '$($root -replace "'", "''")'"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "$cd; $prefix; uv run uvicorn codeatlas.api.app:app --reload"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "$cd; $prefix; uv run python -m codeatlas.jobs.worker"

$shownUrl = $DatabaseUrl -replace "(://[^:/@]+:)[^@]+@", '$1****@'
Write-Host "Started API and worker windows. Mode=$Mode  Database=$shownUrl  Bundles=$BundleDir"
Write-Host "Open http://127.0.0.1:8000/app (React) or http://127.0.0.1:8000/ (classic)."
