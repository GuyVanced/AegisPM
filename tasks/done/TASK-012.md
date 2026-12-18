# TASK-012: Project Overview & Project Settings UI (`General`, `Members & Roles`)

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-015, REQ-023, REQ-025, REQ-026, NFR-011
- **Owner Role(s):** Backend Agent, Frontend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-009, TASK-010, TASK-011

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/web/src/shared/AppShell.tsx`
  - `apps/web/src/shared/apiClient.ts`
  - `apps/api/src/aegispm/projects/router.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `09_3_complete_screen_inventory_16_key_screens_flows`: `docs/blueprint/09-ux-ia-and-design-system.md` (`L57-L78`)
  - `05_4_2_ui_reflection_without_client_trust_req_015`: `docs/blueprint/05-rbac-and-auth.md` (`L99-L112`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/projects/router.py` (`GET /api/v1/projects/{key}/overview` returning `_permissions`)
- `apps/web/src/features/projects/ProjectOverviewPage.tsx` (`/p/:key/overview`)
- `apps/web/src/features/projects/ProjectGeneralSettingsPage.tsx` (`/p/:key/settings/general`)
- `apps/web/src/features/projects/ProjectMembersPage.tsx` (`/p/:key/settings/members`)
- `apps/web/src/features/projects/ProjectPages.test.tsx`

## Acceptance Criteria (Given / When / Then)
1. **Given** a `VIEWER` or `CONTRIBUTOR` visiting `/p/:key/overview`,
   **When** `_permissions.can_update_settings == false`,
   **Then** mutating settings controls are hidden/disabled with required-role tooltip, and direct navigation to unauthorized project renders `404 Not Found`.

## Verification Commands (Must All Exit 0)
- `pnpm --dir apps/web run typecheck && pnpm --dir apps/web run lint && pnpm --dir apps/web test`
- `uv run --directory apps/api python ../../scripts/check_design_system.py`
