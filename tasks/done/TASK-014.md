# TASK-014: Admin Console UI (Users, Deactivation, Projects, Sessions) & Feature Flags

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-004, REQ-005, REQ-010, REQ-078, REQ-085
- **Owner Role(s):** Backend Agent, Frontend Agent
- **Protected Paths Touched:** No (consumes protected `identity` admin APIs)
- **Dependencies:** TASK-003, TASK-006, TASK-011

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/identity/admin_router.py`
  - `apps/api/src/aegispm/projects/models.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `09_3_complete_screen_inventory_16_key_screens_flows`: `docs/blueprint/09-ux-ia-and-design-system.md` (`L75-L77`)
  - `10_2_2_mandatory_regression_proofing_rules`: `docs/blueprint/10-quality-and-observability.md` (`L34-L41`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/projects/feature_flags_router.py` (`GET/PATCH /api/v1/admin/feature-flags`)
- `apps/web/src/features/admin/AdminUsersPage.tsx` (`/admin/users` create, one-time reset link modal, deactivate confirm, revoke sessions)
- `apps/web/src/features/admin/AdminProjectsPage.tsx` (`/admin/projects` registry + audited override view)
- `apps/api/tests/test_feature_flags.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** an `ORG_ADMIN` in `/admin/users`,
   **When** creating a user or clicking Generate Reset Link,
   **Then** one-time link is displayed once with copy button, and Deactivate revokes sessions immediately.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_feature_flags.py`
- `pnpm --dir apps/web run typecheck && pnpm --dir apps/web run lint && pnpm --dir apps/web test`
