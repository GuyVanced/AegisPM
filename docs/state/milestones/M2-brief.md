# Milestone 2 Brief — Tickets, FSM, Subtasks, Attachments, Search & My Work

- **Milestone ID:** `M2`
- **Status:** `IN_PROGRESS`
- **Forbidden Horizon (DO NOT implement or add schema for):** `M3`, `M4`, `M5`, `v1`, `Later` (no `sprints`, `tickets.sprint_id`, `sprint_report_snapshots`, `project_slack_bindings`, `notification_rules`, `notification_outbox`, `notification_deliveries`, `custom_field_definitions`, `custom_fields_json`, `ticket_key_aliases`, Kanban board/bulk ops, reports, importer, OIDC, TOTP MFA, or time logging).

## 1. Requirements Covered in M2
- **Tickets, Subtasks & Concurrency:** `REQ-031` (fast ticket creation with monotonic `PROJ-123` keys), `REQ-032` (ticket attributes), `REQ-033` (1-level subtasks + progress roll-up), `REQ-039` (optimistic concurrency via `version` / `ETag` / `If-Match` + `409 Conflict` banner), `REQ-042` (inline editing), `REQ-046` (LexoRank fractional indexing + keyboard reorder fallback).
- **Lifecycle FSM & Collaboration:** `REQ-034` (typed ticket links within authorized projects, `404` cross-project), `REQ-035` (Markdown comments with member-scoped `@mention`, edit history, soft-delete), `REQ-036` (watchers), `REQ-038` (explicit ticket state machine with QA gate & blocker/resolution guards), `REQ-040` (chronological activity timeline), `REQ-043` (automatic cycle-time & lead-time tracking).
- **Attachments, Search, Views & My Work:** `REQ-037` (attachments <= 25 MB, magic-byte MIME validation, SHA-256 deduplication, authenticated download, raster thumbnails), `REQ-064` (in-app notification inbox + SSE), `REQ-066` (PostgreSQL `tsvector` + `pg_trgm` search filtered by membership), `REQ-067` (URL-as-state filtering), `REQ-068` (personal/project Saved Views), `REQ-069` (My Work dashboard), `REQ-083` (`Cmd/Ctrl+K` Command Palette), `NFR-003` (optimistic UI updates <30ms with rollback).

## 2. Database Tables Added in M2 (Alembic `0003_m2_tickets_attachments_search.py`)
- `project_counters`, `tickets`, `ticket_labels`, `ticket_links`, `ticket_watchers`, `comments`, `saved_views` (owning module: `tickets`)
- `file_blobs`, `attachments` (owning module: `attachments`)
- `in_app_notifications` (owning module: `notifications`)
- `idempotency_keys` (owning module: `shared`)
- Plus `idx_audit_events_project_resource` on `audit_events` (`audit`)

## 3. Core API & UI Surface
- Tickets & Collaboration: `/api/v1/projects/{key}/tickets`, `/api/v1/tickets/{ticket_key}` (`GET`/`PATCH`/`DELETE`), `/transition`, `/subtasks`, `/links`, `/watch`, `/comments`, `/activity`, `/attachments`, `/api/v1/attachments/{id}/download`, `/thumbnail`.
- Search, Views & Inbox: `/api/v1/search`, `/api/v1/projects/{key}/saved-views`, `/api/v1/my-work`, `/api/v1/notifications`, `/api/v1/notifications/stream` (SSE).
- UI Routes & Modals: Quick Create (`C`), Command Palette (`Cmd/Ctrl+K`), `/search`, `/p/:key/backlog` (URL-as-state filters, Saved Views, inline edit, LexoRank reorder), `/p/:key/tickets/:ticketKey` & `?ticket=` drawer (`409 Conflict` banner), `/my-work`, `/inbox`.

## 4. Exit Criteria & Verification Commands
- `alembic upgrade head -> downgrade -1 -> upgrade head -> alembic check` exits `0`.
- Hypothesis 50-step FSM property tests pass.
- RBAC matrix + route-auth coverage pass with zero cross-project `404` leaks.
- Playwright E2E conflict & keyboard-only creation tests pass.
- `pwsh -NoProfile -File .\scripts\ci.ps1` exits `0`.
- `uv run --directory apps/api python ../../scripts/check_traceability.py --milestone M2` exits `0`.
