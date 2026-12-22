# TASK-035: Sprint Planning Split-Pane UI & Sprint Completion/Rollover Wizard

- **Milestone:** M3 (Sprints, Real-Time Board, Bulk Actions & Isolated Slack)
- **Traces to:** REQ-047, REQ-048, REQ-049, REQ-054
- **Owner Role(s):** Frontend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-029, TASK-030

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/web/src/routes/` (existing project routes & nav)
  - `apps/web/src/lib/queryKeys.ts`
- **Blueprint Line Ranges:**
  - `req_module_e_sprints_boards`: `docs/blueprint/02-requirements.md:155-168`
  - `ux_ia_navigation`: `docs/blueprint/09-ux-ia-and-design-system.md:31-56`
  - `ux_screen_inventory`: `docs/blueprint/09-ux-ia-and-design-system.md:57-79`

## Scope (Exact Files Expected)
- `apps/web/src/features/sprints/` (API hooks, split-pane Sprint Planning page, Create/Edit Sprint modal, Start Sprint confirmation, Complete & Rollover Wizard modal — each file `<= 300` lines)
- Update project sidebar nav to hide Sprint navigation, story points, and velocity widgets cleanly when `project.sprints_enabled === false` (`REQ-054`)
- Vitest unit tests in `apps/web/src/features/sprints/`

## Acceptance Criteria (Given / When / Then)
1. **Given** a Scrum project (`sprints_enabled=true`),
   **When** opening `/p/:key/sprints`,
   **Then** a split pane displays Backlog (left) and Planned/Active Sprint (right) with live ticket & story-point counters, drag/keyboard move between backlog and sprint, Start Sprint, and Complete & Rollover wizard choosing `BACKLOG` or next `PLANNED` sprint.
2. **Given** a Kanban project (`sprints_enabled=false`, e.g., `DES`),
   **Then** Sprint nav links, story point inputs/badges, and velocity widgets are hidden cleanly.

## Verification Commands (Must All Exit 0)
- `pnpm --dir apps/web test`
- `pwsh -NoProfile -File .\scripts\ci.ps1`
