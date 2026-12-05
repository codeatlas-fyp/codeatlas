<#
.SYNOPSIS
  Start CodeAtlas locally: Docker Compose (default) or a SQLite fallback.

.EXAMPLE
  ./scripts/dev.ps1                      # Docker Compose, mode taken from .env.compose
  ./scripts/dev.ps1 -Mode fixtures       # Docker Compose in fixture mode
  ./scripts/dev.ps1 -Local -Build        # SQLite + uv, rebuild the React app first
  ./scripts/dev.ps1 -Local -BundleDir D:\runs\v2\store -Mode fixtures

.NOTES
  Compose reads its secrets from .env.compose (git-ignored, never committed), passed with
  --env-file. There is deliberately no root .env: WebSettings reads a root .env, which would turn
  on Basic Auth for local uv runs and for the test suite.
  Prints no secret values. Docker: rebuild after every code change (this script passes --build).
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
$EnvFile = ".env.compose"

if ($Docker -and $Local) { throw "Choose -Docker or -Local, not both." }
if (Test-Path .env) {
  Write-Warning "A root .env exists. WebSettings reads it, so local runs and tests get Basic Auth. Rename it to $EnvFile."
}

function Assert-PortFree([int]$Port, [switch]$AllowDocker) {
  $owners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
  foreach ($id in $owners) {
    $name = (Get-Process -Id $id -ErrorAction SilentlyContinue).ProcessName
    if ($AllowDocker -and $name -match "^(com\.docker\.backend|wslrelay|vpnkit)") { continue }
    throw "Port $Port is in use by process $id ($name). Stop it first."
  }
}

function Read-EnvFile([string]$Path) {
  $values = [ordered]@{}
  if (Test-Path $Path) {
    Get-Content $Path | ForEach-Object { if ($_ -match '^([A-Z_]+)=(.*)$') { $values[$Matches[1]] = $Matches[2] } }
  }
  return $values
}

function New-UrlSafeSecret([int]$Length = 32) {
  # Letters and digits only: Compose puts POSTGRES_PASSWORD into the database URL.
  $chars = [char[]]"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
  $bytes = New-Object byte[] $Length
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
}

function New-ComposeEnvFile {
  # Copy .env.example and replace its placeholders with generated values.
  $key = (uv run --with cryptography python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())" 2>$null | Select-Object -Last 1).Trim()
  if ($key.Length -ne 44) { throw "Could not generate a Fernet key with uv." }
  $generated = @{
    POSTGRES_PASSWORD        = New-UrlSafeSecret
    CODEATLAS_CREDENTIAL_KEY = $key
    CODEATLAS_WEB_USER       = $env:USERNAME.ToLowerInvariant()
    CODEATLAS_WEB_PASSWORD   = New-UrlSafeSecret
    CODEATLAS_SOURCE_MODE    = "fixtures"
  }
  $lines = Get-Content .env.example | ForEach-Object {
    if ($_ -match '^([A-Z_]+)=' -and $generated.ContainsKey($Matches[1])) { "$($Matches[1])=$($generated[$Matches[1]])" } else { $_ }
  }
  [System.IO.File]::WriteAllLines((Join-Path $root $EnvFile), [string[]]$lines, (New-Object System.Text.UTF8Encoding($false)))
  Write-Host "Created $EnvFile from .env.example with generated values (masked):"
  (Read-EnvFile $EnvFile).GetEnumerator() | ForEach-Object {
    $v = [string]$_.Value
    Write-Host ("  {0}={1}... ({2} characters)" -f $_.Key, $v.Substring(0, [Math]::Min(4, $v.Length)), $v.Length)
  }
  Write-Host "Keep a copy of CODEATLAS_CREDENTIAL_KEY in a password manager."
}

if (-not $Local) {
  # ----- Docker Compose (Areej's recipe), secrets from .env.compose -----
  docker version --format "{{.Server.Version}}" *> $null
  if ($LASTEXITCODE -ne 0) { throw "Docker Desktop is not running. Start it and run this script again." }
  if (-not (Test-Path $EnvFile)) { New-ComposeEnvFile }
  git check-ignore -q $EnvFile
  if ($LASTEXITCODE -ne 0) {
    throw "$EnvFile is not git-ignored. Add '$EnvFile' to .git/info/exclude (or .gitignore) before continuing."
  }
  Assert-PortFree 8000 -AllowDocker
  # A shell variable wins over the env file in Compose, so -Mode overrides it for this run only.
  if ($PSBoundParameters.ContainsKey("Mode")) { $env:CODEATLAS_SOURCE_MODE = $Mode }
  docker compose --env-file $EnvFile up --build -d
  if ($LASTEXITCODE -ne 0) { throw "docker compose up failed. See: docker compose --env-file $EnvFile logs migrate api worker --tail 80" }
  docker compose --env-file $EnvFile ps -a
  Write-Host "`nOpen http://localhost:8000/app (React) or http://localhost:8000/ (classic)."
  Write-Host "Login: CODEATLAS_WEB_USER and CODEATLAS_WEB_PASSWORD from $EnvFile."
  return
}

# ----- Local fallback: uv + SQLite (or any URL passed with -DatabaseUrl) -----
# No env file is read here, so local runs have no Basic Auth. The two windows below inherit these
# variables from this process, so no value appears on a command line.
Assert-PortFree 8000
if (-not $Mode) { $Mode = "fixtures" }
$env:CODEATLAS_DATABASE_URL = $DatabaseUrl
$env:CODEATLAS_SOURCE_MODE = $Mode
$env:CODEATLAS_BUNDLE_DIR = $BundleDir
if ($Mode -eq "live") {
  # Live connections store tokens encrypted with the Fernet key; reuse the one from .env.compose.
  $key = (Read-EnvFile $EnvFile)["CODEATLAS_CREDENTIAL_KEY"]
  if (-not $key) { throw "Live mode needs CODEATLAS_CREDENTIAL_KEY. Create $EnvFile first (run this script without -Local)." }
  $env:CODEATLAS_CREDENTIAL_KEY = $key
}

uv sync
if ($LASTEXITCODE -ne 0) { throw "uv sync failed." }
# alembic reads CODEATLAS_DATABASE_URL from the environment (migrations/env.py).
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

$cd = "Set-Location '$($root -replace "'", "''")'"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "$cd; uv run uvicorn codeatlas.api.app:app --reload"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "$cd; uv run python -m codeatlas.jobs.worker"

$shownUrl = $DatabaseUrl -replace "(://[^:/@]+:)[^@]+@", '$1****@'
Write-Host "Started API and worker windows. Mode=$Mode  Database=$shownUrl  Bundles=$BundleDir"
Write-Host "Open http://127.0.0.1:8000/app (React) or http://127.0.0.1:8000/ (classic). No login on a local run."
