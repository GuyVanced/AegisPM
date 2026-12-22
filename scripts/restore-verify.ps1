<#
.SYNOPSIS
    Automated ephemeral PostgreSQL restore verification drill (REQ-081, NFR-005).
    Windows PowerShell parity for scripts/restore-verify.sh.
#>
param(
    [string]$BackupFile = "",
    [string]$BackupDir = "",
    [string]$AgeIdentityFile = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

foreach ($ef in @(".env", ".env.secrets")) {
    if (Test-Path $ef) {
        foreach ($line in Get-Content $ef) {
            if ($line -match '^\s*([A-Z0-9_]+)\s*=\s*(.+?)\s*$') {
                [System.Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], "Process")
            }
        }
    }
}

if (-not $BackupDir) {
    $BackupDir = if ($env:BACKUP_DIR) { $env:BACKUP_DIR } else { Join-Path $RepoRoot "artifacts\backups" }
}
if (-not $BackupFile) {
    $Latest = Get-ChildItem -Path $BackupDir -File | Where-Object { $_.Name -like "aegispm-*.tar.gz*" -and -not $_.Name.EndsWith(".sha256") } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $Latest) {
        throw "No backup artifacts found in $BackupDir. Run scripts/backup.ps1 first."
    }
    $BackupFile = $Latest.FullName
}

$ChecksumFile = "$BackupFile.sha256"
if (Test-Path $ChecksumFile) {
    $ExpectedHash = ((Get-Content $ChecksumFile -TotalCount 1) -split '\s+')[0].ToLowerInvariant()
    $ActualHash = (Get-FileHash -Algorithm SHA256 -Path $BackupFile).Hash.ToLowerInvariant()
    if ($ExpectedHash -ne $ActualHash) {
        throw "Checksum mismatch for $BackupFile (expected $ExpectedHash, got $ActualHash)."
    }
    Write-Host "[restore-verify] SHA-256 verified ($ActualHash)."
}

$Stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddHHmmss")
$WorkDir = Join-Path ([System.IO.Path]::GetTempPath()) "aegispm-restore-$Stamp"
New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
$ContainerName = "aegis-restore-check-$Stamp"
$PgUser = if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "aegis_app" }
$PgDb = if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "aegispm" }

try {
    $BundleToExtract = $BackupFile
    if ($BackupFile.EndsWith(".age")) {
        $IdFile = if ($AgeIdentityFile) { $AgeIdentityFile } else { $env:BACKUP_AGE_IDENTITY_FILE }
        if (-not $IdFile -or -not (Test-Path $IdFile)) {
            throw "Encrypted backup requires -AgeIdentityFile or BACKUP_AGE_IDENTITY_FILE."
        }
        $Decrypted = Join-Path $WorkDir "bundle.tar.gz"
        & age -d -i $IdFile -o $Decrypted $BackupFile
        if ($LASTEXITCODE -ne 0) { throw "age decryption failed." }
        $BundleToExtract = $Decrypted
    }

    & tar -xzf $BundleToExtract -C $WorkDir
    if ($LASTEXITCODE -ne 0) { throw "Failed to extract backup bundle." }
    $DumpFile = Join-Path $WorkDir "database.dump"
    if (-not (Test-Path $DumpFile)) { throw "database.dump missing from backup bundle." }

    Write-Host "[restore-verify] Starting ephemeral postgres:16.6-alpine container ($ContainerName)..."
    & docker run -d --rm --name $ContainerName -e POSTGRES_USER=aegis_verify -e POSTGRES_PASSWORD=verifypass -e POSTGRES_DB=aegis_verify postgres:16.6-alpine | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Failed to launch ephemeral Postgres container." }

    $Ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        & docker exec $ContainerName pg_isready -U aegis_verify -d aegis_verify 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { $Ready = $true; break }
        Start-Sleep -Seconds 1
    }
    if (-not $Ready) { throw "Ephemeral Postgres did not become ready in 30s." }

    & docker cp $DumpFile "${ContainerName}:/tmp/database.dump"
    & docker exec $ContainerName pg_restore --no-owner --role=aegis_verify -U aegis_verify -d aegis_verify /tmp/database.dump
    if ($LASTEXITCODE -ne 0) { throw "pg_restore failed." }

    $CheckSql = "SELECT (SELECT version_num FROM alembic_version LIMIT 1) || '|' || (SELECT count(*) FROM users) || '|' || (SELECT count(*) FROM projects) || '|' || (SELECT count(*) FROM tickets) || '|' || (SELECT count(*) FROM audit_events) || '|' || (SELECT count(*) FROM pg_trigger WHERE tgname LIKE '%audit%');"
    $Result = (& docker exec $ContainerName psql -U aegis_verify -d aegis_verify -t -A -c $CheckSql).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $Result) { throw "Integrity query failed." }
    $Parts = $Result -split '\|'
    $Rev = $Parts[0]; $Users = [int]$Parts[1]; $Projects = [int]$Parts[2]; $Tickets = [int]$Parts[3]; $Audits = [int]$Parts[4]; $Triggers = [int]$Parts[5]
    if (-not $Rev -or $Triggers -lt 1) {
        throw "Integrity check failed: rev=$Rev triggers=$Triggers"
    }

    $ComposeArgs = @("--env-file", ".env", "--env-file", ".env.secrets", "-f", "infra/docker-compose.yml")
    if ((Test-Path "infra/docker-compose.prod.yml") -and ($env:APP_ENV -eq "prod")) {
        $ComposeArgs += @("-f", "infra/docker-compose.prod.yml")
    } elseif (Test-Path "infra/docker-compose.dev.yml") {
        $ComposeArgs += @("-f", "infra/docker-compose.dev.yml")
    }
    $DetailsJson = "{`"alembic_rev`":`"$Rev`",`"users`":$Users,`"projects`":$Projects,`"tickets`":$Tickets,`"audit_events`":$Audits,`"audit_triggers`":$Triggers}"
    & docker compose @ComposeArgs exec -T api uv run aegis-cli record-maintenance --type RESTORE_VERIFY --status SUCCESS --label "ephemeral-drill" --artifact-path $BackupFile --details $DetailsJson

    Write-Host "RESTORE_VERIFY_OK rev=$Rev users=$Users projects=$Projects tickets=$Tickets audit_events=$Audits triggers=$Triggers"
} catch {
    Write-Error "RESTORE_VERIFY_FAILED: $_"
    exit 1
} finally {
    & docker rm -f $ContainerName 2>$null | Out-Null
    Remove-Item -Recurse -Force $WorkDir -ErrorAction SilentlyContinue
}
