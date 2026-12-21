# TASK-025: Frontend Backlog List with URL-as-State Filters, Saved Views, Inline Editing & LexoRank Reorder

- **Milestone:** M2 (Tickets, FSM, Subtasks, Attachments, Search & My Work)
- **Traces to:** REQ-042, REQ-046, REQ-067, REQ-068, NFR-003
- **Owner Role(s):** Frontend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-024

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/web/src/shared/queryKeys.ts`
  - `apps/web/src/App.tsx`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `06_3_2_optimistic_updates_rollback_nfr_003`: `docs/blueprint/06-state-and-workflows.md` (`L118-L122`)
  - `09_3_complete_screen_inventory_16_key_screens_flows`: `docs/blueprint/09-ux-ia-and-design-system.md` (`L57-L79`)

## Scope (Exact Files Expected)
- `apps/web/src/features/tickets/BacklogPage.tsx`
- `apps/web/src/features/tickets/TicketFiltersBar.tsx`
- `apps/web/src/features/tickets/BacklogPage.test.tsx`
- `apps/web/src/App.tsx`

## Acceptance Criteria (Given / When / Then)
1. **Given** `/p/:key/backlog`,
   **When** filters, sort, or search query `q` change,
   **Then** they serialize into URL query params (`REQ-067`) and Saved Views tabs load/save filter schemas.
2. **Given** inline status/priority/assignee edits or `Alt+Up`/`Alt+Down` LexoRank reorder,
   **When** triggered by mouse or keyboard,
   **Then** optimistic UI updates apply immediately and roll back cleanly on server error.

## Verification Commands (Must All Exit 0)
- `pnpm --dir apps/web exec tsc --noEmit`
- `pnpm --dir apps/web run lint`
- `pnpm --dir apps/web test`
