# 11 — Security Architecture, Threat Model & Abuse Cases

> **Traces to:** `REQ-001`–`REQ-019`, `REQ-037`, `REQ-075`, `NFR-006`, `NFR-008`–`NFR-010`, `NFR-013`, `ASM-009`, `ASM-019`.
> **Security Baseline:** OWASP ASVS v4.0.3 Level 2 tailored for an internal LAN web application handling NDA-sensitive client/company project data [`FACT`: OWASP ASVS 4.0.3].

---

## 1. Trust Boundaries & STRIDE Threat Model

### Trust Boundaries
* **TB-1 (Office LAN <-> Caddy TLS Proxy):** Untrusted workstation browsers, potentially compromised employee laptop on LAN/VPN.
* **TB-2 (Caddy <-> FastAPI / Worker):** Internal Docker bridge network; Caddy strips spoofed `X-Forwarded-*` headers and sets authoritative client IP.
* **TB-3 (App <-> PostgreSQL / Local Disk):** App connects as least-privilege DB role (`aegis_app`: no `SUPERUSER`, no `DROP TABLE`, `audit_events` `UPDATE`/`DELETE` blocked by trigger).
* **TB-4 (Worker <-> Slack API over Internet):** Outbound TLS 1.3 only; Slack API responses treated as untrusted external input.

### STRIDE Analysis & Concrete Mitigations

| Category | Specific Threat Scenario | Concrete Control Implemented | Verification Test |
|---|---|---|---|
| **S — Spoofing** | Credential stuffing or password guessing on LAN; stolen session cookie or leaked PAT. | Argon2id (`m=19456, t=2, p=1`), 12+ char NIST policy + common-password denylist, 5-fail lockout + IP rate limit, `HttpOnly`/`Secure`/`SameSite=Lax` cookies, SHA-256 hashed PATs with expiry & instant revocation (`05-rbac-and-auth.md`). | `tests/security/test_auth_controls.py` |
| **T — Tampering** | Client modifies ticket status/project_id in JSON payload, replays stale write, or alters audit trail. | Server-side FSM + PDP on every write; `If-Match` version locking (`409`); CSRF token on cookie mutations; Postgres `BEFORE UPDATE OR DELETE` trigger blocking mutations on `audit_events` (`NFR-013`). | `tests/security/test_audit_immutability.py`, `test_fsm_guards.py` |
| **R — Repudiation** | Disgruntled employee or admin deletes tickets, changes permissions, or rebinds Slack channels and denies doing it. | Every auth event, RBAC change, Slack bind edit, sprint close, ticket delete, and `ORG_ADMIN` override records immutable `audit_events` with `actor_id`, `actor_ip`, `request_id`, and `before/after` JSON diff. | `tests/security/test_audit_coverage.py` |
| **I — Information Disclosure** | Non-member guesses `NDA-1` key, uses global search/autocomplete to discover secret projects, or Slack posts Project A ticket to Project B's channel. | Strict `404` on non-member access; mandatory `INNER JOIN project_memberships` on search, `@mention`, and ticket-link queries; DB unique channel index + private-channel enforcement + pre-send router isolation guard (`05`, `08`). | `tests/security/test_rbac_matrix.py`, `tests/slack/test_isolation.py` |
| **D — Denial of Service** | Employee uploads 5 GB file, submits giant regex/FTS query, or scripts 10k API calls/min exhausting single-host CPU/disk. | Caddy `request_body { max_size 26MB }`; app enforces 25 MB/file & 100 MB/ticket cap; Postgres `statement_timeout = 5000ms`; sliding-window API rate limits; transactional outbox isolates Slack slowdowns (`NFR-007`). | `tests/security/test_upload_limits.py`, `test_rate_limits.py` |
| **E — Elevation of Privilege** | `CONTRIBUTOR` approves own QA-gated ticket, `PROJECT_LEAD` promotes self to `PROJECT_ADMIN`, or user exploits stored XSS via Markdown/SVG upload to hijack `ORG_ADMIN` session. | Strict server PDP matrix; Markdown rendered via sanitized allowlist (no raw HTML, `javascript:` URLs stripped); strict CSP (`script-src 'self'`); attachments served with `Content-Disposition: attachment` & `X-Content-Type-Options: nosniff`. | `tests/security/test_xss_and_headers.py`, `test_rbac_matrix.py` |

