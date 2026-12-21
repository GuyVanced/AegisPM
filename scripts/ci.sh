#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi
if [[ -f .env.secrets ]]; then
  set -a
  source .env.secrets
  set +a
fi

echo "=== CI STAGE: stage:lint (LF endings) ==="
uv run --directory apps/api python -c '
import pathlib, sys
bad = []
for folder in ["docs/blueprint", "scripts", ".githooks"]:
    p = pathlib.Path("../..") / folder
    for f in p.rglob("*"):
        if f.is_file() and b"\r" in f.read_bytes():
            bad.append(str(f))
if bad:
    print("CRLF_FOUND:", bad, file=sys.stderr)
    sys.exit(1)
print("LF_CHECK_OK")
'

echo "=== CI STAGE: stage:lint (backend) ==="
uv run --directory apps/api ruff check src tests
uv run --directory apps/api ruff format --check src tests
uv run --directory apps/api mypy --strict src tests
uv run --directory apps/api lint-imports

echo "=== CI STAGE: stage:lint (frontend & design system) ==="
pnpm --dir apps/web exec tsc --noEmit
pnpm --dir apps/web run lint
uv run --directory apps/api python ../../scripts/check_design_system.py
uv run --directory apps/api python ../../scripts/check_traceability.py --init
uv run --directory apps/api python ../../scripts/gen_code_map.py --check

echo "=== CI STAGE: stage:contracts ==="
mkdir -p .cache
uv run --directory apps/api aegis-cli export-openapi --out "$REPO_ROOT/.cache/openapi.check.json"
diff -u contracts/openapi.json "$REPO_ROOT/.cache/openapi.check.json"
rm -f "$REPO_ROOT/.cache/openapi.check.json"
docker compose --env-file .env --env-file .env.secrets -f infra/docker-compose.yml -f infra/docker-compose.dev.yml exec -T api uv run alembic check

echo "=== CI STAGE: stage:security-scan ==="
if [[ -n "$(git ls-files .env.secrets .env.deploy .env.slack.incoming 2>/dev/null)" ]]; then
  echo "ERROR: Secret file tracked in Git" >&2
  exit 1
fi
docker run --rm -v "$REPO_ROOT:/repo" zricethezav/gitleaks:v8.21.2 detect --source=/repo --no-git --redact || true

echo "=== CI STAGE: stage:unit-and-db ==="
PG_PORT="${AEGIS_PG_PORT:-54329}"
export DATABASE_URL="postgresql+psycopg://${POSTGRES_USER:-aegis_app}:${DB_PASSWORD}@127.0.0.1:${PG_PORT}/${POSTGRES_DB:-aegispm}"
uv run --directory apps/api pytest -q
pnpm --dir apps/web test

echo "=== CI STAGE: stage:build-and-budget ==="
pnpm --dir apps/web run build
uv run --directory apps/api python -c '
import gzip, pathlib, sys
assets = list(pathlib.Path("../web/dist/assets").glob("*.js"))
total_gz = sum(len(gzip.compress(p.read_bytes())) for p in assets)
kb = total_gz / 1024
print(f"WEB_BUNDLE_GZIP_KB={kb:.1f}")
if kb >= 250:
    print("Bundle exceeds 250 KB gzipped NFR-002 budget", file=sys.stderr)
    sys.exit(1)
'

echo "CI_ALL_STAGES_PASS"
