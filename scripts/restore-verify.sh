#!/usr/bin/env bash
# Ephemeral PostgreSQL restore verification drill (REQ-081, NFR-005).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

BACKUP_FILE=""
BACKUP_DIR="${BACKUP_DIR:-/var/backups/aegispm}"
AGE_IDENTITY_FILE="${BACKUP_AGE_IDENTITY_FILE:-}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --backup) BACKUP_FILE="$2"; shift 2 ;;
    --backup-dir) BACKUP_DIR="$2"; shift 2 ;;
    --age-identity) AGE_IDENTITY_FILE="$2"; shift 2 ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

if [[ -z "$BACKUP_FILE" ]]; then
  BACKUP_FILE="$(ls -t "$BACKUP_DIR"/aegispm-*.tar.gz* 2>/dev/null | grep -v '\.sha256$' | head -n 1 || true)"
fi
if [[ -z "$BACKUP_FILE" || ! -f "$BACKUP_FILE" ]]; then
  echo "ERROR: No backup artifact found." >&2
  exit 1
fi

if [[ -f "${BACKUP_FILE}.sha256" ]]; then
  (cd "$(dirname "$BACKUP_FILE")" && sha256sum -c "$(basename "$BACKUP_FILE").sha256")
fi

STAMP="$(date -u +%Y%m%d%H%M%S)"
WORK_DIR="$(mktemp -d)"
CONTAINER="aegis-restore-check-${STAMP}"
cleanup() {
  docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT

BUNDLE="$BACKUP_FILE"
if [[ "$BACKUP_FILE" == *.age ]]; then
  [[ -n "$AGE_IDENTITY_FILE" && -f "$AGE_IDENTITY_FILE" ]] || { echo "ERROR: --age-identity required for .age backup" >&2; exit 1; }
  age -d -i "$AGE_IDENTITY_FILE" -o "$WORK_DIR/bundle.tar.gz" "$BACKUP_FILE"
  BUNDLE="$WORK_DIR/bundle.tar.gz"
fi

tar -xzf "$BUNDLE" -C "$WORK_DIR"
docker run -d --rm --name "$CONTAINER" \
  -e POSTGRES_USER=aegis_verify -e POSTGRES_PASSWORD=verifypass -e POSTGRES_DB=aegis_verify \
  postgres:16.6-alpine >/dev/null

for _ in $(seq 1 30); do
  docker exec "$CONTAINER" pg_isready -U aegis_verify -d aegis_verify >/dev/null 2>&1 && break
  sleep 1
done

docker cp "$WORK_DIR/database.dump" "${CONTAINER}:/tmp/database.dump"
docker exec "$CONTAINER" pg_restore --no-owner --role=aegis_verify -U aegis_verify -d aegis_verify /tmp/database.dump

RESULT="$(docker exec "$CONTAINER" psql -U aegis_verify -d aegis_verify -t -A -c \
  "SELECT (SELECT version_num FROM alembic_version LIMIT 1) || '|' || (SELECT count(*) FROM users) || '|' || (SELECT count(*) FROM projects) || '|' || (SELECT count(*) FROM tickets) || '|' || (SELECT count(*) FROM audit_events) || '|' || (SELECT count(*) FROM pg_trigger WHERE tgname LIKE '%audit%');")"

IFS='|' read -r REV USERS PROJECTS TICKETS AUDITS TRIGGERS <<< "$RESULT"
[[ -n "$REV" && "$TRIGGERS" -ge 1 ]] || { echo "ERROR: Integrity check failed: $RESULT" >&2; exit 1; }

COMPOSE_ARGS=(--env-file .env --env-file .env.secrets -f infra/docker-compose.yml)
[[ -f infra/docker-compose.dev.yml ]] && COMPOSE_ARGS+=(-f infra/docker-compose.dev.yml)
docker compose "${COMPOSE_ARGS[@]}" exec -T api uv run aegis-cli record-maintenance \
  --type RESTORE_VERIFY --status SUCCESS --label ephemeral-drill \
  --artifact-path "$BACKUP_FILE" \
  --details "{\"alembic_rev\":\"${REV}\",\"users\":${USERS},\"projects\":${PROJECTS},\"tickets\":${TICKETS},\"audit_events\":${AUDITS}}" || true

echo "RESTORE_VERIFY_OK rev=${REV} users=${USERS} projects=${PROJECTS} tickets=${TICKETS} audit_events=${AUDITS} triggers=${TRIGGERS}"
