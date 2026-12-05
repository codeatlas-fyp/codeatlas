<#
.SYNOPSIS
  End-to-end check of a fixture-mode evaluation against a running CodeAtlas.

.DESCRIPTION
  health -> setup -> Jira and GitHub catalogs -> PUT project-config -> list pull requests ->
  POST /api/evaluations (new Idempotency-Key) -> poll until succeeded or failed ->
  GET the case -> GET replay (must match). Also probes /api/evaluation-stages and
  /api/cases/{hash}/view, which exist only once the view API is merged (reported, not required).

  Reads CODEATLAS_WEB_USER and CODEATLAS_WEB_PASSWORD from .env.compose (override with -EnvFile)
  for Basic Auth and never prints
  them. Sends Origin and JSON on every write, as the API requires. Run it after
  ./scripts/dev.ps1 with CODEATLAS_SOURCE_MODE=fixtures.

.EXAMPLE
  ./scripts/e2e.ps1                               # Docker Compose on http://localhost:8000
  ./scripts/e2e.ps1 -Base http://127.0.0.1:8000   # local uv run
  ./scripts/e2e.ps1 -PullRequest 2

.NOTES
  Exit codes: 0 success, 1 a request failed, 2 the evaluation did not succeed, 3 replay mismatch.
#>
[CmdletBinding()]
param(
  [string]$Base = "http://localhost:8000",
  [string]$EnvFile = "",
  [int]$PullRequest = 0,
  [int]$TimeoutSec = 180
)
$ErrorActionPreference = "Stop"
# $PSScriptRoot is empty inside param() defaults on Windows PowerShell 5.1, so resolve it here.
if (-not $EnvFile) { $EnvFile = Join-Path (Split-Path -Parent $PSScriptRoot) ".env.compose" }

$settings = @{}
if (Test-Path $EnvFile) {
  Get-Content $EnvFile | ForEach-Object { if ($_ -match '^([A-Z_]+)=(.*)$') { $settings[$Matches[1]] = $Matches[2] } }
}
$headers = @{ Accept = "application/json" }
$user = $settings["CODEATLAS_WEB_USER"]; $password = $settings["CODEATLAS_WEB_PASSWORD"]
if ($user -and $password) {
  $headers.Authorization = "Basic " + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("${user}:${password}"))
}

function Invoke-Api([string]$Method, [string]$Path, $Body = $null, [hashtable]$Extra = @{}, [switch]$Optional) {
  $h = $headers.Clone()
  if ($Method -ne "GET") { $h.Origin = $Base }
  foreach ($k in $Extra.Keys) { $h[$k] = $Extra[$k] }
  $params = @{ Method = $Method; Uri = "$Base$Path"; Headers = $h; UseBasicParsing = $true }
  if ($null -ne $Body) { $params.Body = ($Body | ConvertTo-Json -Compress); $params.ContentType = "application/json" }
  try {
    $response = Invoke-WebRequest @params
    Write-Host ("PASS {0} {1} -> {2}" -f $Method, $Path, $response.StatusCode)
    if (-not $response.Content) { return $null }
    # Windows PowerShell 5.1 emits a JSON array as one object; returning a variable unrolls it.
    $data = $response.Content | ConvertFrom-Json
    return $data
  } catch {
    $r = $_.Exception.Response
    $code = if ($r) { [int]$r.StatusCode } else { "no response" }
    if ($Optional) { Write-Host ("INFO {0} {1} -> {2} (not available on this build)" -f $Method, $Path, $code); return $null }
    Write-Host ("FAIL {0} {1} -> {2}: {3}" -f $Method, $Path, $code, $_.Exception.Message)
    exit 1
  }
}

Write-Host "== 1. health, setup, catalogs"
$health = Invoke-Api GET "/health"
Write-Host "   version $($health.version), commit $($health.commit)"
$setup = Invoke-Api GET "/api/setup"
Write-Host "   source_mode: $($setup.source_mode)"
if ($setup.source_mode -ne "fixtures") { Write-Host "   WARNING: not in fixture mode; this check is meant for fixtures." }
$jira = @(Invoke-Api GET "/api/jira/projects")
$repos = @(Invoke-Api GET "/api/github/repositories")
$jiraKey = $jira[0].key; $repo = $repos[0].full_name
Write-Host "   using Jira project $jiraKey and repository $repo"

Write-Host "== 2. project config"
Invoke-Api PUT "/api/project-config" @{ jira_project = $jiraKey; github_repository = $repo } | Out-Null

Write-Host "== 3. pull requests"
$owner, $name = $repo -split "/", 2
$prs = @(Invoke-Api GET "/api/github/repositories/$([uri]::EscapeDataString($owner))/$([uri]::EscapeDataString($name))/pull-requests")
$prs | ForEach-Object { Write-Host ("   PR #{0} - {1} - {2}" -f $_.number, $_.title, $_.author) }
$number = if ($PullRequest) { $PullRequest } else { $prs[0].number }
if (-not $number) { Write-Host "FAIL no open pull request"; exit 1 }

Write-Host "== 4. submit PR #$number"
$accepted = Invoke-Api POST "/api/evaluations" @{ pull_request_number = $number } @{ "Idempotency-Key" = [guid]::NewGuid().ToString() }
$id = $accepted.id
Write-Host "   evaluation $id (reused: $($accepted.reused))"

Write-Host "== 5. poll every 2 s for up to $TimeoutSec s"
$start = Get-Date; $last = ""; $job = $null; $warned = $false
while (((Get-Date) - $start).TotalSeconds -lt $TimeoutSec) {
  $job = Invoke-RestMethod -Uri "$Base/api/evaluations/$id" -Headers $headers -UseBasicParsing
  $seconds = [int]((Get-Date) - $start).TotalSeconds
  $now = "$($job.status) / $($job.stage)"
  if ($now -ne $last) { Write-Host ("   t+{0,3}s  {1}" -f $seconds, $now); $last = $now }
  if ($job.status -eq "queued" -and $seconds -ge 30 -and -not $warned) {
    Write-Host "   still queued after 30 s: is the worker running? (docker compose logs worker --tail 80)"; $warned = $true
  }
  if ($job.status -in @("succeeded", "failed")) { break }
  Start-Sleep -Seconds 2
}
Write-Host "   $(@($job.events).Count) stage events recorded"
if ($job.status -ne "succeeded") { Write-Host "FAIL evaluation ended as '$($job.status)': $($job.error)"; exit 2 }

Write-Host "== 6. case and replay"
$case = Invoke-Api GET "/api/evaluations/$id/case"
$hash = $case.bundle_hash
Write-Host "   verdict $($case.verdict.value), bundle $hash"
$replay = Invoke-Api GET "/api/cases/$hash/replay"
Write-Host "   replay match=$($replay.match) refused=$($replay.refused)"
$stages = Invoke-Api GET "/api/evaluation-stages" -Optional
if ($stages) { Write-Host "   evaluation-stages schema_version $($stages.schema_version)" }
$view = Invoke-Api GET "/api/cases/$hash/view" -Optional
if ($view) { Write-Host "   case view schema_version $($view.schema_version)" }

if ($replay.match -ne $true) { Write-Host "FAIL replay did not match"; exit 3 }
Write-Host "OK evaluation $id succeeded with verdict $($case.verdict.value); replay matches."
