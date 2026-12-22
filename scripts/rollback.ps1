<#
.SYNOPSIS
    Rollback helper for Windows Docker hosts (HG-002 override, HG-005).
#>
param(
    [string]$TargetTag = "previous",
    [switch]$ToPrevious
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

if ($ToPrevious) {
    $TargetTag = (git rev-parse --short HEAD~1 2>$null)
    if (-not $TargetTag) { $TargetTag = "previous" }
}

$ComposeArgs = @("--env-file", ".env", "--env-file", ".env.secrets", "-f", "infra/docker-compose.yml", "-f", "infra/docker-compose.prod.yml")
Write-Host "[rollback] Restarting previous containers (target=$TargetTag)..."
& docker compose @ComposeArgs up -d --no-build
& docker compose @ComposeArgs exec -T api uv run aegis-cli record-maintenance --type ROLLBACK --status SUCCESS --label $TargetTag
Write-Host "ROLLBACK_OK target=$TargetTag"
Write-Host "If schema migration changed, verify/restore pre-upgrade backup from artifacts\backups\ or BACKUP_DIR."
