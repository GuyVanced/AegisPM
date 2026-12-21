# TASK-031: Project-Scoped Real-Time Board SSE Stream

- **Milestone:** M3 (Sprints, Real-Time Board, Bulk Actions & Isolated Slack)
- **Traces to:** REQ-053
- **Owner Role(s):** Backend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-029, TASK-030

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/notifications/sse.py` (or existing notifications SSE module)
  - `apps/api/src/aegispm/tickets/router.py`
- **Blueprint Line Ranges:**
  - `state_sse_realtime`: `docs/blueprint/06-state-and-workflows.md:123-131`

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/projects/events.py` (Postgres `NOTIFY project_events:<project_id>` publisher + SSE subscriber)
- `apps/api/src/aegispm/projects/router.py` (`GET /api/v1/projects/{key}/events/stream`)
- Emit project board events on ticket create/update/transition/delete/bulk and sprint start/complete
- `apps/api/tests/test_project_sse.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** an authorized project member subscribed to `GET /api/v1/projects/{key}/events/stream`,
   **When** another user creates, edits, moves, transitions, or bulk-mutates a ticket or changes sprint state in that project,
   **Then** a compact JSON SSE event (`ticket.changed` / `sprint.changed`) is delivered within `< 1s` without leaking events from other projects.
2. **Given** a non-member requesting `/api/v1/projects/{key}/events/stream`,
   **Then** the API returns `404` (project invisibility invariant).

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_project_sse.py tests/test_rbac_matrix.py`
- `uv run --directory apps/api python ../../scripts/gen_code_map.py`
- `pwsh -NoProfile -File .\scripts\ci.ps1`
