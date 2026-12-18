# Milestone 1 Brief — Identity, RBAC PDP, Projects & Audit Spine

- **Milestone ID:** `M1`
- **Status:** `PLANNED (Unlocks upon Gate HG-002 Approval)`
- **Forbidden Horizon (DO NOT implement or add schema for):** `M2`, `M3`, `M4`, `M5`, `v1`, `Later` (no `tickets`, `comments`, `attachments`, `sprints`, `notification_outbox`, `project_slack_bindings`, `reports`, `imports`, TOTP MFA, OIDC, or custom fields in M1).

## 1. Requirements Covered in M1
- **Identity & Auth:** `REQ-001` (Argon2id login + HttpOnly/Secure/SameSite=Lax session cookie), `REQ-002` (rate limit + 5-fail 15m lockout), `REQ-003` (CLI bootstrap), `REQ-004` (admin user provisioning & one-time setup/reset tokens), `REQ-005` (user deactivation revokes sessions/PATs), `REQ-006` (profile preferences), `REQ-008` (PATs), `REQ-010` (active session manager), `NFR-008`.
- **RBAC & Audit:** `REQ-011` (dual-layer roles), `REQ-012` (`404` non-member project invisibility), `REQ-013` (centralized PDP), `REQ-014` (state/field guards), `REQ-015` (`_permissions` UI flags), `REQ-016` (append-only `audit_events` for auth/RBAC/project changes), `REQ-017` (Audit Log viewer + CSV/JSON export), `REQ-018` (`ORG_ADMIN` explicit `override=true`), `REQ-019` (automated 300+ cell RBAC matrix suite), `NFR-010` (static route-auth coverage gate).
- **Projects, Templates & Admin:** `REQ-021` (project CRUD + immutable key), `REQ-022` (4 built-in templates: Scrum, Kanban, Design Review, General Ops), `REQ-023` (membership CRUD + last `PROJECT_ADMIN` invariant), `REQ-024` (project archival freeze + `ORG_ADMIN` unarchive), `REQ-025` (Project Overview stub), `REQ-026` (project settings: sprints/QA toggles, labels), `REQ-029` (seeded `DEMO` + `CORE`/`DES`/`OPS` projects), `REQ-030` (forbid UI delete if tickets exist), `REQ-078` (Admin Console), `REQ-082` (web `/setup` first-run wizard), `REQ-085` (feature flags registry).

## 2. Database Tables Added in M1 (Alembic `0002_m1_identity_rbac_projects.py`)
- `user_sessions`, `api_tokens`, `one_time_tokens` (owning module: `identity`)
- `projects`, `labels` (owning module: `projects`)
- `project_memberships` (owning module: `rbac`)
- `workflow_configs`, `workflow_statuses`, `workflow_transitions` (owning module: `workflows`)
- `feature_flags` (owning module: `shared` / `projects`)

## 3. Core API & UI Surface
- Auth & Sessions: `/api/v1/auth/{login,logout,csrf,me,sessions}`, `/api/v1/tokens` (PATs), `/api/v1/setup/{status,initialize}`.
- Admin & Users: `/api/v1/admin/users`, `/api/v1/admin/audit-events`, `/api/v1/admin/feature-flags`, `/api/v1/users/me/preferences`.
- Projects & RBAC: `/api/v1/projects`, `/api/v1/projects/{key}/{overview,settings,archive,unarchive,members,labels}`.
- UI Routes: `/setup`, `/login`, Persistent Left Rail shell, `/settings/profile`, `/p/:key/overview`, `/p/:key/settings/{general|members}`, `/admin/{users|projects|audit}`.

## 4. Exit Criteria & Verification Commands
- `uv run --directory apps/api pytest tests/security/test_rbac_matrix.py tests/security/test_route_auth_coverage.py` passes (300+ cells green, zero 404 leaks).
- `alembic upgrade head -> downgrade -1 -> upgrade head -> alembic check` exits `0`.
- `pwsh -NoProfile -File .\scripts\ci.ps1` (or `./scripts/ci.sh`) exits `0` across all stages.
- `uv run --directory apps/api python ../../scripts/check_traceability.py --milestone M1` exits `0`.
