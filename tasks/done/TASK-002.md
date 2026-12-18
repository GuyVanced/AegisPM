# TASK-002: Local Argon2id Auth, Session Cookies, CSRF & Brute-Force Lockout

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-001, REQ-002, NFR-008
- **Owner Role(s):** Backend Agent, Security Reviewer Agent
- **Protected Paths Touched:** Yes (`apps/api/src/aegispm/identity/**`) -> Security Reviewer REQUIRED
- **Dependencies:** TASK-001

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/identity/service.py`
  - `apps/api/src/aegispm/identity/models.py`
  - `apps/api/src/aegispm/audit/service.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `05_6_authentication_sessions_secrets_architecture`: `docs/blueprint/05-rbac-and-auth.md` (`L125-L152`)
  - `11_2_owasp_asvs_level_2_control_mapping`: `docs/blueprint/11-security.md` (`L29-L41`)

## Scope (Exact Files Expected)
- `apps/api/data/common_passwords.txt` (offline top-10k password denylist)
- `apps/api/src/aegispm/identity/auth_provider.py` (`AuthProvider` protocol + `LocalPasswordAuthProvider`)
- `apps/api/src/aegispm/identity/router.py` (`POST /api/v1/auth/login`, `/logout`, `GET /csrf`, `GET /me`)
- `apps/api/src/aegispm/identity/service.py` (password policy, session rotation, 5-fail 15m lockout, 10-session cap)
- `apps/api/src/aegispm/main.py` (mount auth router)
- `apps/api/tests/security/test_auth_controls.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** a valid active user,
   **When** `POST /api/v1/auth/login` succeeds,
   **Then** server sets `HttpOnly`, `SameSite=Lax` session cookie (`__Host-aegis_session` on HTTPS), binds CSRF token, and writes an `audit_events` row.
2. **Given** 5 consecutive failed logins for an account,
   **When** a 6th login attempt arrives within 15 minutes (even with the correct password),
   **Then** server rejects with `429` / lockout error, logs `auth.account_locked`, and never reveals whether email exists on invalid credentials.
3. **Given** a cookie-authenticated `POST` without `X-CSRF-Token`,
   **When** sent to any mutating route,
   **Then** server rejects with `403 Forbidden`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/security/test_auth_controls.py`
- `uv run --directory apps/api mypy --strict src tests`