---

## 2. OWASP ASVS Level 2 Control Mapping

| ASVS Area | Concrete `AegisPM` Implementation |
|---|---|
| **V2 Authentication** | Argon2id hashing (`argon2-cffi`); 12-char min password + top-10k breach/common denylist; progressive lockout; anti-enumeration generic login error (`"Invalid email or password"`); optional TOTP MFA (v1). |
| **V3 Session Management** | >=256-bit opaque session IDs stored SHA-256 hashed in DB; session ID rotated on login/password change; 12h idle / 14d absolute expiry; max 10 active sessions; instant full revocation on logout/deactivation. |
| **V4 Access Control** | Centralized PDP; static route introspection test (`NFR-010`) ensuring zero unprotected endpoints; deny-by-default; 404 isolation; automated 300+ cell matrix test. |
| **V5 Validation & Sanitization** | Pydantic v2 strict schemas (`extra="forbid"` on write DTOs); SQLAlchemy parameterized queries only (zero string-interpolated SQL); safe Markdown rendering (`remark` + `rehype-sanitize` strict GitHub schema, no `dangerouslySetInnerHTML`); CSV formula injection escaping (`REQ-075`). |
| **V6 Stored Cryptography** | `APP_ENCRYPTION_KEY` (256-bit random key) encrypts stored Slack tokens and v1 MFA secrets via AES-256-GCM / Fernet with key-version prefix (`v1:`) and CLI rotation command (`aegis-cli rotate-keys`). |
| **V7 Error Handling & Logging** | RFC 9457 Problem Details responses with zero internal stack traces in prod; `structlog` secret scrubber; immutable audit log. |
| **V12 Files & Resources** | Magic-byte MIME verification (`python-magic` / `filetype`), strict allowlist, SHA-256 content-addressed paths outside webroot (zero path traversal via user filename), forced `Content-Disposition: attachment`, separate safe raster preview handling. |
| **V14 Configuration & Headers** | Caddy enforces TLS 1.2/1.3, `Strict-Transport-Security`, `Content-Security-Policy: default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`. |

---

## 3. Secrets Lifecycle & Key Rotation

1. **No Secrets in Git:** `.env.secrets`, `*.pem`, `*.key`, and `infra/certs/ca.key` are `.gitignore`d and blocked by `gitleaks` in local pre-commit/pre-push hooks and CI.
2. **Bootstrap Generation:** `scripts/bootstrap` generates fresh cryptographically random `DB_PASSWORD`, `SESSION_SECRET`, and `APP_ENCRYPTION_KEY` into `.env.secrets` (file permissions `0600` on Linux / user-only ACL on Windows) on first run and never overwrites existing keys on re-run (idempotent).
3. **Key Rotation:** `aegis-cli rotate-keys --old-key-env OLD_KEY --new-key-env NEW_KEY` re-encrypts all `v1:` ciphertext rows in `project_slack_bindings` and `org_integrations` inside a single transaction, writing an `audit_events` entry.

---

## 4. File Upload Security Architecture (`REQ-037`, `ASM-019`)

* **Allowlisted Extensions & Magic Bytes (BOTH must match):**
  * Images: `.png`, `.jpg`, `.jpeg`, `.webp`, `.gif` (inline thumbnail allowed ONLY for raster types after magic-byte check; **`.svg` is strictly disallowed from inline rendering** and treated as forced download or blocked to eliminate SVG script XSS).
  * Documents: `.pdf`, `.docx`, `.xlsx`, `.pptx`, `.txt`, `.md`, `.csv`, `.json`, `.log`, `.zip`.
  * **Explicitly Blocked:** `.html`, `.htm`, `.js`, `.mjs`, `.exe`, `.dll`, `.msi`, `.sh`, `.bat`, `.cmd`, `.ps1`, `.php`, `.py`, `.jar`.
