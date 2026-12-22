#!/usr/bin/env bash
# Zero-surprise idempotent production deploy script (Linux host, HG-005).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

TAG="latest"
FIRST_RUN=0
VERIFY_ONLY=0
READY_URL="https://127.0.0.1/readyz"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --tag) TAG="$2"; shift 2 ;;
    --first-run) FIRST_RUN=1; shift ;;
    --verify-only) VERIFY_ONLY=1; shift ;;
    --ready-url) READY_URL="$2"; shift 2 ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

verify_ready() {
  for i in $(seq 1 30); do
    if curl -skf "$READY_URL" >/dev/null 2>&1; then
      echo "DEPLOY_READY_OK url=${READY_URL}"
      return 0
    fi
    sleep 2
  done
  return 1
}

if [[ "$VERIFY_ONLY" -eq 1 ]]; then
  verify_ready
  exit $?
fi

echo "[deploy] Preflight checks..."
docker info >/dev/null 2>&1 || { echo "ERROR: Docker daemon unreachable" >&2; exit 1; }
[[ -f .env && -f .env.secrets ]] || { echo "ERROR: .env and .env.secrets required" >&2; exit 1; }

COMPOSE_ARGS=(--env-file .env --env-file .env.secrets -f infra/docker-compose.yml -f infra/docker-compose.prod.yml)

if [[ "$FIRST_RUN" -eq 0 ]]; then
  echo "[deploy] Running mandatory pre-upgrade backup..."
  ./scripts/backup.sh --label "pre-upgrade-${TAG}"
fi

echo "[deploy] Building/loading images for tag=${TAG}..."
AEGIS_IMAGE_TAG="$TAG" docker compose "${COMPOSE_ARGS[@]}" build --pull

echo "[deploy] Running one-shot Alembic migration..."
docker compose "${COMPOSE_ARGS[@]}" run --rm --no-deps api uv run alembic upgrade head

echo "[deploy] Recreating api, worker, caddy..."
docker compose "${COMPOSE_ARGS[@]}" up -d --remove-orphans

if ! verify_ready; then
  echo "ERROR: /readyz failed after 60s — invoking automatic rollback..." >&2
  ./scripts/rollback.sh --to-previous
  exit 1
fi

docker compose "${COMPOSE_ARGS[@]}" exec -T api uv run aegis-cli record-maintenance \
  --type DEPLOY --status SUCCESS --label "$TAG" || true
echo "DEPLOY_OK tag=${TAG}"
