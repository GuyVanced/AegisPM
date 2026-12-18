# 05 — RBAC, Authorization Policy & Authentication Design

> **Traces to:** `REQ-001`–`REQ-020`, `REQ-023`, `NFR-008`, `NFR-010`.
> **Core Security Invariant:** **Deny by default.** Absence of an explicit allow rule is ALWAYS a denial. Non-members requesting any project-scoped resource receive **`404 Not Found`** (identical response shape to nonexistent IDs) to prevent project existence or key enumeration (`REQ-012`).

---

## 1. Dual-Layer Role Taxonomy

Every user holds **exactly one Global Role** and **zero or more Project Roles** (one per project via `project_memberships`).

### 1.1 Global Roles (`users.global_role`)
| Global Role | Purpose | Default Access to Projects |
|---|---|---|
| `ORG_ADMIN` | System administration, user lifecycle, org settings, diagnostics, project recovery. | **No silent bypass for day-to-day edits.** Sees project registry metadata (name/key/status/lead) in Admin Console to manage membership/recovery; can view/administer a project via explicit audited override (`override=true` logged in `audit_events`, `REQ-018`) or by holding a project membership. |
| `ORG_AUDITOR` | Leadership / compliance read-only visibility across permitted portfolio & audit logs. | Read-only access to Org Audit Log and Portfolio Roll-up across projects where granted membership OR projects marked `auditor_visible=true` (opt-in per project; confidential NDA projects set `auditor_visible=false`). |
| `ORG_MEMBER` | Standard employee (devs, QA, designers, PMs, ops). | **Zero access** to any project unless explicitly listed in `project_memberships`. Can create new projects only if org setting `members_can_create_projects=true` (default `false`; `ORG_ADMIN` or designated creators create projects). |

### 1.2 Project-Scoped Roles (`project_memberships.role`)
| Project Role | Typical Personas | Scope Summary |
|---|---|---|
| `PROJECT_ADMIN` | Delivery Lead, Eng Manager, Project Owner | Full control of project settings, members, roles, Slack bindings, archival, soft-delete recovery. |
| `PROJECT_LEAD` | PM, Scrum Master, Tech Lead | Sprint lifecycle (create/start/complete/rollover), backlog prioritization, ticket editing, QA approval, report export, bulk operations. Cannot change Slack credentials or archive project. |
| `QA_REVIEWER` | QA / Test Engineer | All Contributor actions PLUS exclusive right (alongside `PROJECT_LEAD`/`PROJECT_ADMIN`) to approve `In Review`/`QA Ready` -> `Done` when project `qa_gate_enabled=true` (`REQ-014`), and reject back to `In Progress`. |
| `CONTRIBUTOR` | Developer, Designer, DevOps, Non-Dev Team Member | Create tickets/subtasks, edit tickets they created/are assigned to (or project tickets per field rules), move own/open tickets through working states, comment, upload attachments, watch. |
| `VIEWER` | Client Account Manager, Stakeholder, Executive | Strict read-only access to project boards, tickets, comments, attachments, and reports. Cannot mutate any entity or post comments (optional `VIEWER_COMMENTER` not needed in MVP; keep Viewer pure read-only). |

---

## 2. Full Permission Matrix (Role x Resource x Action)

Legend: `A` = Allow | `O` = Own-only (creator or assignee) | `OV` = Audited Override (`override=true`) | `D` = Deny (`403` for project members, `404` for non-members).

### 2.1 Global / Org-Level Permissions
| Resource : Action | `ORG_ADMIN` | `ORG_AUDITOR` | `ORG_MEMBER` |
|---|---|---|---|
| `org.settings:read` / `:write` | `A` / `A` | `A` / `D` | `D` / `D` |
| `users:list_directory` (basic name/email for mentions in shared projects) | `A` | `A` | Project-mates only |
| `users:create` / `:deactivate` / `:reset_password` | `A` | `D` | `D` |
| `users:revoke_any_session` | `A` | `D` | `O` (own sessions) |
| `projects:create` | `A` | `D` | `D` (configurable) |
| `projects:list_all_registry` (Admin Console) | `A` | `A` (non-NDA) | `D` (member projects only) |
| `audit_log:read` / `:export` | `A` / `A` | `A` / `A` | `D` / `D` |
| `diagnostics:read` / `slack_global:manage` | `A` / `A` | `A` / `D` | `D` / `D` |