* **Storage Safety:** Original filename is sanitized (stripped of control chars and path separators) and stored ONLY in DB metadata (`attachments.original_filename`). On disk, the file is saved strictly at `/var/lib/aegispm/blobs/<sha256[0:2]>/<sha256[2:4]>/<sha256>` with non-executable permissions (`0640`).
* **Authenticated Download:** Every download goes through `GET /api/v1/attachments/{id}/download`, which executes full PDP `project:read` authorization before streaming via `X-Accel-Redirect`/async file stream with `Content-Disposition: attachment; filename="..."` and `X-Content-Type-Options: nosniff`.
* **Optional Antivirus Hook (v1):** `BlobStore.put()` supports an optional `CLAMAV_ENABLED=true` sidecar socket scan without code changes.

---

## 5. Role-Specific Abuse Cases & Defenses

| Actor / Role | Abuse Case Attempted | System Defense & Outcome |
|---|---|---|
| **Unauthenticated LAN User** | Probes `/api/v1/projects/NDA/tickets/NDA-1`, scrapes `/metrics`, or brute-forces `admin@office.local`. | `401` on API; `/metrics` blocked by Caddy on LAN port; 5-fail lockout + IP rate limit + audit alert. |
| **Non-Member (`ORG_MEMBER`)** | Searches `"acquisition"`, links their ticket to `NDA-12`, opens SSE stream `/projects/<nda-uuid>/events`, or guesses attachment UUID. | Search excludes non-member projects (`total: 0`); link/ticket/SSE/attachment all return identical `404 Not Found`. |
| **`VIEWER`** | Sends direct `PATCH /tickets/{id}` or `POST /comments` via `curl` bypassing disabled UI buttons. | Server PDP rejects with `403 Forbidden`; zero mutation persisted. |
| **`CONTRIBUTOR`** | Calls `POST /tickets/{id}/transition` (`IN_PROGRESS -> DONE`) on a QA-gated project, or drags another dev's ticket into an Active sprint. | Server FSM + PDP rejects with `403 Forbidden` (`QA_GATE_REQUIRED` / `ACTIVE_SPRINT_SCOPE_RESTRICTED`). |
| **`QA_REVIEWER`** | Attempts to edit Slack channel bindings or bulk-delete backlog tickets. | PDP rejects with `403 Forbidden`. |
| **`PROJECT_LEAD`** | Attempts to bind Project A to Project B's private Slack channel ID, or demote the `PROJECT_ADMIN`. | `membership:update_role` -> `403`; `slack_binding:configure` -> `403` (and even for `PROJECT_ADMIN`, DB unique channel constraint returns `409 CHANNEL_ALREADY_BOUND`). |
| **`PROJECT_ADMIN`** | Attempts to remove themselves as the sole Project Admin, or hard-delete a project containing 200 tickets. | Invariant guard returns `409 LAST_PROJECT_ADMIN` / `409 PROJECT_NOT_EMPTY` (only archival allowed). |
| **`ORG_ADMIN` (Insider Risk)** | Secretly reads an NDA project, deletes incriminating audit logs, or exfiltrates raw Slack tokens. | Accessing non-member NDA project requires explicit override logged permanently (`override=true`); DB trigger blocks `DELETE/UPDATE` on `audit_events`; API never returns decrypted Slack tokens. |
| **Deactivated Former Employee** | Reuses cached browser session cookie or Personal Access Token 10 seconds after HR/Admin deactivation. | Deactivation atomically revokes all `user_sessions` and `api_tokens` and pushes SSE disconnect; next request immediately fails with `401 Unauthorized`. |
