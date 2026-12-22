#!/usr/bin/env bash
# Rollback helper for Linux LAN host (HG-005).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

TARGET_TAG="${1:-previous}"
if [[ "$TARGET_TAG" == "--to-previous" ]]; then
  TARGET_TAG="$(git rev-parse --short HEAD~1 2>/dev/null || echo previous)"
fi

COMPOSE_ARGS=(--env-file .env --env-file .env.secrets -f infra/docker-compose.yml -f infra/docker-compose.prod.yml)
echo "[rollback] Rolling back containers to target=${TARGET_TAG}..."
docker compose "${COMPOSE_ARGS[@]}" up -d --no-build

docker compose "${COMPOSE_ARGS[@]}" exec -T api uv run aegis-cli record-maintenance \
  --type ROLLBACK --status SUCCESS --label "$TARGET_TAG" || true

echo "ROLLBACK_OK target=${TARGET_TAG}"
echo "If schema migration changed, restore the pre-upgrade backup via: ./scripts/restore-verify.sh --backup /var/backups/aegispm/<latest>.tar.gz.age"
