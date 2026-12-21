# TASK-022: PostgreSQL FTS + `pg_trgm` Search, Saved Views & My Work API

- **Milestone:** M2 (Tickets, FSM, Subtasks, Attachments, Search & My Work)
- **Traces to:** REQ-066, REQ-068, REQ-069
- **Owner Role(s):** Backend Agent, Security Reviewer
- **Protected Paths Touched:** No
- **Dependencies:** TASK-018, TASK-020

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `docs/state/CODE_MAP.md`
  - `apps/api/src/aegispm/tickets/models.py`
  - `apps/api/src/aegispm/rbac/dependencies.py`
- **Blueprint Line Ranges (direct — do not open `BLUEPRINT_MAP.yaml`):**
  - Full-text search indexing: `docs/blueprint/04-domain-and-data.md:127-143`

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/tickets/search_service.py`
- `apps/api/src/aegispm/tickets/search_router.py`
- `apps/api/src/aegispm/main.py`
- `apps/api/tests/test_search_and_saved_views.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** a search query `q` or key lookup,
   **When** `GET /api/v1/search` executes,
   **Then** `tsvector` + `pg_trgm` results are filtered inside the innermost query by `project_memberships` with zero non-member project leaks.
2. **Given** personal/project Saved Views and My Work endpoints,
   **When** `GET/POST/DELETE /api/v1/projects/{key}/saved-views` and `GET /api/v1/my-work` run,
   **Then** Saved Views persist URL filter schemas and My Work returns urgent/blocked, assigned active, and watched tickets.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_search_and_saved_views.py tests/security/test_route_auth_coverage.py`
- `uv run --directory apps/api mypy --strict src tests`
