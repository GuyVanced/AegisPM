#!/usr/bin/env pwsh
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RepoRoot

function Assert-Ok {
    param([string]$Step)
    if ($LASTEXITCODE -ne 0) {
        throw "Bootstrap step '$Step' failed with exit code $LASTEXITCODE"
    }
}

Write-Output "=== Step 1: Git & Hooks ==="
if (-not (Test-Path ".git")) {
    git init -b main | Out-Null
}
git config core.autocrlf false
git config core.eol lf
git config core.hooksPath .githooks

Write-Output "=== Step 2: Deterministic Env & Secrets ==="
python scripts/init_secrets.py --env-file .env --secrets-file .env.secrets --mode dev
Assert-Ok "init_secrets"
uv run --directory apps/api python ../../scripts/init_secrets.py --verify-only
Assert-Ok "init_secrets_verify"

# Load .env and .env.secrets into process env for smoke/port config
foreach ($ef in @(".env", ".env.secrets")) {
    if (Test-Path $ef) {
        foreach ($line in Get-Content $ef) {
            if ($line -match '^\s*([A-Z0-9_]+)\s*=\s*(.+?)\s*$') {
                [System.Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], "Process")
            }
        }
    }
}

Write-Output "=== Step 3: User-Space Toolchains & Offline Fonts ==="
uv sync --directory apps/api
Assert-Ok "uv_sync"
pnpm --dir apps/web install
Assert-Ok "pnpm_install"
uv run --directory apps/api python ../../scripts/verify_fonts.py --fetch-if-missing
Assert-Ok "verify_fonts"

Write-Output "=== Step 4: Docker Compose Stack Boot ==="
$composeArgs = @("--env-file", ".env", "--env-file", ".env.secrets", "-f", "infra/docker-compose.yml", "-f", "infra/docker-compose.dev.yml")
docker compose @composeArgs up -d --build --wait
Assert-Ok "compose_up"

Write-Output "=== Step 5: Alembic Migrations & Check ==="
docker compose @composeArgs exec -T api uv run alembic upgrade head
Assert-Ok "alembic_upgrade"
docker compose @composeArgs exec -T api uv run alembic check
Assert-Ok "alembic_check"

Write-Output "=== Step 6: Idempotent Admin Bootstrap & Dev Seed ==="
$orgName = if ($env:ORG_NAME) { $env:ORG_NAME } else { "Office Engineering" }
$tz = if ($env:ORG_DEFAULT_TIMEZONE) { $env:ORG_DEFAULT_TIMEZONE } else { "Asia/Kathmandu" }
$adminEmail = if ($env:INITIAL_ADMIN_EMAIL) { $env:INITIAL_ADMIN_EMAIL } else { "admin@office.local" }
$adminName = if ($env:INITIAL_ADMIN_NAME) { $env:INITIAL_ADMIN_NAME } else { "System Admin" }

docker compose @composeArgs exec -T api uv run aegis-cli bootstrap-admin `
    --org-name "$orgName" `
    --timezone "$tz" `
    --email "$adminEmail" `
    --name "$adminName" `
    --password-env INITIAL_ADMIN_PASSWORD
Assert-Ok "bootstrap_admin_1"

# Second run verifies idempotency
docker compose @composeArgs exec -T api uv run aegis-cli bootstrap-admin `
    --org-name "$orgName" `
    --timezone "$tz" `
    --email "$adminEmail" `
    --name "$adminName" `
    --password-env INITIAL_ADMIN_PASSWORD
Assert-Ok "bootstrap_admin_2"

docker compose @composeArgs exec -T api uv run aegis-cli seed --profile dev
Assert-Ok "seed_dev"

Write-Output "=== Step 7: OpenAPI Export & TS Codegen ==="
docker compose @composeArgs exec -T api uv run aegis-cli export-openapi --out /contracts/openapi.json
Assert-Ok "export_openapi"
pnpm --dir apps/web run generate:api-types
Assert-Ok "generate_api_types"
pnpm --dir apps/web exec tsc --noEmit
Assert-Ok "tsc_check"

Write-Output "=== Step 8: Internal TLS CA Export ==="
New-Item -ItemType Directory -Force -Path "infra/certs" | Out-Null
$httpsPort = if ($env:AEGIS_HTTPS_PORT) { $env:AEGIS_HTTPS_PORT } else { "8443" }
$slackPort = if ($env:AEGIS_SLACK_PORT) { $env:AEGIS_SLACK_PORT } else { "9090" }

# Trigger Caddy local CA generation if lazy
for ($i = 0; $i -lt 5; $i++) {
    try {
        [System.Net.ServicePointManager]::ServerCertificateValidationCallback = { $true }
        Invoke-WebRequest -Uri "https://127.0.0.1:${httpsPort}/healthz" -TimeoutSec 3 -UseBasicParsing | Out-Null
    } catch {}
    docker compose @composeArgs cp caddy:/data/caddy/pki/authorities/local/root.crt infra/certs/aegis-root-ca.crt 2>$null
    if ($LASTEXITCODE -eq 0 -and (Test-Path "infra/certs/aegis-root-ca.crt")) { break }
    Start-Sleep -Seconds 2
}
if (-not (Test-Path "infra/certs/aegis-root-ca.crt")) {
    throw "Failed to export Caddy local root CA cert"
}

Write-Output "=== Step 10: Smoke Suite ==="
uv run --directory apps/api python ../../scripts/smoke.py `
    --base-url "https://127.0.0.1:${httpsPort}" `
    --ca-cert "../../infra/certs/aegis-root-ca.crt" `
    --fake-slack-url "http://127.0.0.1:${slackPort}"
Assert-Ok "smoke_suite"

Write-Output "BOOTSTRAP_COMPLETE"
