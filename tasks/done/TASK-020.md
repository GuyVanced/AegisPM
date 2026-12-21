# TASK-020: Typed Ticket Links, Watchers, Member-Scoped Comments & Activity Timeline

- **Milestone:** M2 (Tickets, FSM, Subtasks, Attachments, Search & My Work)
- **Traces to:** REQ-034, REQ-035, REQ-036, REQ-040
- **Owner Role(s):** Backend Agent, Security Reviewer
- **Protected Paths Touched:** No
- **Dependencies:** TASK-018

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/tickets/models.py`
  - `apps/api/src/aegispm/audit/service.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `04_2_core_entities_ownership_invariants`: `docs/blueprint/04-domain-and-data.md` (`L56-L88`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/tickets/collaboration_service.py`
- `apps/api/src/aegispm/tickets/collaboration_router.py`
- `apps/api/src/aegispm/main.py`
- `apps/api/tests/test_ticket_collaboration.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** two tickets in authorized vs. unauthorized projects,
   **When** creating a typed link (`BLOCKS`, `RELATES_TO`, `DUPLICATES`),
   **Then** cross-project links to unauthorized projects return `404` and inverse `BLOCKED_BY` is computed at read time.
2. **Given** a Markdown comment with `@mention` tokens,
   **When** posted/edited/soft-deleted,
   **Then** mentions resolve strictly to active project members, `edited_at` is tracked, watch toggle works, and `/activity` returns a chronological timeline.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_ticket_collaboration.py tests/security/test_route_auth_coverage.py`
- `uv run --directory apps/api mypy --strict src tests`
