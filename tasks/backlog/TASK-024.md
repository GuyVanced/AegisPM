# TASK-024: OpenAPI Codegen + Frontend Query Foundations, Quick Create (`C`), Command Palette (`Cmd/Ctrl+K`) & Search UI

- **Milestone:** M2 (Tickets, FSM, Subtasks, Attachments, Search & My Work)
- **Traces to:** REQ-031, REQ-066, REQ-083
- **Owner Role(s):** Frontend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-022

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/web/src/shared/AppShell.tsx`
  - `apps/web/src/shared/apiClient.ts`
- **Blueprint Line Ranges (direct — do not open `BLUEPRINT_MAP.yaml`):**
  - Query key taxonomy & invalidation: `docs/blueprint/06-state-and-workflows.md:92-117`
  - Keyboard-first shortcuts: `docs/blueprint/09-ux-ia-and-design-system.md:82-96`

## Scope (Exact Files Expected)
- `contracts/openapi.json`
- `apps/web/src/api/generated.ts`
- `apps/web/src/shared/queryKeys.ts`
- `apps/web/src/features/tickets/QuickCreateModal.tsx`
- `apps/web/src/features/search/CommandPalette.tsx`
- `apps/web/src/features/search/GlobalSearchPage.tsx`
- `apps/web/src/shared/AppShell.tsx`
- `apps/web/src/App.tsx`

## Acceptance Criteria (Given / When / Then)
1. **Given** the updated OpenAPI contract,
   **When** `C` or `Cmd/Ctrl+K` is pressed outside text inputs,
   **Then** Quick Create Modal (requiring only `title` + project) or Command Palette opens and supports keyboard-only navigation and direct key jump (`PROJ-123`).
2. **Given** `/search?q=...`,
   **When** a user searches across authorized projects,
   **Then** highlighted FTS results and facets render cleanly with zero unauthorized leaks.

## Verification Commands (Must All Exit 0)
- `pnpm --dir apps/web exec tsc --noEmit`
- `pnpm --dir apps/web run lint`
- `pnpm --dir apps/web test`
- `uv run --directory apps/api python ../../scripts/check_design_system.py`
