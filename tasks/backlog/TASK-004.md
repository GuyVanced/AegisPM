# TASK-004: Centralized RBAC PDP, `policy_matrix.py`, 404 Isolation & Route Auth Gate

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-018, NFR-010
- **Owner Role(s):** Backend Agent, Security Reviewer Agent
- **Protected Paths Touched:** Yes (`apps/api/src/aegispm/rbac/**`) -> Security Reviewer REQUIRED
- **Dependencies:** TASK-002

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/rbac/__init__.py`
  - `apps/api/src/aegispm/rbac/models.py`
  - `apps/api/src/aegispm/main.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `05_1_dual_layer_role_taxonomy`: `docs/blueprint/05-rbac-and-auth.md` (`L8-L29`)
  - `05_2_full_permission_matrix_role_x_resource_x_actio`: `docs/blueprint/05-rbac-and-auth.md` (`L30-L78`)
  - `05_4_server_side_pdp_architecture_ui_permission_ref`: `docs/blueprint/05-rbac-and-auth.md` (`L89-L112`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/rbac/policy_matrix.py` (declarative `(Role, ResourceAction) -> Allow/Deny/Own/Override` truth table)
- `apps/api/src/aegispm/rbac/pdp.py` (`authorize()`, `_permissions` computer, `ORG_ADMIN` `override=true` audit enforcement)
- `apps/api/src/aegispm/rbac/dependencies.py` (`AuthenticatedActor`, `PolicyCheck` FastAPI dependencies)
- `apps/api/tests/security/test_route_auth_coverage.py` (static introspection of `app.routes` against explicit public allowlist)

## Acceptance Criteria (Given / When / Then)
1. **Given** any FastAPI route not in the public allowlist (`/healthz`, `/readyz`, `/metrics`, `/api/v1/auth/login`, `/api/v1/auth/csrf`, `/api/v1/setup/status`),
   **When** `test_route_auth_coverage.py` inspects `app.routes`,
   **Then** every route declares `AuthenticatedActor` + `PolicyCheck` dependencies.
2. **Given** an authenticated `ORG_MEMBER` who is NOT a member of `PROJ_B`,
   **When** calling `pdp.authorize(actor, "project:read", project_id=PROJ_B.id)`,
   **Then** PDP raises `404 Not Found` (identical shape to nonexistent project ID).
3. **Given** an `ORG_ADMIN` invoking an explicit override (`override=true`),
   **When** authorized,
   **Then** PDP requires an `audit_events` entry with `override_flag=True`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/security/test_route_auth_coverage.py`
- `uv run --directory apps/api lint-imports`
