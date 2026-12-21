# TASK-018: Ticket CRUD, Atomic `PROJ-123` Keys, Optimistic Concurrency, Subtasks & Labels

- **Milestone:** M2 (Tickets, FSM, Subtasks, Attachments, Search & My Work)
- **Traces to:** REQ-031, REQ-032, REQ-033, REQ-039, REQ-046
- **Owner Role(s):** Backend Agent, Security Reviewer
- **Protected Paths Touched:** No (touches `tickets/` and `projects/` delete guard)
- **Dependencies:** TASK-016, TASK-017

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/tickets/models.py`
  - `apps/api/src/aegispm/rbac/dependencies.py`
  - `apps/api/src/aegispm/projects/service.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `04_3_1_id_ticket_key_strategy_req_031_asm_023`: `docs/blueprint/04-domain-and-data.md` (`L91-L97`)
  - `04_3_4_optimistic_concurrency_idempotency_req_039`: `docs/blueprint/04-domain-and-data.md` (`L114-L126`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/tickets/schemas.py`
- `apps/api/src/aegispm/tickets/service.py`
- `apps/api/src/aegispm/tickets/router.py`
- `apps/api/src/aegispm/main.py`
- `apps/api/tests/test_tickets_crud.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** an authorized project member creating a ticket with only `title`,
   **When** `POST /api/v1/projects/{key}/tickets` runs,
   **Then** an atomic monotonic `PROJ-123` key is generated, defaults (`TASK`, `MEDIUM`, `BACKLOG`/`TODO`) apply, reporter auto-watches, and `ETag` + `version=1` are returned.
2. **Given** a stale `version` or `If-Match` header on `PATCH /api/v1/tickets/{ticket_key}`,
   **When** another user already incremented `version`,
   **Then** API returns `409 Conflict` with `latest_server_state` and preserves server data.
3. **Given** a non-Epic ticket,
   **When** creating a subtask (`parent_ticket_id`),
   **Then** 1-level nesting succeeds and progress roll-up is returned; nesting a subtask under a subtask returns `422`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_tickets_crud.py tests/security/test_route_auth_coverage.py`
- `uv run --directory apps/api mypy --strict src tests`
- `uv run --directory apps/api lint-imports`
