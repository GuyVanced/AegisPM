# TASK-030: Ticket Bulk Mutations API & Sprint Assignment Integration

- **Milestone:** M3 (Sprints, Real-Time Board, Bulk Actions & Isolated Slack)
- **Traces to:** REQ-050, REQ-052
- **Owner Role(s):** Backend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-029

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/tickets/update_service.py`
  - `apps/api/src/aegispm/tickets/transition_service.py`
  - `apps/api/src/aegispm/tickets/router.py`
- **Blueprint Line Ranges:**
  - `req_module_e_sprints_boards`: `docs/blueprint/02-requirements.md:155-168`
  - `fsm_ticket_lifecycle`: `docs/blueprint/06-state-and-workflows.md:8-58`

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/tickets/bulk_service.py`
- `apps/api/src/aegispm/tickets/schemas.py` & `update_service.py` (add `sprint_id` support + `sprint_scope_events` hook)
- `apps/api/src/aegispm/tickets/router.py` (`POST /api/v1/projects/{key}/tickets/bulk`)
- `apps/api/tests/test_tickets_bulk.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** a batch of tickets in a project and an actor with `ticket:bulk_mutate`,
   **When** invoking `POST /api/v1/projects/{key}/tickets/bulk` (status, assignee, sprint, priority, labels),
   **Then** each ticket independently enforces RBAC (e.g., QA approval gate) and FSM guards, succeeding tickets commit cleanly with audit events and version increments, and failing tickets are returned in a structured `failures[]` list with ticket key, code, and reason.
2. **Given** a ticket updated to enter or leave an `ACTIVE` sprint via single update or bulk action,
   **Then** same-project sprint ownership is enforced and `sprint_scope_events` records the mid-sprint scope change.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_tickets_bulk.py tests/test_rbac_matrix.py`
- `uv run --directory apps/api python ../../scripts/gen_code_map.py`
- `pwsh -NoProfile -File .\scripts\ci.ps1`
