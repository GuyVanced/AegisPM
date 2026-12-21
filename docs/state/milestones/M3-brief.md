# Milestone 3 Brief — Sprints, Real-Time Board, Bulk Actions & Isolated Slack

- **Milestone ID:** `M3`
- **Status:** `IN_PROGRESS`
- **Forbidden Horizon (DO NOT implement or add schema for):** `M4`, `M5`, `v1`, `Later` (no `daily_burndown_points`, `custom_field_definitions`, `custom_fields_json`, `ticket_key_aliases`, `teams`, `team_memberships`, multi-sprint parallel execution `REQ-055`, Slack slash commands `REQ-065`, Reports/Velocity/Burndown charts UI, CSV/JSON/Jira importer, Admin Diagnostics UI, OIDC, TOTP MFA, or time logging).

## 1. Requirements Covered in M3
- **Sprints, Boards & Bulk Operations:**
  - `REQ-047`: Sprint lifecycle (`PLANNED` -> `ACTIVE` -> `COMPLETED` -> `ARCHIVED`), max 1 `ACTIVE` sprint per project (partial unique index), goal, dates, capacity points.
  - `REQ-048`: Sprint planning split-pane UI (Backlog left, Planned Sprint right), live point/ticket counters, drag/keyboard move.
  - `REQ-049`: Sprint completion & atomic rollover wizard moving incomplete tickets to Backlog or Next Planned Sprint and freezing immutable `sprint_report_snapshots`.
  - `REQ-050`: Mid-sprint scope-change tagging (`sprint_scope_events`) when tickets are added/removed during an `ACTIVE` sprint.
  - `REQ-051`: Kanban/Sprint Board UI with workflow columns, swimlanes (None, Assignee, Epic, Priority), WIP limit warnings, and SSE sync.
  - `REQ-052`: Atomic/per-ticket bulk actions (status, assignee, sprint, priority, labels) enforcing per-ticket RBAC and FSM guards with clear partial-failure reporting.
  - `REQ-053`: Real-time project-scoped board/list SSE (`< 1s` update without refresh).
  - `REQ-054`: Non-dev Kanban mode cleanly hides Sprint nav, story points, and velocity widgets when `sprints_enabled=false`.
- **Isolated Slack & Notifications:**
  - `REQ-056`: Outbound-only Slack Socket Mode + Web API (zero inbound public ports; `SLACK_MODE=fake` via `tools/fake-slack`).
  - `REQ-057`, `NFR-006`: Strict 4-layer per-project private channel isolation (`uq_active_slack_channel`, `is_private`/`is_member` check, pre-send router isolation guard, zero default-channel fallback).
  - `REQ-058`: Workspace default bot token + optional per-project encrypted override token (`APP_ENCRYPTION_KEY`) with display masking and log redaction.
  - `REQ-059`: Curated high-signal event catalogue (`ticket.blocked`, `ticket.assigned`, `ticket.mentioned`, `ticket.status_changed`, `sprint.started`, `sprint.completed`, `ticket.overdue_digest`; noisy edits OFF).
  - `REQ-060`: Real-time high-urgency alerts vs. daily digest, per-project quiet hours, and per-user Slack mention mute rules.
  - `REQ-061`, `NFR-007`: Transactional Outbox (`notification_outbox`), per-channel pacing (`>= 1.05s`), coalescing, `429 Retry-After` + exponential backoff + DLQ after 5 attempts.
  - `REQ-062`: Slack delivery audit log (`notification_deliveries`) & one-click retry UI for `DLQ`/`CONFIG_ERROR` rows.
  - `REQ-063`: `NotificationChannel` protocol abstraction cleanly decoupling domain events from channel implementations.

## 2. Database Tables Added in M3 (Alembic `0004_m3_sprints_and_slack_outbox.py`)
- `sprints`, `sprint_scope_events` (owning module: `sprints`)
- `sprint_report_snapshots` (owning module: `reports`)
- `tickets.sprint_id`, `tickets.rollover_count` + `idx_tickets_project_sprint_rank` (owning module: `tickets`)
- `project_slack_bindings`, `notification_rules`, `notification_outbox`, `notification_deliveries` (owning module: `notifications`)

## 3. Exit Criteria & Verification Commands
- `alembic upgrade head -> downgrade -1 -> upgrade head -> alembic check` exits `0`.
- 4-layer Slack isolation tests + `fake-slack` 429/backoff/DLQ/pacing chaos tests pass (`NFR-006`, `NFR-007`).
- Sprint lifecycle, atomic rollover, scope-change tagging, and bulk RBAC/FSM partial-failure tests pass.
- Real-time board SSE, swimlanes/WIP warnings, Kanban mode (`sprints_enabled=false`), and Slack Settings/Retry Playwright E2E pass.
- `pwsh -NoProfile -File .\scripts\ci.ps1` exits `0`.
- `uv run --directory apps/api python ../../scripts/check_traceability.py --milestone M3` exits `0`.
