# TASK-011: Persistent Left Rail Shell, Live `/login` & `/setup` First-Run Wizard

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-001, REQ-054, REQ-082, NFR-002, NFR-011
- **Owner Role(s):** Backend Agent, Frontend Agent
- **Protected Paths Touched:** No (consumes auth/setup APIs)
- **Dependencies:** TASK-002, TASK-008

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/web/src/features/auth/LoginPage.tsx`
  - `apps/web/src/styles/tokens.css`
  - `apps/api/src/aegispm/main.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `09_2_information_architecture_navigation_model`: `docs/blueprint/09-ux-ia-and-design-system.md` (`L31-L55`)
  - `09_6_component_inventory_mandatory_8_state_matrix`: `docs/blueprint/09-ux-ia-and-design-system.md` (`L197-L213`)
  - `14_1_2_human_first_run_web_wizard_setup`: `docs/blueprint/14-onboarding-and-ops.md` (`L22-L30`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/identity/setup_router.py` (`POST /api/v1/setup/initialize` returning `404` once initialized)
- `apps/web/src/shared/apiClient.ts` (cookie + `X-CSRF-Token` fetch wrapper + RFC 9457 error parser)
- `apps/web/src/shared/AppShell.tsx` (224px/56px collapsible `[` rail, project switcher, adaptive non-dev chrome hiding Sprints when `sprints_enabled=false`)
- `apps/web/src/features/auth/LoginPage.tsx` (live `POST /api/v1/auth/login` + lockout countdown)
- `apps/web/src/features/setup/SetupWizardPage.tsx` (`/setup`)
- `apps/web/src/App.tsx`

## Acceptance Criteria (Given / When / Then)
1. **Given** an uninitialized instance (`/api/v1/setup/status` -> `initialized: false`),
   **When** user completes `/setup`,
   **Then** org + `ORG_ADMIN` are created and subsequent `GET/POST /setup` returns `404 Not Found`.
2. **Given** a non-dev project with `sprints_enabled=false`,
   **When** selected in Left Rail,
   **Then** Sprint Planning navigation item is hidden completely.

## Verification Commands (Must All Exit 0)
- `pnpm --dir apps/web run typecheck`
- `pnpm --dir apps/web run lint`
- `pnpm --dir apps/web test`
- `uv run --directory apps/api python ../../scripts/check_design_system.py`
