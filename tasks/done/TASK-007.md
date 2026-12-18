# TASK-007: User Profile Preferences API & `/settings/profile` UI

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-006, NFR-011
- **Owner Role(s):** Backend Agent, Frontend Agent
- **Protected Paths Touched:** Yes (`apps/api/src/aegispm/identity/**`) -> Security Reviewer REQUIRED
- **Dependencies:** TASK-002, TASK-011

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/identity/router.py`
  - `apps/web/src/shared/theme.ts`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `09_4_2_density_modes_perceived_speed_req_006_nfr_00`: `docs/blueprint/09-ux-ia-and-design-system.md` (`L97-L103`)
  - `01_2_engineering_operational_assumptions`: `docs/blueprint/01-assumptions-and-open-questions.md` (`L29-L43`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/identity/router.py` (`GET/PATCH /api/v1/users/me/preferences`)
- `apps/web/src/features/profile/ProfileSettingsPage.tsx`
- `apps/web/src/features/profile/ProfileSettingsPage.test.tsx`
- `apps/api/tests/test_profile_preferences.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** an authenticated user updating `timezone`, `theme` (`light`/`dark`/`system`), `density` (`comfortable`/`compact`), or `slack_user_id`,
   **When** `PATCH /api/v1/users/me/preferences` executes with valid IANA timezone,
   **Then** preferences persist in `users.timezone` / `users.preferences_json` and apply immediately in the UI without reload.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_profile_preferences.py`
- `pnpm --dir apps/web test`
- `uv run --directory apps/api python ../../scripts/check_design_system.py`
