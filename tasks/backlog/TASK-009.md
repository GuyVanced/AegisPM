# TASK-009: Project Membership Management & Last `PROJECT_ADMIN` Invariant

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-016, REQ-023
- **Owner Role(s):** Backend Agent, Security Reviewer Agent
- **Protected Paths Touched:** Yes (`apps/api/src/aegispm/rbac/**`) -> Security Reviewer REQUIRED
- **Dependencies:** TASK-004, TASK-008

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/rbac/models.py`
  - `apps/api/src/aegispm/rbac/pdp.py`
  - `apps/api/src/aegispm/audit/service.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `05_2_2_project_scoped_permissions`: `docs/blueprint/05-rbac-and-auth.md` (`L46-L78`)
  - `05_3_field_level_state_level_edge_case_rules`: `docs/blueprint/05-rbac-and-auth.md` (`L79-L88`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/rbac/membership_service.py`
- `apps/api/src/aegispm/rbac/router.py` (`GET/POST/PATCH/DELETE /api/v1/projects/{key}/members`)
- `apps/api/tests/security/test_project_memberships.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** a project with exactly 1 active `PROJECT_ADMIN`,
   **When** that admin attempts to remove or demote themselves,
   **Then** server rejects with `409 Conflict` (`error_code: LAST_PROJECT_ADMIN`) and membership remains unchanged.
2. **Given** a `PROJECT_ADMIN` adding or updating a member role,
   **When** `POST` or `PATCH /members` succeeds,
   **Then** `audit_events` records `actor_id`, `target_user_id`, `before_role`, and `after_role`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/security/test_project_memberships.py`
- `uv run --directory apps/api pytest tests/security/test_route_auth_coverage.py`
