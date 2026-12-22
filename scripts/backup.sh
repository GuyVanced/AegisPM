#!/usr/bin/env bash
# Automated encrypted backup for AegisPM (PostgreSQL dump + attachment blobs).
# Linux parity for scripts/backup.ps1 (REQ-081, NFR-005).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

LABEL="nightly"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/aegispm}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
ALLOW_UNENCRYPTED_DEV=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --label) LABEL="$2"; shift 2 ;;
    --backup-dir) BACKUP_DIR="$2"; shift 2 ;;
    --retention-days) RETENTION_DAYS="$2"; shift 2 ;;
    --allow-unencrypted-dev) ALLOW_UNENCRYPTED_DEV=1; shift ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

for ef in .env .env.secrets; do
  if [[ -f "$ef" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "$ef"
    set +a
  fi
done

mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%d-%H%M%S)"
WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

PG_USER="${POSTGRES_USER:-aegis_app}"
PG_DB="${POSTGRES_DB:-aegispm}"
COMPOSE_ARGS=(--env-file .env --env-file .env.secrets -f infra/docker-compose.yml)
if [[ -f infra/docker-compose.prod.yml && "${APP_ENV:-dev}" == "prod" ]]; then
  COMPOSE_ARGS+=(-f infra/docker-compose.prod.yml)
elif [[ -f infra/docker-compose.dev.yml ]]; then
  COMPOSE_ARGS+=(-f infra/docker-compose.dev.yml)
fi

docker compose "${COMPOSE_ARGS[@]}" exec -T postgres pg_dump --format=custom --no-owner -U "$PG_USER" "$PG_DB" > "$WORK_DIR/database.dump"
docker compose "${COMPOSE_ARGS[@]}" exec -T api tar -czf - -C /var/lib/aegispm blobs > "$WORK_DIR/blobs.tar.gz" || true

PLAIN_BUNDLE="$BACKUP_DIR/aegispm-${LABEL}-${STAMP}.tar.gz"
tar -czf "$PLAIN_BUNDLE" -C "$WORK_DIR" .

FINAL_ARTIFACT=""
if [[ -n "${BACKUP_AGE_PUBLIC_KEY:-}" ]] && command -v age >/dev/null 2>&1; then
  FINAL_ARTIFACT="${PLAIN_BUNDLE}.age"
  age -r "$BACKUP_AGE_PUBLIC_KEY" -o "$FINAL_ARTIFACT" "$PLAIN_BUNDLE"
  rm -f "$PLAIN_BUNDLE"
elif [[ "$ALLOW_UNENCRYPTED_DEV" -eq 1 ]]; then
  FINAL_ARTIFACT="$PLAIN_BUNDLE"
else
  rm -f "$PLAIN_BUNDLE"
  echo "ERROR: BACKUP_AGE_PUBLIC_KEY and age binary required (or pass --allow-unencrypted-dev)." >&2
  exit 1
fi

SHA256="$(sha256sum "$FINAL_ARTIFACT" | awk '{print $1}')"
echo "${SHA256}  $(basename "$FINAL_ARTIFACT")" > "${FINAL_ARTIFACT}.sha256"
find "$BACKUP_DIR" -maxdepth 1 -name 'aegispm-*' -mtime +"$RETENTION_DAYS" -delete || true

SIZE_BYTES="$(wc -c < "$FINAL_ARTIFACT" | tr -d ' ')"
docker compose "${COMPOSE_ARGS[@]}" exec -T api uv run aegis-cli record-maintenance \
  --type BACKUP --status SUCCESS --label "$LABEL" \
  --artifact-path "$FINAL_ARTIFACT" --size-bytes "$SIZE_BYTES" \
  --details "{\"sha256\":\"${SHA256}\"}" || true

echo "BACKUP_OK artifact=${FINAL_ARTIFACT} size_bytes=${SIZE_BYTES} sha256=${SHA256}"
