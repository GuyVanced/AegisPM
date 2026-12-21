# TASK-017: LexoRank Fractional Indexing & Idempotency Helper

- **Milestone:** M2 (Tickets, FSM, Subtasks, Attachments, Search & My Work)
- **Traces to:** REQ-046, REQ-039
- **Owner Role(s):** Backend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-016

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/shared/models.py`
  - `apps/api/src/aegispm/shared/errors.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `04_3_2_drag_and_drop_ordering_lexorank_req_046`: `docs/blueprint/04-domain-and-data.md` (`L98-L103`)
  - `04_3_4_optimistic_concurrency_idempotency_req_039`: `docs/blueprint/04-domain-and-data.md` (`L114-L126`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/shared/lexorank.py`
- `apps/api/src/aegispm/shared/idempotency.py`
- `apps/api/tests/test_lexorank_and_idempotency.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** two LexoRank strings `a < b`,
   **When** `rank_between(a, b)` is called repeatedly,
   **Then** it produces a valid base-36 rank strictly between `a` and `b` in O(1), and flags rebalance when `len(rank) > 48`.
2. **Given** an `Idempotency-Key` header and request payload hash,
   **When** replayed with the same payload within 24h,
   **Then** the cached response is returned; when replayed with a different payload hash, `409 Conflict` is raised.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_lexorank_and_idempotency.py`
- `uv run --directory apps/api mypy --strict src tests`
- `uv run --directory apps/api lint-imports`
