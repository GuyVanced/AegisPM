#!/usr/bin/env pwsh
param(
    [switch]$Strict
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RepoRoot

$results = @()
$overallExit = 0
$shiftedPorts = @{}

function Add-CheckResult {
    param([string]$Id, [string]$Name, [string]$Status, [string]$Detail)
    $script:results += [PSCustomObject]@{ Id = $Id; Name = $Name; Status = $Status; Detail = $Detail }
}

# DOC-01: Workspace R/W
$probeFile = Join-Path $RepoRoot ".doctor_probe"
try {
    Set-Content -Path $probeFile -Value "probe" -NoNewline -Encoding utf8
    Remove-Item -Path $probeFile -Force
    Add-CheckResult "DOC-01" "Workspace R/W" "PASS" "Writable at $RepoRoot"
} catch {
    Add-CheckResult "DOC-01" "Workspace R/W" "FAIL" $_.Exception.Message
    $overallExit = 3
}

# DOC-02: Git CLI & LF endings
try {
    $gitVer = (git --version) 2>$null
    $autocrlf = (git config --get core.autocrlf) 2>$null
    $hasGitAttr = Test-Path (Join-Path $RepoRoot ".gitattributes")
    if (-not $hasGitAttr) {
        Add-CheckResult "DOC-02" "Git & LF endings" "FAIL" "Missing .gitattributes"
        if ($overallExit -eq 0) { $overallExit = 2 }
    } elseif ($autocrlf -eq "true") {
        git config core.autocrlf false
        git config core.eol lf
        Add-CheckResult "DOC-02" "Git & LF endings" "PASS" "$gitVer (reset core.autocrlf=false)"
    } else {
        Add-CheckResult "DOC-02" "Git & LF endings" "PASS" "$gitVer; autocrlf=$autocrlf"
    }
} catch {
    Add-CheckResult "DOC-02" "Git & LF endings" "FAIL" "git unavailable"
    $overallExit = 3
}

# DOC-03: Docker Engine & Compose v2
try {
    $dockerVer = (docker info --format '{{.ServerVersion}}' 2>$null)
    $composeVer = (docker compose version --short 2>$null)
    if ($LASTEXITCODE -eq 0 -and $dockerVer -and $composeVer) {
        Add-CheckResult "DOC-03" "Docker & Compose v2" "PASS" "Docker $dockerVer; Compose $composeVer"
    } else {
        Add-CheckResult "DOC-03" "Docker & Compose v2" "FAIL" "Docker daemon not responding (HG-001)"
        $overallExit = 3
    }
} catch {
    Add-CheckResult "DOC-03" "Docker & Compose v2" "FAIL" "Docker missing or stopped (HG-001)"
    $overallExit = 3
}

# DOC-04: Disk space >= 15 GB
try {
    $driveName = (Get-Item $RepoRoot).PSDrive.Name
    $drive = Get-PSDrive -Name $driveName
    $freeGB = [math]::Round($drive.Free / 1GB, 2)
    if ($freeGB -ge 15) {
        Add-CheckResult "DOC-04" "Disk Space" "PASS" "${freeGB} GB free on ${driveName}:"
    } else {
        Add-CheckResult "DOC-04" "Disk Space" "FAIL" "Only ${freeGB} GB free (< 15 GB)"
        if ($overallExit -eq 0) { $overallExit = 2 }
    }
} catch {
    Add-CheckResult "DOC-04" "Disk Space" "WARN" "Could not determine free space"
}

# DOC-05: Host Ports (auto-shift in .env.local if non-aegis process holds port)
function Test-PortInUse {
    param([int]$Port)
    $listener = $null
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
        $listener.Start()
        return $false
    } catch {
        return $true
    } finally {
        if ($null -ne $listener) { $listener.Stop() }
    }
}

$aegisPorts = @()
try {
    $psLines = docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml ps --format json 2>$null
    foreach ($l in $psLines) {
        if ($l -match '"PublishedPort":(\d+)') { $aegisPorts += [int]$Matches[1] }
    }
} catch {}

# Load existing overrides from .env.local or .env
$envOverrides = @{}
foreach ($ef in @(".env", ".env.local")) {
    if (Test-Path $ef) {
        foreach ($line in Get-Content $ef) {
            if ($line -match '^\s*([A-Z0-9_]+)\s*=\s*(.+?)\s*$') {
                $envOverrides[$Matches[1]] = $Matches[2]
            }
        }
    }
}

$portSpecs = @(
    @{ Key = "AEGIS_HTTPS_PORT"; Default = 8443; Alt = 8444 },
    @{ Key = "AEGIS_API_PORT";   Default = 8000; Alt = 18000 },
    @{ Key = "AEGIS_WEB_PORT";   Default = 5173; Alt = 15173 },
    @{ Key = "AEGIS_PG_PORT";    Default = 54329; Alt = 54330 },
    @{ Key = "AEGIS_SLACK_PORT"; Default = 9090; Alt = 19090 }
)