### 2.2 Project-Scoped Permissions
*(Non-members receive `404 Not Found` on every row below unless `ORG_ADMIN` invokes explicit audited override where marked `OV`.)*

| Resource : Action | `PROJECT_ADMIN` | `PROJECT_LEAD` | `QA_REVIEWER` | `CONTRIBUTOR` | `VIEWER` | Non-Member |
|---|---|---|---|---|---|---|
| `project:read` (overview, board, search) | `A` | `A` | `A` | `A` | `A` | `D (404)` / `OV` |
| `project:update_settings` (workflow toggles, labels) | `A` | `A` (labels only) | `D` | `D` | `D` | `D (404)` |
| `project:archive` / `:unarchive` | `A` / `ORG_ADMIN` | `D` | `D` | `D` | `D` | `D (404)` |
| `membership:list` | `A` | `A` | `A` | `A` | `A` | `D (404)` |
| `membership:add` / `:update_role` / `:remove` | `A` | `D` | `D` | `D` | `D` | `D (404)` / `OV` |
| `slack_binding:read` (masked status) | `A` | `A` | `D` | `D` | `D` | `D (404)` |
| `slack_binding:configure` / `:test` / `:replay_dlq` | `A` | `D` (rules only) | `D` | `D` | `D` | `D (404)` / `OV` |
| `sprint:read` | `A` | `A` | `A` | `A` | `A` | `D (404)` |
| `sprint:create` / `:edit` / `:start` / `:complete` | `A` | `A` | `D` | `D` | `D` | `D (404)` |
| `ticket:create` | `A` | `A` | `A` | `A` | `D` | `D (404)` |
| `ticket:read` / `ticket:watch` | `A` | `A` | `A` | `A` | `A` (read only) | `D (404)` |
| `ticket:edit_core` (title, desc, priority, labels, due) | `A` | `A` | `A` | `A` | `D` | `D (404)` |
| `ticket:assign_any` | `A` | `A` | `A` | `A` (self/unassigned) | `D` | `D (404)` |
| `ticket:change_sprint` (active sprint scope) | `A` | `A` | `D` | `D` (planned only) | `D` | `D (404)` |
| `ticket:reorder_rank` | `A` | `A` | `A` | `A` | `D` | `D (404)` |
| `ticket:transition_work` (`Todo <-> In Progress <-> Blocked -> In Review`) | `A` | `A` | `A` | `A` | `D` | `D (404)` |
| `ticket:transition_qa_approve` (`In Review`/`QA Ready` -> `Done` when `qa_gate=true`) | `A` | `A` | `A` | `D` | `D` | `D (404)` |
| `ticket:transition_cancel` / `:reopen` | `A` | `A` | `A` (reopen only) | `O` (cancel own unstarted) | `D` | `D (404)` |
| `ticket:soft_delete` / `:restore` | `A` | `A` (delete only) | `D` | `D` | `D` | `D (404)` |
| `ticket:bulk_mutate` | `A` | `A` | `D` | `D` | `D` | `D (404)` |
| `comment:create` | `A` | `A` | `A` | `A` | `D` | `D (404)` |
| `comment:edit` / `:soft_delete` | `A` | `A` (delete) / `O` (edit) | `O` | `O` | `D` | `D (404)` |
| `attachment:upload` / `:delete` | `A` / `A` | `A` / `A` | `A` / `O` | `A` / `O` | `D` / `D` | `D (404)` |
| `reports:read` / `:export_csv` | `A` | `A` | `A` | `A` | `A` | `D (404)` |
| `import:execute` | `A` | `A` | `D` | `D` | `D` | `D (404)` |

---

## 3. Field-Level, State-Level & Edge-Case Rules

