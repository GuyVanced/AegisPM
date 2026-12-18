# TASK-006: Admin User Provisioning, One-Time Reset Tokens & Deactivation Flow

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-004, REQ-005, REQ-016
- **Owner Role(s):** Backend Agent, Security Reviewer Agent
- **Protected Paths Touched:** Yes (`apps/api/src/aegispm/identity/**`) -> Security Reviewer REQUIRED
- **Dependencies:** TASK-004

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/identity/service.py`
  - `apps/api/src/aegispm/identity/router.py`
  - `apps/api/src/aegispm/audit/service.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `04_3_3_soft_delete_vs_hard_delete_policy`: `docs/blueprint/04-domain-and-data.md` (`L104-L113`)
  - `02_5_gap_analysis`: `docs/blueprint/02-requirements.md` (`L240-L246`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/identity/admin_router.py` (`GET/POST /api/v1/admin/users`, `POST .../reset-link`, `POST .../deactivate`, `POST .../reactivate`)
- `apps/api/src/aegispm/identity/service.py` (one-time SHA-256 setup/reset token issuance & redemption, atomic deactivation revoking all sessions + PATs)
- `apps/api/tests/security/test_user_lifecycle.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** an `ORG_ADMIN` creates a user or requests a password reset link,
   **When** `POST /api/v1/admin/users` or `POST /api/v1/admin/users/{id}/reset-link` executes,
   **Then** a single-use expiring token URL is returned once (SHA-256 stored in `one_time_tokens`), and redeeming it sets password + rotates sessions.
2. **Given** an active user holding browser sessions and PATs,
   **When** `ORG_ADMIN` calls `POST /api/v1/admin/users/{id}/deactivate`,
   **Then** user status becomes `DEACTIVATED` (never deleted), all `user_sessions` and `api_tokens` are revoked immediately (`401` on next request), and an `audit_events` row is written.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/security/test_user_lifecycle.py`
- `uv run --directory apps/api pytest tests/security/test_route_auth_coverage.py`
