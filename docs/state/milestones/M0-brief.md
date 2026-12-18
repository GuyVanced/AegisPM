# Milestone 0 Brief — Harness, Infrastructure & Vertical Walking Skeleton

- **Milestone ID:** `M0`
- **Status:** `DONE`
- **Forbidden Horizon (DO NOT implement or add schema for):** `M1`, `M2`, `M3`, `M4`, `M5`, `v1`, `Later` (no `projects`, `project_memberships`, `sprints`, `tickets`, `comments`, `attachments`, `notification_outbox` tables in M0 — those unlock after Gate `HG-002` approval).

## 1. Scope & Deliverables
1. **Repo & Agentic Harness:**
   - `.gitattributes` (strict LF enforcement), `.gitignore`, local Git `main` with `core.autocrlf=false`, `core.eol=lf`, `core.hooksPath=.githooks`.
   - `AGENTS.md`, `.agent/rules/*` (00–04 including 4-Tier Progressive Context Protocol), `.agent/roles/*` (10 roles), `.agent/workflows/*`, `.agent/templates/*`.
   - `docs/approvals/APPROVALS.md`, `docs/state/PROGRESS.md`, `docs/state/DECISIONS.md`, `docs/state/KNOWN_PITFALLS.md`, `docs/state/BLOCKERS.md`, `docs/state/BLUEPRINT_MAP.yaml`, `docs/state/TRACEABILITY.csv`, `CHANGELOG.md`.
2. **Preflight & CI Tooling (`scripts/`, `.githooks/`):**
   - `scripts/doctor.ps1`, `scripts/doctor.sh` (8 checks `DOC-01`..`DOC-08`, auto-shift colliding dev ports in `.env.local` if needed).
   - `scripts/init_secrets.py`, `scripts/verify_fonts.py`, `scripts/check_design_system.py`, `scripts/check_traceability.py`.
   - `scripts/bootstrap.ps1`, `scripts/bootstrap.sh`, `scripts/ci.ps1`, `scripts/ci.sh`, `scripts/smoke.py`.
   - `.githooks/pre-commit`, `.githooks/pre-push` (LF check, secret block, no test-weakening).
3. **Infrastructure & Offline Slack Simulator (`infra/`, `tools/fake-slack/`):**
   - `infra/docker-compose.yml` (`postgres:16.6-alpine`, `api`, `worker`, `caddy:2.9.1-alpine`), `infra/docker-compose.dev.yml` (+ `fake-slack`, `mailpit`), `infra/docker-compose.prod.yml`.
   - `infra/caddy/Caddyfile` (`tls internal`, OWASP headers, `/metrics` blocked with 403, `max_size 26MB`, SPA fallback, SSE proxy).
   - `infra/slack/app-manifest.yaml`.
   - `tools/fake-slack/` (FastAPI + WebSocket Socket Mode simulator, fault injection `/_admin/fault-inject`, `/_admin/messages`, pre-seeded `C_CORE_01`, `C_DES_01`, `C_OPS_01`).
4. **Backend Skeleton (`apps/api/`):**
   - Python 3.12, `uv`, FastAPI, SQLAlchemy 2 async (`psycopg` v3), Alembic, `mypy --strict`, `ruff`, `import-linter`.
   - Modules: `shared/`, `identity/`, `audit/`, plus boundary stubs (`rbac/`, `projects/`, `workflows/`, `sprints/`, `tickets/`, `attachments/`, `notifications/`, `reports/`, `imports/`).
   - **M0 Baseline Migration (`0001_baseline.py`):** extensions `citext`, `pg_trgm`; tables `organizations`, `users`, `user_identities`, `audit_events` + `BEFORE UPDATE OR DELETE` append-only trigger (`NFR-013`).
   - Endpoints: `GET /healthz`, `GET /readyz` (Postgres + Alembic head + blob dir writable), internal `GET /metrics`.
   - `aegis-cli`: `bootstrap-admin` (idempotent), `seed --profile dev|ci`, `export-openapi --out <path>`.
   - `aegis-worker`: heartbeat loop + `fake-slack` Socket Mode probe + graceful shutdown.
5. **Frontend Skeleton (`apps/web/`):**
   - React 19, TypeScript strict (`noUncheckedIndexedAccess: true`), Vite 6, Tailwind CSS v4, Radix UI, Lucide React, `eslint-plugin-boundaries`, Vitest, `openapi-typescript`.
   - Self-hosted `Inter` + `JetBrains Mono` WOFF2 in `apps/web/public/fonts/` with `SHA256SUMS`.
   - `apps/web/src/styles/tokens.css` (Industrial Slate & Precision Amber light + dark tokens).
   - `/login` stub (`LoginPage.tsx`), generated API types (`apps/web/src/api/generated.ts`), multi-stage Caddy production Dockerfile.

## 2. Requirements & NFRs Touched in M0
- `REQ-003` (CLI `bootstrap-admin`), `REQ-016` (append-only `audit_events` baseline), `REQ-080` (`/healthz` & `/readyz`), `NFR-008` (Argon2id & secret hygiene), `NFR-009` (Caddy TLS & security headers), `NFR-013` (audit trigger), `NFR-014` (reversible migration), `NFR-015` (`import-linter` & `eslint-plugin-boundaries`), `NFR-016` (`mypy --strict`, `ruff`, `tsc`, `eslint`), `NFR-020` (idempotent bootstrap).

## 3. Exit Criteria & Verification Commands
- `pwsh -NoProfile -File .\scripts\doctor.ps1 -Strict` -> `DOCTOR_STATUS=PASS (8/8 checks passed)` (or `HG-001` surfaced if Docker missing).
- `pwsh -NoProfile -File .\scripts\bootstrap.ps1` -> exits `0`, prints `SMOKE_SUITE_PASS (6/6 assertions passed)`.
- `pwsh -NoProfile -File .\scripts\ci.ps1` -> all stages exit `0`.
- `artifacts/gates/HG-002/` prepared and `docs/state/handoffs/session-01-m0-complete.md` written.
