<#
.SYNOPSIS
    Register Windows Scheduled Tasks for nightly encrypted backup (02:00) & monthly restore verification drill.
    Windows parity for scripts/install-host-timers.sh (HG-002 override).
#>
param([switch]$WhatIf)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

$BackupAction = New-ScheduledTaskAction -Execute "pwsh.exe" -Argument "-NoProfile -File `"$RepoRoot\scripts\backup.ps1`" -Label nightly" -WorkingDirectory $RepoRoot
$BackupTrigger = New-ScheduledTaskTrigger -Daily -At 2:00AM

$VerifyAction = New-ScheduledTaskAction -Execute "pwsh.exe" -Argument "-NoProfile -File `"$RepoRoot\scripts\restore-verify.ps1`"" -WorkingDirectory $RepoRoot
$VerifyTrigger = New-ScheduledTaskTrigger -Weekly -WeeksInterval 4 -DaysOfWeek Sunday -At 3:30AM

if ($WhatIf) {
    Write-Host "WHATIF: Would register AegisPM-NightlyBackup (02:00 daily) and AegisPM-RestoreVerify (monthly)."
    exit 0
}

Register-ScheduledTask -TaskName "AegisPM-NightlyBackup" -Action $BackupAction -Trigger $BackupTrigger -Description "AegisPM nightly encrypted backup" -Force | Out-Null
Register-ScheduledTask -TaskName "AegisPM-RestoreVerify" -Action $VerifyAction -Trigger $VerifyTrigger -Description "AegisPM ephemeral restore verification drill" -Force | Out-Null
Write-Host "WINDOWS_TASKS_INSTALLED=OK"
