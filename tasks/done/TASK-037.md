# TASK-037: Project Settings Slack Integration & Delivery Audit UI + M3 Seeds & Playwright E2E

- **Milestone:** M3 (Sprints, Real-Time Board, Bulk Actions & Isolated Slack)
- **Traces to:** REQ-057, REQ-062, NFR-006, NFR-007
- **Owner Role(s):** Frontend Agent, QA/E2E Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-034, TASK-036

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/web/src/features/projects/` (Project Settings tabs)
  - `apps/api/src/aegispm/cli/seed.py`
  - `apps/web/e2e/` (existing M2 Playwright E2E specs)
- **Blueprint Line Ranges:**
  - `slack_connectivity_isolation`: `docs/blueprint/08-slack-integration.md:22-56`
  - `slack_outbox_dlq_abstraction`: `docs/blueprint/08-slack-integration.md:139-143`

## Scope (Exact Files Expected)
- `apps/web/src/features/slack/` (Project Settings Slack tab: channel bind/test, event rules toggle, quiet hours, delivery audit log table with masked tokens & one-click Retry for `DLQ`/`CONFIG_ERROR` — each file `<= 300` lines)
- Update `apps/api/src/aegispm/cli/seed.py` with idempotent M3 demo sprints for `CORE` (active + planned) and Kanban mode verification for `DES`
- Playwright E2E spec covering Sprint Planning/Rollover, Board WIP/SSE/Kanban mode, Bulk action partial failure, and Slack binding isolation + delivery retry
- Update `docs/state/TRACEABILITY.csv` for all M3 requirements

## Acceptance Criteria (Given / When / Then)
1. **Given** Project Settings -> Slack Integrations for a `PROJECT_ADMIN`,
   **When** binding a private channel, toggling curated event rules, testing delivery, and retrying a `DLQ` item,
   **Then** raw tokens are never displayed, delivery latency/status/HTTP code render cleanly, and cross-project duplicate channel binding surfaces `CHANNEL_ALREADY_BOUND`.
2. **Given** the full M3 Playwright E2E suite and `check_traceability.py --milestone M3`,
   **Then** all M3 acceptance criteria pass and `scripts/ci.ps1` exits `0`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api python ../../scripts/check_traceability.py --milestone M3`
- `pwsh -NoProfile -File .\scripts\ci.ps1`
