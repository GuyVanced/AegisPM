# TASK-029: Sprint Lifecycle Service, API, Scope-Change Tagging & Atomic Rollover

- **Milestone:** M3 (Sprints, Real-Time Board, Bulk Actions & Isolated Slack)
- **Traces to:** REQ-047, REQ-049, REQ-050
- **Owner Role(s):** Backend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-028

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/sprints/models.py`
  - `apps/api/src/aegispm/reports/models.py`
  - `apps/api/src/aegispm/tickets/models.py` (L41-L160)
- **Blueprint Line Ranges:**
  - `req_module_e_sprints_boards`: `docs/blueprint/02-requirements.md:155-168`
  - `fsm_sprint_lifecycle`: `docs/blueprint/06-state-and-workflows.md:59-80`

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/sprints/schemas.py`
- `apps/api/src/aegispm/sprints/service.py` (split into `<= 300` line submodules if needed)
- `apps/api/src/aegispm/sprints/router.py` (mounted in `apps/api/src/aegispm/main.py`)
- `apps/api/tests/test_sprints_lifecycle.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** a project with `sprints_enabled=true` and `PROJECT_LEAD`+ role,
   **When** creating, starting, completing (with rollover destination `BACKLOG` or target `PLANNED` sprint), canceling, or archiving a sprint,
   **Then** all guards (single active sprint, `>= 1` ticket to start, valid dates, same-project rollover target) are enforced, forbidden transitions return `409 INVALID_SPRINT_TRANSITION`, and `ACTIVE -> COMPLETED` atomically freezes `sprint_report_snapshots`, rolls over incomplete tickets with `rollover_count += 1`, and writes `audit_events`.
2. **Given** an `ACTIVE` sprint,
   **When** tickets are added to or removed from the active sprint,
   **Then** `sprint_scope_events` records `ADDED`/`REMOVED` with `story_points_at_change` and `actor_id`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_sprints_lifecycle.py tests/test_rbac_matrix.py`
- `uv run --directory apps/api python ../../scripts/gen_code_map.py`
- `pwsh -NoProfile -File .\scripts\ci.ps1`
