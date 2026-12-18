# TASK-003: Active Session Manager & Personal Access Tokens (PATs)

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-008, REQ-010, NFR-008
- **Owner Role(s):** Backend Agent, Security Reviewer Agent
- **Protected Paths Touched:** Yes (`apps/api/src/aegispm/identity/**`) -> Security Reviewer REQUIRED
- **Dependencies:** TASK-002

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/identity/router.py`
  - `apps/api/src/aegispm/identity/models.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `04_2_core_entities_ownership_invariants`: `docs/blueprint/04-domain-and-data.md` (`L65-L66`)
  - `05_6_2_password_lockout_session_policy_req_002_asm_02`: `docs/blueprint/05-rbac-and-auth.md` (`L136-L141`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/identity/service.py` (session listing/revocation; PAT creation with SHA-256 hash & single-display plaintext)
- `apps/api/src/aegispm/identity/router.py` (`GET/DELETE /api/v1/auth/sessions/{id}`, `GET/POST/DELETE /api/v1/tokens`)
- `apps/api/tests/security/test_sessions_and_pats.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** an authenticated user creating a PAT with scopes and expiry,
   **When** `POST /api/v1/tokens` succeeds,
   **Then** plaintext `aegis_pat_...` is returned once, only its SHA-256 hash is persisted, and `Authorization: Bearer <pat>` authenticates without CSRF.
2. **Given** a revoked session or revoked/expired PAT,
   **When** used on `/api/v1/auth/me`,
   **Then** server returns `401 Unauthorized` immediately.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/security/test_sessions_and_pats.py`
- `uv run --directory apps/api mypy --strict src tests`
