# TASK-038: M4 Database Migration (`0005_m4_reports_importer_diagnostics.py`) & ORM Models

- **Milestone:** M4 (Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut)
- **Traces to:** REQ-070, REQ-076, REQ-079, REQ-081, NFR-014
- **Owner Role(s):** Backend Agent, Security Reviewer (Protected Path: `alembic/versions/`)
- **Protected Paths Touched:** Yes (`apps/api/alembic/versions/**`)
- **Dependencies:** M3 complete

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/alembic/versions/0004_m3_sprints_and_slack_outbox.py`
  - `apps/api/src/aegispm/reports/models.py`
  - `apps/api/src/aegispm/shared/models.py`
  - `apps/api/src/aegispm/tickets/models.py`
- **Blueprint Line Ranges:**
  - `data_import_export`: `docs/blueprint/04-domain-and-data.md:163-166`
  - `qa_diagnostics_slos_backups`: `docs/blueprint/10-quality-and-observability.md:68-87`

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/reports/models.py` (add `DailyBurndownPoint` model)
- `apps/api/src/aegispm/shared/models.py` (add `SystemMaintenanceRun` and `AppError` models)
- `apps/api/src/aegispm/tickets/models.py` (add nullable `external_ref` + partial unique index `uq_tickets_project_external_ref`)
- `apps/api/alembic/versions/0005_m4_reports_importer_diagnostics.py` (reversible upgrade + downgrade)
- `apps/api/alembic/env.py` (ensure models are imported for autogenerate/check parity)

## Acceptance Criteria (Given / When / Then)
1. **Given** a fresh or M3-migrated Postgres database,
   **When** running `alembic upgrade head`, `alembic downgrade -1`, `alembic upgrade head`, and `alembic check`,
   **Then** all commands exit `0` with zero model drift.
2. **Given** two tickets in the same project with the same non-null `external_ref` while both are active (`deleted_at IS NULL`),
   **Then** PostgreSQL enforces `uq_tickets_project_external_ref`, while null `external_ref` or soft-deleted tickets remain unrestricted.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api alembic upgrade head`
- `uv run --directory apps/api alembic downgrade -1`
- `uv run --directory apps/api alembic upgrade head`
- `uv run --directory apps/api alembic check`
