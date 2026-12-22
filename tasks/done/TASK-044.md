# TASK-044: Cross-Platform Backup, Restore-Verify, Deploy, Rollback Scripts, M4 Seeds & Load Harness

- **Milestone:** M4 (Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut)
- **Traces to:** REQ-081, NFR-001, NFR-005, NFR-018
- **Owner Role(s):** Ops/Infra Agent, Security Reviewer (Protected Path: `scripts/deploy.sh`)
- **Protected Paths Touched:** Yes (`scripts/deploy.sh`)
- **Dependencies:** TASK-041

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `infra/docker-compose.yml`
  - `infra/docker-compose.prod.yml`
  - `apps/api/src/aegispm/seed_m3.py`
  - `apps/api/src/aegispm/cli.py`
- **Blueprint Line Ranges:**
  - `ops_backups_deploy_incident`: `docs/blueprint/14-onboarding-and-ops.md:83-129`
  - `qa_diagnostics_slos_backups`: `docs/blueprint/10-quality-and-observability.md:68-87`

## Scope (Exact Files Expected)
- `scripts/backup.sh`, `scripts/backup.ps1`
- `scripts/restore-verify.sh`, `scripts/restore-verify.ps1`
- `scripts/deploy.sh`, `scripts/deploy.ps1`
- `scripts/rollback.sh`, `scripts/rollback.ps1`
- `scripts/install-host-timers.sh`, `scripts/install-host-tasks.ps1`
- `apps/api/src/aegispm/seed_m4.py` + hook in `apps/api/src/aegispm/cli.py`
- `scripts/load_test.py` & `infra/load/k6_smoke.js`

## Acceptance Criteria (Given / When / Then)
1. **Given** a running Docker Compose stack,
   **When** running `scripts/backup.ps1 -AllowUnencryptedDev` followed by `scripts/restore-verify.ps1`,
   **Then** a `.sha256`-verified backup is produced, restored into an ephemeral `postgres:16.6-alpine` container, verified for table counts + Alembic head + `audit_events` trigger, torn down cleanly, and recorded as `SUCCESS` in `system_maintenance_runs`.
2. **Given** `aegis-cli seed --profile=dev` run twice,
   **Then** `CORE` has 4 historical velocity snapshots and multi-day active sprint burndown points with 100% idempotency.

## Verification Commands (Must All Exit 0)
- `pwsh -NoProfile -File .\scripts\backup.ps1 -AllowUnencryptedDev -Label m4-drill`
- `pwsh -NoProfile -File .\scripts\restore-verify.ps1`
- `uv run --directory apps/api pytest tests/test_seed_idempotency.py`