1. **Archived Project Freeze (`REQ-024`):** When `project.status == 'ARCHIVED'`, the PDP denies **all** mutating actions across every role (except `ORG_ADMIN` calling `project:unarchive`), returning `409 Conflict` (`error_code: "PROJECT_ARCHIVED"`).
2. **Active Sprint Scope Protection (`REQ-050`):** `CONTRIBUTOR` may assign backlog tickets into a `PLANNED` sprint if permitted, or move tickets within the active board, but **cannot** add/remove tickets to/from an `ACTIVE` sprint — only `PROJECT_LEAD` and `PROJECT_ADMIN` may alter active sprint scope.
3. **QA Gate Enforcement (`REQ-014`):** When `project.qa_gate_enabled == true`, transitions into `DONE` require `role IN ('QA_REVIEWER', 'PROJECT_LEAD', 'PROJECT_ADMIN')`. When `false` (e.g., Design or Ops templates), `CONTRIBUTOR` may transition to `DONE`.
4. **Field-Level Guard on Assignment:** A `CONTRIBUTOR` may assign an unassigned ticket to themselves or reassign their own ticket to a teammate, but cannot reassign tickets owned by another contributor unless holding `PROJECT_LEAD`+ (prevents silent work-dumping).
5. **Audit Trail for Every Permission Change (`REQ-016`):** Any change to `users.global_role`, `project_memberships.role`, `project_memberships` insert/delete, or `ORG_ADMIN` override writes an immutable `audit_events` row containing `actor_id`, `target_user_id`, `before_role`, `after_role`, and `reason`.

---

## 4. Server-Side PDP Architecture & UI Permission Reflection

### 4.1 Centralized Policy Decision Point (`apps/api/src/aegispm/rbac/pdp.py`)
* **Single Entry Point:** `await pdp.authorize(actor, action, resource_ctx)` is invoked via FastAPI dependencies on every route and service boundary.
* **Static Route Introspection Gate (`NFR-010`):** A mandatory pytest (`tests/security/test_route_auth_coverage.py`) inspects `app.routes` and **fails CI** if any route (other than an explicit allowlist: `/healthz`, `/readyz`, `/api/v1/auth/login`, `/api/v1/auth/csrf`, `/api/v1/setup/status`) lacks an injected `AuthenticatedActor` + `PolicyCheck` dependency.
* **404 vs. 403 Policy:**
  * Unauthenticated -> `401 Unauthorized`
  * Authenticated, NOT a member of `resource.project_id` -> **`404 Not Found`** (never `403`, preventing enumeration)
  * Authenticated member lacking action permission -> **`403 Forbidden`** with RFC 9457 Problem Details explaining the required role/guard.

### 4.2 UI Reflection Without Client Trust (`REQ-015`)
* Every project and ticket detail API response embeds a computed `_permissions` block evaluated by the exact same server PDP:
  ```json
  "_permissions": {
    "can_edit": true,
    "can_delete": false,
    "can_change_active_sprint": false,
    "allowed_transitions": ["IN_PROGRESS", "BLOCKED", "IN_REVIEW"]
  }
  ```
* Frontend disables or hides forbidden buttons strictly using `_permissions`, while showing a clear tooltip ("Requires QA Reviewer or Project Lead") when disabled. Client-side checks are strictly ergonomic; server PDP enforces all rules regardless of UI manipulation.

---

## 5. Automated RBAC Matrix Testing (`REQ-019`)

The RBAC test suite (`tests/security/test_rbac_matrix.py`) is **data-driven from a declarative policy truth table** (`apps/api/src/aegispm/rbac/policy_matrix.py`):

1. **Exhaustive Cartesian Test:** Iterates over every `(Role [6 project + 3 global + anonymous] x Endpoint/Action [35+ operations])` combination (~300+ parameterized cases) against a real PostgreSQL test database seeded with two isolated projects (`PROJ_A`, `PROJ_B`).
2. **Leakage Assertions:** For every `Non-Member` case targeting `PROJ_B` (GET ticket, PATCH ticket, GET search `?q=secret_proj_b_token`, GET comments, GET attachment download, POST ticket link to `PROJ_B`, GET SSE stream for `PROJ_B`), asserts:
   * HTTP status is `404` (or empty result array for search/lists with `total == 0`)
   * Response body contains zero substrings of `PROJ_B`'s key, title, or member names.
