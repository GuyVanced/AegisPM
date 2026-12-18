# 10 — Quality Engineering, Regression-Proofing & Observability

> **Traces to:** `REQ-019`, `REQ-079`, `REQ-080`, `REQ-085`, `NFR-001`–`NFR-020`.
> **Philosophy:** Test coverage is driven by **failure risk**, not vanity line-coverage percentages. High-risk invariants (RBAC isolation, Slack zero-leak, FSM transitions, optimistic concurrency, migrations) require exhaustive or property-based verification.

---

## 1. Risk-Based Test Pyramid

| Test Layer | Tooling | Target Risk & Scope | Execution Cadence |
|---|---|---|---|
| **1. Static & Architectural Fitness** | `ruff`, `mypy --strict`, `import-linter`, `tsc --noEmit`, ESLint (`eslint-plugin-boundaries`), `check_design_system.py`, `alembic check` | Type drift, cross-module boundary leaks, anti-slop regressions, schema/migration drift (`NFR-015`, `NFR-016`). | Every commit / local pre-push / PR (< 25s). |
| **2. Pure Domain & Property-Based Unit Tests** | `pytest` + **Hypothesis** (backend), **Vitest** (frontend) | Ticket & Sprint FSMs (Hypothesis generates random 50-step sequences of roles + transitions verifying invariants never break), LexoRank ordering/rebalance, CSV formula sanitization, token masking, URL filter Zod schemas. | Every commit / PR (< 20s). |
| **3. Security & RBAC Matrix Integration** | `pytest` against real Postgres 16 container | Exhaustive `(Role x Resource x Action)` Cartesian matrix (~300+ cases), `404` invisibility assertions, FastAPI route-auth coverage introspection (`NFR-010`), lockout & session revocation (`REQ-019`). | Every PR / pre-push (< 45s). |
| **4. OpenAPI Contract & Compatibility** | `aegis-cli export-openapi` + `oasdiff` + `openapi-typescript` | Fails CI if `contracts/openapi.json` or frontend generated types are stale, or if a PR introduces an unversioned breaking API change. | Every PR (< 15s). |
| **5. Slack Isolation & Chaos Suite** | `pytest` against containerized `tools/fake-slack` | Cross-project isolation fuzzing, private-channel enforcement, `429 Retry-After` backoff, `channel_not_found -> DEGRADED`, container-stopped outage resilience (core writes <150ms, automatic drain on restart) (`NFR-006`, `NFR-007`). | Every PR (< 30s). |
| **6. Database Migration Up/Down/Up** | Alembic CLI on ephemeral Postgres | Runs `upgrade head` -> seeds data -> `downgrade -1` -> `upgrade head` verifying zero orphaned constraints or data corruption (`NFR-014`). | Every PR (< 20s). |
| **7. E2E Critical Journeys, Visual & A11y** | **Playwright** (Chromium + Firefox) + `@axe-core/playwright` | 12 end-to-end user journeys (login, quick create, board drag + keyboard move, QA gate rejection/approval, 409 conflict banner, sprint rollover, Slack bind + test post via `fake-slack`, user deactivation + reassignment, CSV import/export, non-dev template isolation) + visual snapshot diff + 0 critical/serious axe violations (`NFR-011`, `NFR-012`). | Every PR to `main` & nightly (< 3m). |
| **8. Performance & Restore Drills** | `k6` (or Locust) load script + `scripts/restore-verify.sh` | Verifies `NFR-001` (p95 < 150ms CRUD, < 300ms FTS at 100k seeded rows / 50 concurrent virtual users) and `NFR-005` (encrypted backup decrypt + restore into ephemeral Postgres + row-count/checksum verification). | Milestone gates & weekly scheduled job. |

---

## 2. CI Gates, Local Parity & Definition of Done

### 2.1 Dual Local + Remote CI Parity (`ASM-014`)
The Setup Agent creates **one single source of truth** script (`scripts/ci.sh` + `scripts/ci.ps1`) that runs inside Docker Compose so local execution and GitHub Actions (`.github/workflows/ci.yml`) execute identical commands:

1. `stage:lint` — `ruff`, `mypy --strict`, `import-linter`, `tsc`, `eslint`, `check_design_system.py`
2. `stage:contracts` — OpenAPI export diff check + generated TS types diff check + `alembic check`
3. `stage:security-scan` — `gitleaks` (secret scan), `pip-audit` (Python CVEs), `pnpm audit --audit-level=high`
4. `stage:unit-and-db` — `pytest` (unit, Hypothesis FSM, migration up/down, RBAC matrix, `fake-slack` isolation/chaos) + `vitest`
5. `stage:e2e` — Production-built container boot + Playwright E2E + axe-core + visual diff + Vite bundle size check (`< 250 KB` gzipped)

### 2.2 Mandatory Regression-Proofing Rules
* **Bug-Fix Rule:** Every bug fix PR MUST include:
  1. A failing-first automated test proving the bug reproduced before the fix.
  2. An entry appended to `docs/KNOWN_PITFALLS.md` (symptom, root cause, invariant, test ID).
* **No Test Weakening:** Agents are strictly forbidden from deleting, skipping (`@pytest.mark.skip`, `test.skip`), widening tolerances, or loosening assertions to pass CI (`12-agentic-harness.md`).
* **Feature Flags (`REQ-085`):** Stored in `feature_flags(key, enabled_globally, enabled_project_ids[])` with env overrides. Allows dark-launching v1 features (OIDC, Custom Fields, Time Logging, Slack Slash Commands) and instant per-project rollback without redeployment.
* **ADR & Changelog Discipline:** Any architectural change adds/supersedes an ADR in `07-architecture-and-adrs.md`; every milestone updates `CHANGELOG.md` (Keep a Changelog format).