$portConflicts = @()
foreach ($spec in $portSpecs) {
    $portVal = if ($envOverrides.ContainsKey($spec.Key)) { [int]$envOverrides[$spec.Key] } else { $spec.Default }
    if ((Test-PortInUse $portVal) -and ($aegisPorts -notcontains $portVal)) {
        $candidate = $spec.Alt
        while ((Test-PortInUse $candidate)) { $candidate++ }
        $shiftedPorts[$spec.Key] = $candidate
        $portConflicts += "$($spec.Key):$portVal->$candidate"
    }
}

if ($shiftedPorts.Count -gt 0) {
    $envLocalPath = Join-Path $RepoRoot ".env.local"
    $existingLines = if (Test-Path $envLocalPath) { Get-Content $envLocalPath } else { @() }
    $kv = [ordered]@{}
    foreach ($line in $existingLines) {
        if ($line -match '^\s*([A-Z0-9_]+)\s*=\s*(.+?)\s*$') { $kv[$Matches[1]] = $Matches[2] }
    }
    foreach ($k in $shiftedPorts.Keys) {
        $kv[$k] = [string]$shiftedPorts[$k]
    }
    if ($shiftedPorts.ContainsKey("AEGIS_HTTPS_PORT")) {
        $kv["APP_BASE_URL"] = "https://127.0.0.1:$($shiftedPorts['AEGIS_HTTPS_PORT'])"
    }
    $out = ($kv.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join "`n"
    [System.IO.File]::WriteAllText($envLocalPath, $out + "`n", [System.Text.UTF8Encoding]::new($false))
    Add-CheckResult "DOC-05" "Host Ports" "PASS" ("Shifted colliding ports in .env.local: " + ($portConflicts -join ", "))
} else {
    Add-CheckResult "DOC-05" "Host Ports" "PASS" "All configured dev ports available"
}

# DOC-06: User-Space Toolchains (uv, node, pnpm)
$uvOk = $null -ne (Get-Command uv -ErrorAction SilentlyContinue)
$nodeOk = $null -ne (Get-Command node -ErrorAction SilentlyContinue)
$pnpmOk = $null -ne (Get-Command pnpm -ErrorAction SilentlyContinue)
if ($uvOk -and $nodeOk -and $pnpmOk) {
    $uvV = (uv --version).Trim()
    $nodeV = (node --version).Trim()
    $pnpmV = (pnpm --version).Trim()
    Add-CheckResult "DOC-06" "User-Space Toolchains" "PASS" "$uvV; node $nodeV; pnpm $pnpmV"
} else {
    $missing = @()
    if (-not $uvOk) { $missing += "uv" }
    if (-not $nodeOk) { $missing += "node" }
    if (-not $pnpmOk) { $missing += "pnpm" }
    Add-CheckResult "DOC-06" "User-Space Toolchains" "FAIL" ("Missing: " + ($missing -join ", "))
    if ($overallExit -eq 0) { $overallExit = 2 }
}

# DOC-07: Network & Cache (non-fatal if offline with caches)
$online = $false
try {
    $resp = Invoke-WebRequest -Uri "https://pypi.org" -Method Head -TimeoutSec 5 -UseBasicParsing -ErrorAction Stop
    if ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 400) { $online = $true }
} catch {
    $online = $false
}
if ($online) {
    Add-CheckResult "DOC-07" "Network & Cache" "PASS" "PyPI reachable"
} else {
    $hasCache = (Test-Path ".cache/uv") -or (Test-Path "apps/api/.venv")
    if ($hasCache) {
        Add-CheckResult "DOC-07" "Network & Cache" "PASS" "Offline with local cache"
    } else {
        Add-CheckResult "DOC-07" "Network & Cache" "FAIL" "Offline and no local cache"
        if ($overallExit -eq 0) { $overallExit = 2 }
    }
}

# DOC-08: Secrets Hygiene
$trackedSecrets = (git ls-files .env.secrets .env.deploy .env.slack.incoming 2>$null)
if ($trackedSecrets) {
    Add-CheckResult "DOC-08" "Secrets Hygiene" "FAIL" "Secret file tracked by git: $trackedSecrets"
    $overallExit = 3
} else {
    Add-CheckResult "DOC-08" "Secrets Hygiene" "PASS" "No secret files tracked in Git"
}

$results | Format-Table -AutoSize | Out-String | Write-Output
$passCount = ($results | Where-Object { $_.Status -eq "PASS" }).Count
$totalCount = $results.Count
if ($overallExit -eq 0 -and $passCount -eq $totalCount) {
    Write-Output "DOCTOR_STATUS=PASS ($passCount/$totalCount checks passed)"
    exit 0
} elseif ($Strict) {
    Write-Output "DOCTOR_STATUS=FAIL ($passCount/$totalCount checks passed, exit=$overallExit)"
    exit $overallExit
} else {
    Write-Output "DOCTOR_STATUS=WARN ($passCount/$totalCount checks passed, exit=$overallExit)"
    exit $overallExit
}
