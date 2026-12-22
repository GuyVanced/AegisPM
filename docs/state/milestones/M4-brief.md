# Milestone 4 Brief — Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut

- **Milestone ID:** `M4`
- **Status:** `IN_PROGRESS`
- **Forbidden Horizon (DO NOT implement or add schema for):** `M5`, `v1`, `Later` (no TOTP MFA `REQ-007`, OIDC SSO `REQ-009`, custom templates `REQ-027`, teams `REQ-028`, move ticket with key alias `REQ-041`, time tracking `REQ-044`, custom fields `REQ-045`, Slack slash commands `REQ-065`, full JSON project archive export `REQ-077`, outbound signed webhooks `REQ-084`, or SMTP email channel).
- **Approved Overrides (`HG-002`):** Cross-platform Windows + Linux deployment parity (`backup.ps1`, `restore-verify.ps1`, `deploy.ps1`, `rollback.ps1` alongside `.sh` scripts).

## 1. Requirements Covered in M4
- **Reports, Portfolio & Sanitized Export:**
  - `REQ-070`: Sprint Burndown chart (ideal vs. actual remaining points/count by day from `daily_burndown_points` + `sprint_scope_events` markers).
  - `REQ-071`: Sprint Velocity report (committed vs. completed points over last 6 sprints from immutable `sprint_report_snapshots`).
  - `REQ-072`: Project Cycle-Time & Status Aging report (median/p85 days `In Progress -> Done`, tickets stuck >3 days).
  - `REQ-073`: Team Workload distribution view (active tickets & points per project member, highlighting overloaded assignees).
  - `REQ-074`: Org-level Portfolio Dashboard for `ORG_ADMIN` / `ORG_AUDITOR` / `PROJECT_LEAD` strictly scoped to authorized projects.
  - `REQ-075`: Export any filtered ticket list or report snapshot to CSV and JSON (UTF-8 BOM + CSV formula-injection sanitization for `=`, `+`, `-`, `@`, `\t`, `\r`).
- **Importer, Diagnostics & Operations:**
  - `REQ-076`: Agent-run (`aegis-cli import`) and UI-accessible CSV / Jira CSV / Trello JSON importer with dry-run validation preview, user/status mapping, idempotent `external_ref` deduplication, Slack suppression, and line-level error report.
  - `REQ-079`: Admin Diagnostics page (`/admin/diagnostics`) with live DB/worker/Slack Socket Mode health, outbox queue depth, DLQ count, degraded bindings, disk usage, top 10 deduplicated `app_errors`, last verified backup/restore from `system_maintenance_runs`, app version & Git SHA.
  - `REQ-081`: Automated daily encrypted backup (`scripts/backup.sh` & `.ps1`), ephemeral Postgres restore verification drill (`scripts/restore-verify.sh` & `.ps1`), zero-surprise upgrade/rollback (`scripts/deploy.sh`/`.ps1`, `scripts/rollback.sh`/`.ps1`).
- **Non-Functional & Release Quality Gates:**
  - `NFR-001`, `NFR-002`, `NFR-004`, `NFR-005`, `NFR-011`, `NFR-012`, `NFR-017`, `NFR-018`, `NFR-019`.
  - Pre-prepared packs for Human Gates `HG-004` (UX/Visual Sign-Off), `HG-005` (LAN Production Deploy), and `HG-006` (Pilot UAT).

## 2. Database Tables & Columns Added in M4 (Alembic `0005_m4_reports_importer_diagnostics.py`)
- `daily_burndown_points` (owning module: `reports`)
- `tickets.external_ref` + partial unique index `uq_tickets_project_external_ref` (owning module: `tickets`)
- `system_maintenance_runs` (owning module: `shared`)
- `app_errors` (owning module: `shared`)

## 3. Atomic Task Breakdown (`TASK-038`–`TASK-047`)
- `TASK-038`: Alembic `0005` migration & ORM models (`daily_burndown_points`, `tickets.external_ref`, `system_maintenance_runs`, `app_errors`).
- `TASK-039`: Reports (Burndown, Velocity, Cycle-Time/Aging, Workload), Portfolio & Sanitized CSV/JSON Export API.
- `TASK-040`: CSV / Jira CSV / Trello JSON Importer engine, API & `aegis-cli import` command.
- `TASK-041`: Admin Diagnostics API, DB worker heartbeat, `app_errors` capture & Prometheus `/metrics`.
- `TASK-042`: Reports, Portfolio & Project Importer Web UI + Backlog Export action.
- `TASK-043`: Admin Diagnostics Web UI + `?` Keyboard/Help modal.
- `TASK-044`: Cross-platform Backup/Restore-Verify/Deploy/Rollback scripts, M4 historical report seeds & load harness.
- `TASK-045`: Employee/PM/Non-Dev/Admin guides (`docs/guides/`) & UAT pack (`docs/uat/`).
- `TASK-046`: `@axe-core/playwright` WCAG 2.2 AA audit, 16-screen Light/Dark visual capture (`HG-004`), bundle budget check & M4 Playwright E2E suite.
- `TASK-047`: UX Reviewer pass (`docs/reviews/ux-review-m4.md`), `HG-004`/`HG-005`/`HG-006` packs, 100% MVP `TRACEABILITY.csv` & full CI parity.

## 4. Exit Criteria & Verification Commands
- `alembic upgrade head -> downgrade -1 -> upgrade head -> alembic check` exits `0`.
- `scripts/backup.ps1` + `scripts/restore-verify.ps1` ephemeral Postgres restore drill passes and logs `SUCCESS` in `system_maintenance_runs`.
- Vite initial JS bundle `< 250 KB` gzipped (`scripts/check_bundle_budget.py`).
- `@axe-core/playwright` 0 critical/serious violations across all 16 screens; `artifacts/gates/HG-004/gallery.html` generated.
- `uv run --directory apps/api python ../../scripts/check_traceability.py --milestone M4` exits `0`.
- `pwsh -NoProfile -File .\scripts\ci.ps1` exits `0`.
