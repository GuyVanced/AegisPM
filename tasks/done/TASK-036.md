# TASK-036: Kanban/Sprint Board UI, Swimlanes, WIP Warnings, Bulk Action Bar & Real-Time SSE

- **Milestone:** M3 (Sprints, Real-Time Board, Bulk Actions & Isolated Slack)
- **Traces to:** REQ-046, REQ-051, REQ-052, REQ-053, REQ-054
- **Owner Role(s):** Frontend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-030, TASK-031, TASK-035

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/web/src/features/backlog/` (existing Backlog list & LexoRank reorder)
  - `apps/web/src/features/inbox/` (existing SSE client pattern)
- **Blueprint Line Ranges:**
  - `state_optimistic_rollback`: `docs/blueprint/06-state-and-workflows.md:118-138`
  - `ux_density_speed`: `docs/blueprint/09-ux-ia-and-design-system.md:97-103`
  - `ux_components_a11y`: `docs/blueprint/09-ux-ia-and-design-system.md:197-221`

## Scope (Exact Files Expected)
- `apps/web/src/features/board/` (Board page `/p/:key/board`, workflow columns, WIP limit warnings, swimlanes None/Assignee/Epic/Priority, LexoRank DnD + keyboard fallback, optimistic rollback, project SSE subscription — each file `<= 300` lines)
- `apps/web/src/features/backlog/BulkActionBar.tsx` (multi-select checkboxes + atomic bulk action toolbar with partial-failure toast/report)
- Vitest unit tests in `apps/web/src/features/board/`

## Acceptance Criteria (Given / When / Then)
1. **Given** a project board at `/p/:key/board`,
   **When** toggling swimlanes, dragging or keyboard-moving cards across columns, or exceeding a column's `wip_limit`,
   **Then** transitions enforce FSM guards (prompting for blocker reason/resolution when required), WIP warning badges appear, optimistic moves roll back on error, and another tab updates in `< 1s` via SSE.
2. **Given** multiple tickets selected in Backlog,
   **When** applying a bulk status/assignee/sprint/priority/label mutation,
   **Then** partial failures display per-ticket failure reasons clearly while succeeded tickets refresh.

## Verification Commands (Must All Exit 0)
- `pnpm --dir apps/web test`
- `pwsh -NoProfile -File .\scripts\ci.ps1`
