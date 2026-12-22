# TASK-042: Reports, Portfolio & Project Importer Web UI + Backlog Export

- **Milestone:** M4 (Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut)
- **Traces to:** REQ-070, REQ-071, REQ-072, REQ-073, REQ-074, REQ-075, REQ-076
- **Owner Role(s):** Frontend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-039, TASK-040

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/web/src/App.tsx`
  - `apps/web/src/shared/AppShell.tsx`
  - `apps/web/src/features/tickets/BacklogPage.tsx`
  - `apps/web/src/styles/tokens.css`
- **Blueprint Line Ranges:**
  - `ux_ia_navigation`: `docs/blueprint/09-ux-ia-and-design-system.md:31-56`
  - `ux_screen_inventory`: `docs/blueprint/09-ux-ia-and-design-system.md:57-79`

## Scope (Exact Files Expected)
- `apps/web/src/features/reports/types.ts`
- `apps/web/src/features/reports/BurndownChart.tsx`
- `apps/web/src/features/reports/VelocityChart.tsx`
- `apps/web/src/features/reports/CycleWorkloadPanels.tsx`
- `apps/web/src/features/reports/ProjectReportsPage.tsx`
- `apps/web/src/features/reports/PortfolioPage.tsx`
- `apps/web/src/features/imports/ProjectImportPage.tsx`
- Update `apps/web/src/features/tickets/BacklogPage.tsx` (Export CSV / JSON action), `apps/web/src/shared/AppShell.tsx`, `apps/web/src/App.tsx`

## Acceptance Criteria (Given / When / Then)
1. **Given** a Scrum project (`CORE`) on `/p/CORE/reports`,
   **Then** Burndown, Velocity, Cycle-Time & Aging, Team Workload, and CSV/JSON Export render cleanly in light & dark mode using semantic tokens (zero hardcoded hex codes).
2. **Given** a Kanban project (`DES`, `sprints_enabled=false`) on `/p/DES/reports`,
   **Then** Sprint Burndown & Velocity tabs are completely hidden (`REQ-054`).
3. **Given** `/portfolio`,
   **Then** only authorized projects render with active/blocked/overdue counts and Slack status pills.
4. **Given** `/p/:key/settings/import`,
   **Then** dry-run highlights line-level errors & duplicates before allowing idempotent execution.

## Verification Commands (Must All Exit 0)
- `pnpm --dir apps/web typecheck`
- `pnpm --dir apps/web lint`
- `uv run --directory apps/api python ../../scripts/check_design_system.py`
