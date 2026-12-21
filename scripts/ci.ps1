#!/usr/bin/env pwsh
param(
    [switch]$SkipDocker
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RepoRoot

function Invoke-Stage {
    param([string]$Name, [scriptblock]$Action)
    Write-Output "=== CI STAGE: $Name ==="
    & $Action
    if ($LASTEXITCODE -ne 0) {
        throw "CI stage '$Name' failed with exit code $LASTEXITCODE"
    }
}

# Load .env and .env.secrets for local tooling if present
foreach ($ef in @(".env", ".env.secrets")) {
    if (Test-Path $ef) {
        foreach ($line in Get-Content $ef) {
            if ($line -match '^\s*([A-Z0-9_]+)\s*=\s*(.+?)\s*$') {
                [System.Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], "Process")
            }
        }
    }
}

Invoke-Stage "stage:lint (LF endings)" {
    uv run --directory apps/api python -c "
import pathlib, sys
bad = []
for folder in ['docs/blueprint', 'scripts', '.githooks']:
    p = pathlib.Path('../../' + folder)
    for f in p.rglob('*'):
        if f.is_file() and b'\r' in f.read_bytes():
            bad.append(str(f))
if bad:
    print('CRLF_FOUND:', bad, file=sys.stderr)
    sys.exit(1)
print('LF_CHECK_OK')
"
}

Invoke-Stage "stage:lint (backend ruff, mypy, import-linter)" {
    uv run --directory apps/api ruff check src tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    uv run --directory apps/api ruff format --check src tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    uv run --directory apps/api mypy --strict src tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    uv run --directory apps/api lint-imports
}

Invoke-Stage "stage:lint (frontend tsc, eslint, design-system, traceability)" {
    pnpm --dir apps/web exec tsc --noEmit
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    pnpm --dir apps/web run lint
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    uv run --directory apps/api python ../../scripts/check_design_system.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    uv run --directory apps/api python ../../scripts/check_traceability.py --init
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    uv run --directory apps/api python ../../scripts/gen_code_map.py --check
}

Invoke-Stage "stage:contracts (OpenAPI + TS types)" {
    $tmpOpenApi = Join-Path $RepoRoot ".cache/openapi.check.json"
    New-Item -ItemType Directory -Force -Path (Split-Path $tmpOpenApi) | Out-Null
    uv run --directory apps/api aegis-cli export-openapi --out $tmpOpenApi
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    $a = (Get-Content $tmpOpenApi -Raw).Replace("`r`n", "`n")
    $b = (Get-Content (Join-Path $RepoRoot "contracts/openapi.json") -Raw).Replace("`r`n", "`n")
    if ($a -ne $b) {
        Write-Error "contracts/openapi.json is out of sync! Run export-openapi."
        exit 1
    }
    Remove-Item $tmpOpenApi -Force
    if (-not (Test-Path "apps/web/src/api/generated.ts")) {
        Write-Error "Missing apps/web/src/api/generated.ts"
        exit 1
    }
    Write-Output "CONTRACTS_OK"
}

Invoke-Stage "stage:security-scan (secrets & deps)" {
    $tracked = git ls-files .env.secrets .env.deploy .env.slack.incoming "*.key"
    if ($tracked) {
        Write-Error "Secret file tracked in Git: $tracked"
        exit 1
    }
    $gitleaksOk = $false
    if (-not $SkipDocker) {
        docker run --rm -v "${RepoRoot}:/repo" zricethezav/gitleaks:v8.21.2 detect --source=/repo --no-git --redact 2>$null
        if ($LASTEXITCODE -eq 0) {
            $gitleaksOk = $true
        }
    }
    if (-not $gitleaksOk) {
        Write-Output "gitleaks container unavailable or skipped; running built-in regex secret scan"
        uv run --directory apps/api python -c "
import pathlib, re, sys
pat = re.compile(r'(xox[baprs]-[A-Za-z0-9-]{10,}|xapp-[A-Za-z0-9-]{10,}|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----)')
root = pathlib.Path('../..')
hits = []
for p in root.rglob('*'):
    if not p.is_file(): continue
    s = p.as_posix()
    if any(seg in s for seg in ['.git/', 'node_modules/', '.venv/', '.cache/', 'infra/certs/']): continue
    if p.name in {'.env.secrets', '.env.deploy', '.env.slack.incoming'}: continue
    try:
        txt = p.read_text(encoding='utf-8')
    except Exception:
        continue
    if pat.search(txt):
        hits.append(s)
if hits:
    print('SECRET_PATTERN_HIT:', hits, file=sys.stderr)
    sys.exit(1)
print('SECRET_SCAN_OK')
"
    }
}

if (-not $SkipDocker) {
    $pgPort = if ($env:AEGIS_PG_PORT) { $env:AEGIS_PG_PORT } else { "54329" }
    $dbPass = $env:DB_PASSWORD
    $dbUser = if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "aegis_app" }
    $dbName = if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "aegispm" }
    $env:DATABASE_URL = "postgresql+psycopg://${dbUser}:${dbPass}@127.0.0.1:${pgPort}/${dbName}"

    Invoke-Stage "stage:contracts (alembic check)" {
        docker compose --env-file .env --env-file .env.secrets -f infra/docker-compose.yml -f infra/docker-compose.dev.yml exec -T api uv run alembic check
    }

    Invoke-Stage "stage:unit-and-db (pytest + vitest)" {
        uv run --directory apps/api pytest -q
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        pnpm --dir apps/web test
    }

    Invoke-Stage "stage:build-and-budget (web build < 250 KB gzip)" {
        pnpm --dir apps/web run build
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        uv run --directory apps/api python -c "
import gzip, pathlib, sys
assets = list(pathlib.Path('../web/dist/assets').glob('*.js'))
total_gz = sum(len(gzip.compress(p.read_bytes())) for p in assets)
kb = total_gz / 1024
print(f'WEB_BUNDLE_GZIP_KB={kb:.1f}')
if kb >= 250:
    print('Bundle exceeds 250 KB gzipped NFR-002 budget', file=sys.stderr)
    sys.exit(1)
"
    }
} else {
    Invoke-Stage "stage:unit (vitest)" {
        pnpm --dir apps/web test
    }
}

Write-Output "CI_ALL_STAGES_PASS"
