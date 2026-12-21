# TASK-026: Frontend Ticket Detail View & Slide-Over Drawer (`409 Conflict` Banner, Subtasks, Links, Comments, Attachments)

- **Milestone:** M2 (Tickets, FSM, Subtasks, Attachments, Search & My Work)
- **Traces to:** REQ-032, REQ-033, REQ-034, REQ-035, REQ-036, REQ-037, REQ-038, REQ-039, REQ-040, REQ-042, REQ-043, NFR-003
- **Owner Role(s):** Frontend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-021, TASK-025

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/web/src/features/tickets/BacklogPage.tsx`
  - `apps/web/src/shared/queryKeys.ts`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `06_3_4_conflict_handling_409_conflict_ux_req_039`: `docs/blueprint/06-state-and-workflows.md` (`L132-L138`)
  - `09_3_complete_screen_inventory_16_key_screens_flows`: `docs/blueprint/09-ux-ia-and-design-system.md` (`L57-L79`)

## Scope (Exact Files Expected)
- `apps/web/src/features/tickets/TicketDetailView.tsx`
- `apps/web/src/features/tickets/TicketDetailPage.tsx`
- `apps/web/src/features/tickets/TicketDetailDrawer.tsx`
- `apps/web/src/features/tickets/ConflictBanner.tsx`
- `apps/web/src/features/tickets/TicketDetailView.test.tsx`
- `apps/web/src/App.tsx`

## Acceptance Criteria (Given / When / Then)
1. **Given** `/p/:key/tickets/:ticketKey` or `?ticket=KEY` drawer,
   **When** editing title/description/attributes, transitioning status, managing subtasks/links/watchers, posting `@mention` comments, or uploading attachments,
   **Then** all updates persist, `_permissions.allowed_transitions` governs status choices, and chronological activity renders.
2. **Given** a `409 Conflict` response from stale `version`/`If-Match`,
   **When** saving an edit,
   **Then** `ConflictBanner` opens without losing unsaved text, offering "Reload latest (copy my text)" and "Review diff & force save".

## Verification Commands (Must All Exit 0)
- `pnpm --dir apps/web exec tsc --noEmit`
- `pnpm --dir apps/web run lint`
- `pnpm --dir apps/web test`
