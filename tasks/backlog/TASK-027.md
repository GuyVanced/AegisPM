# TASK-027: Frontend My Work Home, In-App Inbox UI, M2 Seed Tickets & M2 Exit Verification

- **Milestone:** M2 (Tickets, FSM, Subtasks, Attachments, Search & My Work)
- **Traces to:** REQ-064, REQ-069, NFR-003
- **Owner Role(s):** Frontend Agent, Backend Agent, QA Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-023, TASK-026

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/cli.py`
  - `apps/web/src/shared/AppShell.tsx`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `09_3_complete_screen_inventory_16_key_screens_flows`: `docs/blueprint/09-ux-ia-and-design-system.md` (`L57-L79`)

## Scope (Exact Files Expected)
- `apps/web/src/features/my-work/MyWorkPage.tsx`
- `apps/web/src/features/inbox/InboxPage.tsx`
- `apps/web/src/shared/AppShell.tsx`
- `apps/web/src/App.tsx`
- `apps/api/src/aegispm/cli.py` (deterministic M2 seed tickets, subtasks, links, comments)
- `apps/web/e2e/m2_tickets.spec.ts`

## Acceptance Criteria (Given / When / Then)
1. **Given** `/my-work` and `/inbox`,
   **When** an authenticated user opens them,
   **Then** My Work shows Urgent/Blocked, Assigned Active, and Watching/Mentions bands, and Inbox streams unread notifications with mark-read actions.
2. **Given** full M2 E2E Playwright and CI verification,
   **When** `scripts/ci.ps1` and `scripts/check_traceability.py --milestone M2` run,
   **Then** keyboard-only ticket creation, `409 Conflict` banner, and all M2 traceability rows pass with exit `0`.

## Verification Commands (Must All Exit 0)
- `pwsh -NoProfile -File .\scripts\ci.ps1`
- `uv run --directory apps/api python ../../scripts/check_traceability.py --milestone M2`
