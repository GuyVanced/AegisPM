#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo "=== Step 1: Git & Hooks ==="
if [[ ! -d .git ]]; then
  git init -b main
fi
git config core.autocrlf false
git config core.eol lf
git config core.hooksPath .githooks
chmod +x .githooks/pre-commit .githooks/pre-push scripts/*.sh

echo "=== Step 2: Deterministic Env & Secrets ==="
python3 scripts/init_secrets.py --env-file .env --secrets-file .env.secrets --mode dev
uv run --directory apps/api python ../../scripts/init_secrets.py --verify-only

set -a
source .env
source .env.secrets
set +a

echo "=== Step 3: User-Space Toolchains & Offline Fonts ==="
uv sync --directory apps/api
pnpm --dir apps/web install
uv run --directory apps/api python ../../scripts/verify_fonts.py --fetch-if-missing

echo "=== Step 4: Docker Compose Stack Boot ==="
COMPOSE_ARGS=(--env-file .env --env-file .env.secrets -f infra/docker-compose.yml -f infra/docker-compose.dev.yml)
docker compose "${COMPOSE_ARGS[@]}" up -d --build --wait

echo "=== Step 5: Alembic Migrations & Check ==="
docker compose "${COMPOSE_ARGS[@]}" exec -T api uv run alembic upgrade head
docker compose "${COMPOSE_ARGS[@]}" exec -T api uv run alembic check

echo "=== Step 6: Idempotent Admin Bootstrap & Dev Seed ==="
docker compose "${COMPOSE_ARGS[@]}" exec -T api uv run aegis-cli bootstrap-admin \
  --org-name "${ORG_NAME:-Office Engineering}" \
  --timezone "${ORG_DEFAULT_TIMEZONE:-Asia/Kathmandu}" \
  --email "${INITIAL_ADMIN_EMAIL:-admin@office.local}" \
  --name "${INITIAL_ADMIN_NAME:-System Admin}" \
  --password-env INITIAL_ADMIN_PASSWORD

docker compose "${COMPOSE_ARGS[@]}" exec -T api uv run aegis-cli seed --profile dev

echo "=== Step 7: OpenAPI Export & TS Codegen ==="
docker compose "${COMPOSE_ARGS[@]}" exec -T api uv run aegis-cli export-openapi --out /contracts/openapi.json
pnpm --dir apps/web run generate:api-types
pnpm --dir apps/web exec tsc --noEmit

echo "=== Step 8: Internal TLS CA Export ==="
mkdir -p infra/certs
HTTPS_PORT="${AEGIS_HTTPS_PORT:-8443}"
SLACK_PORT="${AEGIS_SLACK_PORT:-9090}"
for _ in 1 2 3 4 5; do
  curl -ksS "https://127.0.0.1:${HTTPS_PORT}/healthz" >/dev/null 2>&1 || true
  if docker compose "${COMPOSE_ARGS[@]}" cp caddy:/data/caddy/pki/authorities/local/root.crt infra/certs/aegis-root-ca.crt 2>/dev/null; then
    break
  fi
  sleep 2
done
test -s infra/certs/aegis-root-ca.crt

echo "=== Step 10: Smoke Suite ==="
uv run --directory apps/api python ../../scripts/smoke.py \
  --base-url "https://127.0.0.1:${HTTPS_PORT}" \
  --ca-cert "../../infra/certs/aegis-root-ca.crt" \
  --fake-slack-url "http://127.0.0.1:${SLACK_PORT}"

echo "BOOTSTRAP_COMPLETE"
