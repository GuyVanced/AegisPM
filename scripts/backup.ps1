<#
.SYNOPSIS
    Automated encrypted backup for AegisPM (PostgreSQL dump + attachment blobs).
    Windows PowerShell parity for scripts/backup.sh (HG-002 override, REQ-081, NFR-005).
#>
param(
    [string]$BackupDir = "",
    [string]$Label = "nightly",
    [int]$RetentionDays = 30,
    [switch]$AllowUnencryptedDev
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
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

$PgUser = if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "aegis_app" }
$PgDb = if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "aegispm" }
$Stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss")
$WorkDir = Join-Path ([System.IO.Path]::GetTempPath()) "aegispm-backup-$Stamp"
New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null

$ComposeArgs = @("--env-file", ".env", "--env-file", ".env.secrets", "-f", "infra/docker-compose.yml")
if ((Test-Path "infra/docker-compose.prod.yml") -and ($env:APP_ENV -eq "prod")) {
    $ComposeArgs += @("-f", "infra/docker-compose.prod.yml")
} elseif (Test-Path "infra/docker-compose.dev.yml") {
    $ComposeArgs += @("-f", "infra/docker-compose.dev.yml")
}

$FinalArtifact = ""
try {
    Write-Host "[backup] Dumping PostgreSQL database '$PgDb'..."
    $DumpFile = Join-Path $WorkDir "database.dump"
    & docker compose @ComposeArgs exec -T postgres pg_dump --format=custom --no-owner -U $PgUser -f /tmp/aegis_backup.dump $PgDb
    if ($LASTEXITCODE -ne 0) { throw "pg_dump failed." }
    $PgCid = (& docker compose @ComposeArgs ps -q postgres).Trim()
    & docker cp "${PgCid}:/tmp/aegis_backup.dump" $DumpFile
    & docker compose @ComposeArgs exec -T postgres rm -f /tmp/aegis_backup.dump | Out-Null
    if (-not (Test-Path $DumpFile) -or (Get-Item $DumpFile).Length -eq 0) {
        throw "pg_dump produced empty dump."
    }

    Write-Host "[backup] Archiving attachment blobs (excluding secrets)..."
    $BlobsTar = Join-Path $WorkDir "blobs.tar.gz"
    & docker compose @ComposeArgs exec -T api tar -czf /tmp/aegis_blobs.tar.gz -C /var/lib/aegispm blobs
    if ($LASTEXITCODE -eq 0) {
        $ApiCid = (& docker compose @ComposeArgs ps -q api).Trim()
        & docker cp "${ApiCid}:/tmp/aegis_blobs.tar.gz" $BlobsTar
        & docker compose @ComposeArgs exec -T api rm -f /tmp/aegis_blobs.tar.gz | Out-Null
    } else {
        Write-Warning "Blobs archive skipped (directory may be empty)."
    }

    $PlainBundle = Join-Path $BackupDir "aegispm-$Label-$Stamp.tar.gz"
    & tar -czf $PlainBundle -C $WorkDir .
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to package backup tarball."
    }

    $AgePubKey = $env:BACKUP_AGE_PUBLIC_KEY
    $AgeCmd = Get-Command age -ErrorAction SilentlyContinue
    if ($AgePubKey -and $AgeCmd) {
        $EncBundle = "$PlainBundle.age"
        & age -r $AgePubKey -o $EncBundle $PlainBundle
        if ($LASTEXITCODE -ne 0) { throw "age encryption failed." }
        Remove-Item -Force $PlainBundle
        $FinalArtifact = $EncBundle
    } elseif ($AllowUnencryptedDev) {
        Write-Warning "[backup] Running with -AllowUnencryptedDev (no age encryption key configured)."
        $FinalArtifact = $PlainBundle
    } else {
        Remove-Item -Force $PlainBundle -ErrorAction SilentlyContinue
        throw "BACKUP_AGE_PUBLIC_KEY and 'age' binary are required in production. Pass -AllowUnencryptedDev for local dev drills."
    }

    $Hash = (Get-FileHash -Algorithm SHA256 -Path $FinalArtifact).Hash.ToLowerInvariant()
    "$Hash  $(Split-Path -Leaf $FinalArtifact)" | Set-Content -Encoding ascii -Path "$FinalArtifact.sha256"

    # Enforce retention policy
    $Cutoff = (Get-Date).AddDays(-$RetentionDays)
    Get-ChildItem -Path $BackupDir -Filter "aegispm-*" | Where-Object { $_.LastWriteTime -lt $Cutoff } | Remove-Item -Force

    $SizeBytes = (Get-Item $FinalArtifact).Length
    $DetailsJson = "{`"encrypted`":$(if ($FinalArtifact.EndsWith('.age')) {'true'} else {'false'}),`"sha256`":`"$Hash`"}"
    & docker compose @ComposeArgs exec -T api uv run aegis-cli record-maintenance --type BACKUP --status SUCCESS --label $Label --artifact-path $FinalArtifact --size-bytes $SizeBytes --details $DetailsJson

    Write-Host "BACKUP_OK artifact=$FinalArtifact size_bytes=$SizeBytes sha256=$Hash"
} catch {
    Write-Error "BACKUP_FAILED: $_"
    exit 1
} finally {
    Remove-Item -Recurse -Force $WorkDir -ErrorAction SilentlyContinue
}