---

## 3. Observability Architecture (Sized for Single-Host LAN)

No bloated ELK stack or paid Datadog SaaS is required. Everything is local, structured, and immediately actionable by a 2–4 hr/week maintainer (`ASM-001`).

### 3.1 Structured JSON Logging (`NFR-017`)
* Backend uses `structlog` emitting newline-delimited JSON to `stdout` (captured by Docker `json-file` driver with log rotation `max-size: 50m`, `max-file: 5`).
* Every HTTP request generates or propagates `X-Request-ID` (`req_<uuid7>`) and binds `request_id`, `actor_id`, `project_id`, `route`, `status_code`, and `duration_ms` to log context.
* **Scrubbing Processor:** Automatically masks `password`, `token`, `authorization`, `cookie`, `xoxb-*`, `xapp-*`, and `secret` keys before serialization.

### 3.2 Metrics & OpenTelemetry Tracing
* **OpenTelemetry SDK (`opentelemetry-instrumentation-fastapi`, `sqlalchemy`, `httpx`):** Enabled in `api` and `worker`. Exports traces to console/JSON or an optional local OTLP collector (Grafana Tempo/Jaeger profile available on demand in `docker-compose.obs.yml`, disabled by default to save RAM).
* **Prometheus `/metrics` Endpoint:** Exposed ONLY on internal Docker network port `8000` (explicitly blocked at Caddy from external/LAN proxy routes unless requested from `127.0.0.1`/allowlisted monitoring IP). Tracks:
  * `aegis_http_request_duration_seconds` (histogram by route/status)
  * `aegis_outbox_queue_depth` (gauge by status: `pending`, `retrying`, `dlq`, `config_error`)
  * `aegis_slack_socket_connected` (gauge `0`/`1`)
  * `aegis_slack_delivery_duration_seconds` (histogram)
  * `aegis_sse_active_connections` (gauge)
  * `aegis_db_pool_checked_out` (gauge)

### 3.3 Health Endpoints & Self-Hosted Error Tracking (`REQ-079`, `REQ-080`)
* `GET /healthz` — Fast (<5ms) process liveness probe returning `{"status": "ok", "version": "<git-sha>"}`.
* `GET /readyz` — Checks Postgres connectivity (`SELECT 1`), verifies current DB Alembic revision matches app head, checks attachment blob directory is writable, and reports degraded-but-ready if Slack Socket Mode is disconnected (so Slack outages never cause Docker to kill-loop the API!).
* **Self-Hosted Error Tracking (`app_errors` table):** Unhandled 500 exceptions and worker fatal exceptions are fingerprinted (stack-trace hash), deduplicated (`occurrence_count`, `first_seen`, `last_seen`, `sample_request_id`, redacted traceback), and persisted in PostgreSQL `app_errors` (retained 30 days). Optionally forwards to a self-hosted Sentry/GlitchTip DSN if `SENTRY_DSN` is configured.

### 3.4 Admin Diagnostics Page (`REQ-079`)
Accessible at `/admin/diagnostics` (`ORG_ADMIN` / `ORG_AUDITOR`), displaying live readouts with zero SSH required:
1. App version, Git SHA, uptime, DB schema revision.
2. Live status indicators: PostgreSQL pool, Worker heartbeat (must be < 30s old), Slack Socket Mode connection state & last ping.
3. Slack Outbox health: Pending count, Retrying count, **DLQ count** (with direct link to inspect/replay), Degraded project bindings list.
4. Storage telemetry: Attachment volume usage (`GB used / GB free`, amber warning at `75%`, red at `85%`).
5. Backup health: Timestamp, size, and verification status of last `scripts/backup.sh` and `scripts/restore-verify.sh` run (written to `system_maintenance_runs` table by the backup scripts).
6. Top 10 recent deduplicated errors from `app_errors`.

### 3.5 Small-Deployment SLOs, Alerts & Backup Drills
| Signal | Threshold | Alert Destination |
|---|---|---|
| `/readyz` fails | 2 consecutive checks (60s) | Local cron/systemd health monitor posts to Ops Slack channel (via dedicated ops webhook/alert) or logs high-severity alert. |
| Slack Socket Mode disconnected | > 5 minutes | Admin Diagnostics banner + Ops Slack alert (if HTTP Web API still reachable). |
| Slack Outbox DLQ count | > 0 | Admin Diagnostics badge + daily Ops digest. |
| Disk usage on `/var/lib/aegispm` | >= 80% | Admin Diagnostics red banner + Ops alert. |
| API 5xx error rate | > 1% over 5 min | Admin Diagnostics alert + `app_errors` spike entry. |
| Last successful backup age | > 26 hours | Admin Diagnostics red banner + Ops alert. |

* **Automated Restore Drill (`NFR-005`):** Scheduled monthly (and run on demand during pre-release gates) via `scripts/restore-verify.sh`: decrypts latest backup, spins up an ephemeral `postgres:16-alpine` container, restores dump, runs `SELECT count(*) FROM tickets, users, audit_events` + schema integrity check, records pass/fail into `system_maintenance_runs`, and tears down the ephemeral container.
