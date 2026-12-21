# TASK-023: In-App Notifications Inbox API & SSE Stream

- **Milestone:** M2 (Tickets, FSM, Subtasks, Attachments, Search & My Work)
- **Traces to:** REQ-064
- **Owner Role(s):** Backend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-018, TASK-020

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/notifications/models.py`
  - `apps/api/src/aegispm/rbac/dependencies.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `06_3_3_real_time_updates_via_project_scoped_sse_req`: `docs/blueprint/06-state-and-workflows.md` (`L123-L131`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/notifications/service.py`
- `apps/api/src/aegispm/notifications/router.py`
- `apps/api/src/aegispm/main.py`
- `apps/api/tests/test_in_app_notifications.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** `@mention`, assignment, or watched-ticket events,
   **When** notifications are created and listed via `GET /api/v1/notifications`,
   **Then** only the recipient user sees them, unread counts are accurate, and mark-read / mark-all-read update `read_at`.
2. **Given** an authenticated client connecting to `GET /api/v1/notifications/stream`,
   **When** new notifications arrive via Postgres `LISTEN/NOTIFY`,
   **Then** minimal invalidation envelopes stream over SSE without leaking body PII.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_in_app_notifications.py tests/security/test_route_auth_coverage.py`
- `uv run --directory apps/api mypy --strict src tests`