3. **Invariant Tests:** Verifies last `PROJECT_ADMIN` cannot be demoted/removed; deactivated user's existing cookie and PAT immediately fail with `401` on next request; archived project rejects all mutations with `409`.

---

## 6. Authentication, Sessions & Secrets Architecture

### 6.1 AuthProvider Abstraction (`ASM-006`, `REQ-001`, `REQ-009`)
```python
class AuthProvider(Protocol):
    async def authenticate(self, credentials: Credentials) -> AuthResult: ...
    async def refresh_identity(self, external_id: str) -> ExternalProfile | None: ...
```
* **MVP Active Provider:** `LocalPasswordAuthProvider` using `argon2-cffi` (**Argon2id**: `memory_cost=19456` KiB, `time_cost=2`, `parallelism=1` — meets OWASP Password Storage Cheat Sheet recommendations [`FACT`: OWASP Password Storage Cheat Sheet]).
* **v1 Provider Slot:** `OidcAuthProvider` (Authlib PKCE flow for Google Workspace / Microsoft Entra ID / Keycloak) drops in behind the same `user_identities(user_id, provider, external_subject)` table already created in Migration `0001`.

### 6.2 Password, Lockout & Session Policy (`REQ-002`, `ASM-021`)
* **Password Rules:** Minimum 12 characters, max 128 characters, no arbitrary composition gymnastics; rejects top 10k common passwords (bundled offline wordlist in `apps/api/data/common_passwords.txt`) and email/name substrings (NIST SP 800-63B aligned [`FACT`]).
* **Lockout:** 5 consecutive failed logins -> 15-minute account lock (`locked_until`), plus per-IP rate limit (20 login attempts / 15 min) via in-process token bucket / Postgres counter. Lockout events logged in `audit_events`.
* **Session Cookies:** Opaque 32-byte cryptographically random token (`secrets.token_urlsafe(32)`), SHA-256 hashed in `user_sessions.token_hash`. Cookie flags: `HttpOnly`, `Secure`, `SameSite=Lax`, `Path=/`, prefix `__Host-aegis_session` when HTTPS active.
* **CSRF Protection:** Double-submit / synchronizer CSRF token bound to session (`X-CSRF-Token` header required on all cookie-authenticated non-GET/HEAD/OPTIONS requests; PAT Bearer requests exempt from CSRF since browsers do not auto-attach `Authorization` headers).
* **MFA (v1, `REQ-007`):** RFC 6238 TOTP secrets encrypted at rest with `APP_ENCRYPTION_KEY`, plus 8 single-use hashed recovery codes.

### 6.3 Non-Interactive Initial Admin & Secrets Bootstrap (`REQ-003`, `16-setup-runbook.md`)
* **Zero manual web clicking for setup agent:** Running:
  ```bash
  uv run aegis-cli bootstrap-admin \
    --email "${INITIAL_ADMIN_EMAIL}" \
    --name "${INITIAL_ADMIN_NAME}" \
    --password-env INITIAL_ADMIN_PASSWORD
  ```
  is idempotent: creates the org, seeds default roles, creates the `ORG_ADMIN` user if missing, and exits `0` without printing the password to stdout.
* **Secrets Handling:** All sensitive secrets (`APP_ENCRYPTION_KEY`, `SESSION_SECRET`, `DB_PASSWORD`, `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN`) live in `.env.secrets` (mode `0600`, `.gitignore`d) or Docker secrets mount; database-stored integration tokens use **Fernet / AES-256-GCM** envelope encryption keyed by `APP_ENCRYPTION_KEY` with key-version prefix (`v1:...`) supporting zero-downtime key rotation (`11-security.md`).
