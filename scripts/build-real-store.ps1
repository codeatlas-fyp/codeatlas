<#
.SYNOPSIS
Builds a local demo store from the real frozen cases, so the UI can be checked on real data.

.DESCRIPTION
Demo/readiness store for the UI only. It is NOT the official V2 run and must not feed any run
record, score or decision. The store is written outside the repository; it holds contributor
logins, so screenshots of it stay private.

For each case folder in <EvalRepo>\eval\cases (AF-*, AR-*, SP-*; AF-D01 is skipped) it runs:
  uv run codeatlas collect-frozen --case <case> --repo-path <Repos>\<airflow|arrow|spark>
    --store <Out> --frozen-history --cutoff-criteria --criteria-extractor <CriteriaExtractor>
    --c9-rule-version <C9Version>
Exit codes 0, 1 and 2 mean a verdict was produced; any other code is a failure.

-CopyToCompose copies every <hash> folder of the store into the running Compose stack:
  docker compose --env-file .env.compose cp <Out>\<hash> api:/data/bundles/<hash>

.EXAMPLE
.\scripts\build-real-store.ps1 -C9Version 6
.\scripts\build-real-store.ps1 -C9Version 6 -CopyToCompose
#>
param(
    [string]$EvalRepo = 'D:\FYP\codeatlas-eval',
    [string]$Repos = '',
    [string]$Out = 'D:\FYP\codeatlas-local\demo-store',
    [Parameter(Mandatory = $true)][string]$C9Version,
    [string]$CriteriaExtractor = 'criteria@0.2.1',
    [switch]$CopyToCompose
)

$ErrorActionPreference = 'Stop'

function Stop-Build([string]$Message) {
    Write-Host "STOP: $Message" -ForegroundColor Red
    exit 3
}

