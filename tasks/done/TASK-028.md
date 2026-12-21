# TASK-028: M3 Alembic Migration `0004` & Core Domain ORM Models

- **Milestone:** M3 (Sprints, Real-Time Board, Bulk Actions & Isolated Slack)
- **Traces to:** REQ-047, REQ-049, REQ-050, REQ-057, REQ-058, REQ-059, REQ-061, REQ-062, REQ-063, NFR-006, NFR-014
- **Owner Role(s):** Architect Agent, Backend Agent
- **Protected Paths Touched:** Yes (`apps/api/alembic/versions/**`) -> Security Reviewer REQUIRED
- **Dependencies:** None (first M3 slice)

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/alembic/env.py`
  - `apps/api/alembic/versions/0003_m2_tickets_attachments_search.py` (L1-L35)
  - `apps/api/src/aegispm/tickets/models.py` (L1-L160)
  - `apps/api/src/aegispm/notifications/models.py`
- **Blueprint Line Ranges:**
  - `data_erd_entities`: `docs/blueprint/04-domain-and-data.md:8-88`
  - `fsm_sprint_lifecycle`: `docs/blueprint/06-state-and-workflows.md:59-80`
  - `slack_connectivity_isolation`: `docs/blueprint/08-slack-integration.md:22-55`

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/sprints/models.py` (`Sprint`, `SprintScopeEvent`)
- `apps/api/src/aegispm/reports/models.py` (`SprintReportSnapshot`)
- `apps/api/src/aegispm/tickets/models.py` (add `sprint_id`, `rollover_count`, `ck_tickets_rollover_count_nonneg`, `idx_tickets_project_sprint_rank`)
- `apps/api/src/aegispm/notifications/models.py` (`ProjectSlackBinding`, `NotificationRule`, `NotificationOutbox`, `NotificationDelivery`)
- `apps/api/alembic/env.py` (register all M3 ORM models)
- `apps/api/alembic/versions/0004_m3_sprints_and_slack_outbox.py`
- `apps/api/tests/test_m3_schema.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** an M2-migrated PostgreSQL 16 database,
   **When** `alembic upgrade head`, `downgrade -1`, `upgrade head`, and `alembic check` run,
   **Then** all commands exit `0` with zero metadata drift (`No new upgrade operations detected.`).
2. **Given** `sprints`, `sprint_scope_events`, `sprint_report_snapshots`, and updated `tickets` tables exist,
   **When** inserting a second `ACTIVE` sprint in the same project, invalid date range (`end_date < start_date`), negative rollover count, or duplicate snapshot per sprint,
   **Then** PostgreSQL enforces all partial unique, unique, FK, and CHECK constraints.
3. **Given** `project_slack_bindings`, `notification_rules`, `notification_outbox`, and `notification_deliveries` tables exist,
   **When** binding the same `slack_channel_id` to two projects while either binding is `ACTIVE` or `DEGRADED`, or inserting duplicate outbox `dedupe_key` / invalid statuses,
   **Then** `uq_active_slack_channel` (`WHERE status != 'DISABLED'`) and all CHECK/UNIQUE constraints reject violations while allowing re-binding once `DISABLED`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_migrations.py tests/test_m3_schema.py`
- `uv run --directory apps/api python ../../scripts/gen_code_map.py`
- `pwsh -NoProfile -File .\scripts\ci.ps1`
