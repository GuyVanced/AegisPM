<#
.SYNOPSIS
    Zero-surprise idempotent production deploy script for Windows Docker hosts (HG-002 override, HG-005).
#>
param(
    [string]$Tag = "latest",
    [switch]$FirstRun,
    [switch]$VerifyOnly,
    [string]$ReadyUrl = "https://127.0.0.1:8443/readyz",
    [switch]$AllowUnencryptedDev
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

function Test-ReadyEndpoint {
    param([string]$Url)
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $resp = Invoke-WebRequest -Uri $Url -SkipCertificateCheck -TimeoutSec 5 -UseBasicParsing
            if ($resp.StatusCode -eq 200) {
                Write-Host "DEPLOY_READY_OK url=$Url"
                return $true
            }
        } catch {
            Start-Sleep -Seconds 2
        }
    }
    return $false
}

if ($VerifyOnly) {
    if (Test-ReadyEndpoint -Url $ReadyUrl) { exit 0 }
    Write-Error "DEPLOY_VERIFY_FAILED url=$ReadyUrl"
    exit 1
}

Write-Host "[deploy] Preflight checks..."
& docker info | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Docker daemon unreachable." }
if (-not (Test-Path ".env") -or -not (Test-Path ".env.secrets")) {
    throw ".env and .env.secrets are required."
}

$ComposeArgs = @("--env-file", ".env", "--env-file", ".env.secrets", "-f", "infra/docker-compose.yml", "-f", "infra/docker-compose.prod.yml")

if (-not $FirstRun) {
    Write-Host "[deploy] Running mandatory pre-upgrade backup..."
    $bkArgs = @("-NoProfile", "-File", ".\scripts\backup.ps1", "-Label", "pre-upgrade-$Tag")
    if ($AllowUnencryptedDev) { $bkArgs += "-AllowUnencryptedDev" }
    & pwsh @bkArgs
    if ($LASTEXITCODE -ne 0) { throw "Pre-upgrade backup failed — aborting deploy." }
}

Write-Host "[deploy] Building images (tag=$Tag)..."
$env:AEGIS_IMAGE_TAG = $Tag
& docker compose @ComposeArgs build
if ($LASTEXITCODE -ne 0) { throw "Docker compose build failed." }

Write-Host "[deploy] Running one-shot Alembic migration..."
& docker compose @ComposeArgs run --rm --no-deps api uv run alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "Migration failed — aborting before recreating containers." }

Write-Host "[deploy] Recreating api, worker, caddy..."
& docker compose @ComposeArgs up -d --remove-orphans
if ($LASTEXITCODE -ne 0) { throw "docker compose up failed." }

if (-not (Test-ReadyEndpoint -Url $ReadyUrl)) {
    Write-Warning "/readyz failed after 60s — invoking automatic rollback..."
    & pwsh -NoProfile -File .\scripts\rollback.ps1 -ToPrevious
    exit 1
}

& docker compose @ComposeArgs exec -T api uv run aegis-cli record-maintenance --type DEPLOY --status SUCCESS --label $Tag
Write-Host "DEPLOY_OK tag=$Tag"
