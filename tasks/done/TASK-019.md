# TASK-019: Ticket Lifecycle FSM, Guards, Cycle-Time Tracking & Hypothesis Property Tests

- **Milestone:** M2 (Tickets, FSM, Subtasks, Attachments, Search & My Work)
- **Traces to:** REQ-038, REQ-043
- **Owner Role(s):** Backend Agent, QA Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-018

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/tickets/service.py`
  - `apps/api/src/aegispm/workflows/service.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `06_1_ticket_lifecycle_state_machine_req_038`: `docs/blueprint/06-state-and-workflows.md` (`L8-L58`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/tickets/fsm.py`
- `apps/api/src/aegispm/tickets/service.py`
- `apps/api/src/aegispm/tickets/router.py`
- `apps/api/tests/test_ticket_fsm.py`
- `apps/api/tests/test_ticket_fsm_hypothesis.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** a project with `qa_gate_enabled=true`,
   **When** a `CONTRIBUTOR` attempts `IN_PROGRESS -> DONE` or `BACKLOG -> DONE`,
   **Then** the FSM rejects the transition with `403`/`422`, and `BLOCKED` requires `blocker_reason` (min 5 chars) while `CANCELLED` requires `resolution`.
2. **Given** a ticket transitioning through `IN_PROGRESS`, `BLOCKED`, and `DONE`,
   **When** transitions commit,
   **Then** `started_at`, `blocked_since`, `blocked_duration_sec`, and `completed_at` are tracked accurately, and Hypothesis 50-step fuzzing preserves all invariants.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_ticket_fsm.py tests/test_ticket_fsm_hypothesis.py`
- `uv run --directory apps/api mypy --strict src tests`