function Get-FullPath([string]$Path) {
    return [System.IO.Path]::GetFullPath($Path).TrimEnd('\', '/')
}

function Test-Inside([string]$Child, [string]$Parent) {
    # Compare with one separator style so the check also holds on Linux/macOS PowerShell (CI).
    $c = (Get-FullPath $Child).Replace('\', '/') + '/'
    $p = (Get-FullPath $Parent).Replace('\', '/') + '/'
    return $c.StartsWith($p, [System.StringComparison]::OrdinalIgnoreCase)
}

# Resolved here, not in param(): $PSScriptRoot is empty in parameter defaults on PowerShell 5.1.
$RepoRoot = Get-FullPath (Join-Path $PSScriptRoot '..')
# [IO.Path]::Combine, not Join-Path: Join-Path fails when the default D:\ drive does not exist.
if (-not $Repos) { $Repos = [System.IO.Path]::Combine($EvalRepo, 'eval', 'repos') }
$EvalRepo = Get-FullPath $EvalRepo
$Repos = Get-FullPath $Repos
$Out = Get-FullPath $Out
$CasesDir = [System.IO.Path]::Combine($EvalRepo, 'eval', 'cases')

# ---- where the store may go ----
if (Test-Inside $Out $RepoRoot) { Stop-Build "-Out $Out is inside the codeatlas repository." }
if (Test-Inside $Out $EvalRepo) { Stop-Build "-Out $Out is inside codeatlas-eval." }
$segments = $Out -split '[\\/]'
foreach ($segment in $segments) {
    if ($segment -match '^(run|runs|stores)$') {
        Stop-Build "-Out $Out has a '$segment' folder in its path; official runs use those names."
    }
}
if (Test-Path $Out) {
    foreach ($name in 'run', 'runs', 'stores') {
        if (Test-Path (Join-Path $Out $name)) {
            Stop-Build "-Out $Out contains a '$name' folder; official runs use that name."
        }
    }
}

# ---- copy an existing store into Compose ----
if ($CopyToCompose) {
    if (-not (Test-Path $Out)) { Stop-Build "no store at $Out; build it first." }
    $folders = @(Get-ChildItem $Out -Directory | Where-Object { $_.Name -match '^[0-9a-f]{64}$' })
    if ($folders.Count -eq 0) { Stop-Build "no <hash> folders in $Out." }
    Push-Location $RepoRoot
    $ErrorActionPreference = 'Continue'  # docker writes progress to stderr (see the build loop)
    try {
        foreach ($folder in $folders) {
            docker compose --env-file .env.compose cp $folder.FullName "api:/data/bundles/$($folder.Name)"
            if ($LASTEXITCODE -ne 0) { Stop-Build "docker compose cp failed for $($folder.Name)." }
            Write-Host "copied $($folder.Name)"
        }
    }
    finally { Pop-Location }
    Write-Host "copied $($folders.Count) bundle folder(s) into api:/data/bundles"
    exit 0
}

# Every collection gets a new run id, so its bundle hash differs from an earlier build of the
# same case: building into a store that already holds bundles would list each case twice.
if (Test-Path $Out) {
    $existing = @(Get-ChildItem $Out -Directory | Where-Object { $_.Name -match '^[0-9a-f]{64}$' })
    if ($existing.Count -gt 0) {
        Stop-Build "$Out already holds $($existing.Count) bundle folder(s). Use a new -Out, or empty it first."
    }
}

# ---- inputs ----
if (-not (Test-Path $CasesDir)) { Stop-Build "no cases folder at $CasesDir." }
$repoFor = @{ 'AF' = 'airflow'; 'AR' = 'arrow'; 'SP' = 'spark' }
$cases = @(Get-ChildItem $CasesDir -Directory |
        Where-Object { $_.Name -match '^(AF|AR|SP)-' -and $_.Name -ne 'AF-D01' } |
        Sort-Object Name)
if ($cases.Count -eq 0) { Stop-Build "no AF-*, AR-* or SP-* case folders in $CasesDir." }

foreach ($case in $cases) {
    if (-not (Test-Path (Join-Path $case.FullName 'sources'))) {
        Stop-Build "$($case.Name) has no sources\ folder. Unpack the case sources from the Drive zips first."
    }
}

# A blobless clone fails the collection on the first blob it lacks. A clone that still has the
# blob:none setting but holds every object (nothing is printed as missing) is complete.
$checked = @{}
foreach ($case in $cases) {
    $name = $repoFor[$case.Name.Substring(0, 2)]
    if ($checked.ContainsKey($name)) { continue }
    $path = Join-Path $Repos $name
    if (-not (Test-Path (Join-Path $path '.git'))) { Stop-Build "no git repository at $path." }
    $filter = git -C $path config --get remote.origin.partialclonefilter
    if ($filter) {
        Write-Host "checking $name for missing objects (it has partialclonefilter=$filter) ..."
        $missing = @(git -C $path rev-list --objects --all --missing=print | Where-Object { $_.StartsWith('?') }).Count
        if ($missing -gt 0) {
            Stop-Build "$path is a blobless clone with $missing missing object(s). Use a full clone."
        }
        Write-Host "  $name has partialclonefilter=$filter but no missing objects; continuing."
    }
    $checked[$name] = $true
}

# ---- build ----
New-Item -ItemType Directory -Force $Out | Out-Null
$sha = (git -C $RepoRoot rev-parse HEAD).Trim()
$dirty = if (git -C $RepoRoot status --porcelain) { ' (working tree has uncommitted changes)' } else { '' }
$command = "uv run codeatlas collect-frozen --case <EvalRepo>\eval\cases\<case> " +
"--repo-path <Repos>\<airflow|arrow|spark> --store `"$Out`" --frozen-history --cutoff-criteria " +
"--criteria-extractor $CriteriaExtractor --c9-rule-version $C9Version"
$readme = @(
    'Demo/readiness store for the UI only. NOT the official V2 run. Must not feed any run record, score or decision.',
    '',
    "Built: $((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'))",
    "codeatlas SHA: $sha$dirty",
    "Script: scripts\build-real-store.ps1 -EvalRepo `"$EvalRepo`" -Repos `"$Repos`" -Out `"$Out`" -C9Version $C9Version -CriteriaExtractor $CriteriaExtractor",
    "Command per case: $command",
    "Flags: --frozen-history --cutoff-criteria --criteria-extractor $CriteriaExtractor --c9-rule-version $C9Version",
    "Cases: $($cases.Name -join ', ')",
    '',
    'The bundles hold contributor logins: keep screenshots of this store private.'
)
Set-Content -Path (Join-Path $Out 'DEMO_STORE_README.txt') -Value $readme -Encoding utf8

$logDir = Join-Path $Out 'logs'
New-Item -ItemType Directory -Force $logDir | Out-Null
$results = @()
Push-Location $RepoRoot
try {
    foreach ($case in $cases) {
        $repoPath = Join-Path $Repos $repoFor[$case.Name.Substring(0, 2)]
        $log = Join-Path $logDir "$($case.Name).log"
        $started = Get-Date
        # The CLI logs to stderr. With 'Stop', Windows PowerShell 5.1 turns each stderr line of a
        # native command into a terminating error, so the call runs with 'Continue'.
        $ErrorActionPreference = 'Continue'
        $output = & uv run codeatlas collect-frozen --case $case.FullName --repo-path $repoPath `
            --store $Out --frozen-history --cutoff-criteria --criteria-extractor $CriteriaExtractor `
            --c9-rule-version $C9Version 2>&1 | ForEach-Object { "$_" }
        $code = $LASTEXITCODE
        $ErrorActionPreference = 'Stop'
        $seconds = [int]((Get-Date) - $started).TotalSeconds
        $output | Set-Content -Path $log -Encoding utf8
        $bundle = ($output | Select-String '^bundle\s+([0-9a-f]{64})' | Select-Object -First 1)
        $verdict = ($output | Select-String '^verdict\s+(\S+)' | Select-Object -First 1)
        $row = [pscustomobject]@{
            case    = $case.Name
            exit    = $code
            bundle  = if ($bundle) { $bundle.Matches[0].Groups[1].Value } else { '-' }
            verdict = if ($code -in 0, 1, 2 -and $verdict) { $verdict.Matches[0].Groups[1].Value } else { 'FAILED' }
            seconds = $seconds
        }
        $results += $row
        Write-Host ("{0,-7} exit {1}  {2}  {3}  ({4}s)" -f $row.case, $row.exit, $row.bundle, $row.verdict, $row.seconds)
    }
}
finally { Pop-Location }

$results | Export-Csv -Path (Join-Path $Out 'results.csv') -NoTypeInformation -Encoding utf8
Write-Host ''
Write-Host 'Verdict counts:'
$results | Group-Object verdict | Sort-Object Name | ForEach-Object { Write-Host ("  {0,-8} {1}" -f $_.Name, $_.Count) }
$failed = @($results | Where-Object { $_.verdict -eq 'FAILED' })
if ($failed.Count -gt 0) {
    Write-Host "$($failed.Count) case(s) failed; see $logDir" -ForegroundColor Red
    exit 1
}
exit 0
