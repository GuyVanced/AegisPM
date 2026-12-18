# 01 — Assumptions Register, Open Questions & Agent Capabilities

> **Governance Rule:** Every Phase 0 question left unanswered by the human is logged below as an `ASSUMPTION` (`ASM-001`–`ASM-015`). Additional engineering defaults are logged as `ASM-016`–`ASM-025`. Agents MUST NOT pause to ask questions already resolved here. If a real-world check contradicts an assumption during setup or implementation, the agent follows the Blocker Protocol (`12-agentic-harness.md`) and updates this register via PR.

---

## 1. Phase 0 Defaults Register (`ASM-001`–`ASM-015`)

| ID | Category | Logged Assumption (Active Default) | Impact If Overridden | Revisit Trigger |
|---|---|---|---|---|
| `ASM-001` | Build vs. Adopt & Maintenance | Open to honest build-vs-adopt evaluation; custom build chosen only if self-hosted tools fail strict per-project Slack isolation, RBAC, or UX speed. Post-MVP maintenance budget: 1–2 internal devs at 2–4 hrs/week assisted by Antigravity harness. | If maintenance capacity is 0 hrs/week, adopt YouTrack (paid) or Plane Enterprise instead (`ADR-001`). | Maintainer change or hours drop to 0. |
| `ASM-002` | Past Adoption Failures | Prior tools failed due to Jira-like form/config friction and noisy, unisolated Slack alerts that caused users to mute the bot and revert to Slack DMs and spreadsheets. | Changes UX prioritization and notification defaults. | Pilot employee interviews (`13-roadmap-and-uat.md`). |
| `ASM-003` | Team Size & Volume | 30–50 employees today, growing to 100 in 24 months; 10–25 concurrent active projects; 500–1,500 tickets/month; attachments under 25 MB each (~50 GB/year). | >250 users or >500 GB/year attachments triggers S3/MinIO object storage and Redis cache (`ADR-005`, `ADR-006`). | Active users exceed 120 or DB disk exceeds 60%. |
| `ASM-004` | Roles & Non-Dev Projects | Used daily by Engineering (BE/FE/AI/DevOps), QA, UI/UX Design, PM/Scrum Masters, Leadership, plus 1–2 non-dev digital teams (Design Delivery, Client/IT Ops) using Kanban + approval states. | Adding legal/HR/finance workflows would require extra PII/encryption controls. | New non-digital department onboarding. |
| `ASM-005` | Hosting & Network | Single office Linux server/VM (Ubuntu 24.04 LTS, 4–8 vCPU, 16 GB RAM, 250 GB SSD), accessible only on office LAN/VPN (zero inbound public ports), **outbound HTTPS (443) allowed**. | Air-gapped server makes Slack Socket Mode impossible; requires local-only mode or DMZ egress proxy. | Corporate firewall blocks `wss://*.slack.com`. |
| `ASM-006` | Identity & Auth | Local email + password accounts for MVP (Argon2id, lockout, optional TOTP MFA), behind an `AuthProvider` interface ready for Google Workspace / Entra ID OIDC in v1. | Requiring SSO on Day 1 moves OIDC from v1 into Milestone 1 (+3 days, requires IdP client secret at `HG-003`). | Company mandates SSO before pilot. |
| `ASM-007` | Slack Plan & Admin | Slack Pro (or Free within 10-app limit); Workspace Admin available at Gate `HG-003` to approve agent-prepared app manifest and supply tokens; **private per-project channels** preferred. | Free plan at 10-app ceiling requires removing an unused app before install. | Slack install returns app-limit error. |
| `ASM-008` | Data Migration | Clean launch for historical closed work; scripted CSV/JSON importer (run by agent) for active backlogs from spreadsheets, Jira CSV, or Trello JSON. No live two-way sync. | Requiring full historical Jira comment/attachment migration adds a dedicated ETL milestone. | Pilot team requires closed-ticket history. |
| `ASM-009` | Confidentiality & Retention | Strict project-scoped visibility (deny-by-default; non-members get 404/filtered results everywhere). Immutable audit logs retained 2+ years; automated daily encrypted backups retained 30 days. Internal NDA hygiene (no formal SOC 2/ISO audit yet). | Formal SOC 2/HIPAA adds KMS, tamper-evident WORM log shipping, and formal pentest. | Enterprise client mandates ISO 27001 evidence. |
| `ASM-010` | Tech Stack | Backend: Python 3.12+ (FastAPI, SQLAlchemy 2, Alembic, `uv`). Frontend: TypeScript + React 19 (Vite). Database: PostgreSQL 16 (storage, FTS, outbox/jobs, SSE). | Switching backend to Node/Go invalidates scaffold and `uv`/`pytest` harness specs. | Team cannot maintain Python backend. |
| `ASM-011` | Timeline & Rollout | 4–6 weeks to MVP pilot (1 software sprint team + 1 non-dev Kanban team), followed by 2 weeks UAT and hardening before office-wide rollout. | Compressing below 3 weeks requires cutting Reporting and CSV Importer from MVP. | Executive launch deadline shifts. |
| `ASM-012` | Agent Execution Host | Windows host with PowerShell 7+ (or WSL2), Docker Desktop + Compose v2 callable by agent, full workspace R/W, **no blanket admin/sudo assumed**. | No Docker available triggers `HG-001` or pure local-venv + native Postgres fallback (`16-setup-runbook.md`). | `scripts/doctor.ps1` / `doctor.sh` reports missing runtime. |
| `ASM-013` | Target Prod Reachability | Agent builds/verifies locally via Docker Compose; deploys to LAN Ubuntu server over SSH with dedicated deploy key supplied at `HG-005` (automatic fallback: self-contained release tarball + `deploy.sh`). | No SSH path switches deployment mode to tarball handoff at `HG-005`. | Network blocks port 22 from agent host. |
| `ASM-014` | Network, Git & CI | Outbound internet available during build/setup (pinned lockfiles + local caches); private GitHub repo + GitHub Actions **mirrored** by containerized `./scripts/ci.sh` and local Git pre-push hooks. | GitLab/Gitea swaps workflow file only; local `./scripts/ci.sh` remains identical. | Self-hosted Git selected at repo init. |
| `ASM-015` | Credentials & SMTP | Human supplies Slack tokens (`HG-003`), LAN IP/DNS (`HG-005`), and SSH deploy key (`HG-005`). **No SMTP server assumed for MVP** (in-app + Slack alerts; Mailpit in dev; admin-generated one-time password reset URLs in MVP). | If SMTP relay exists, set `SMTP_ENABLED=true` in `.env` to activate email fallback in v1. | IT provides internal SMTP relay. |

---

## 2. Engineering & Operational Assumptions (`ASM-016`–`ASM-025`)

| ID | Category | Logged Assumption | Rationale |
|---|---|---|---|
| `ASM-016` | Timezone & Locale | All timestamps stored in UTC (`TIMESTAMPTZ`); user profile stores IANA timezone (default `Asia/Kathmandu` or org-configured `ORG_DEFAULT_TIMEZONE` env var); UI renders in user's local timezone; English UI for MVP. | Prevents sprint boundary bugs and DST/offset mismatches across distributed/hybrid schedules. |
| `ASM-017` | Internal Domain | Production accessed via `https://pm.office.local` (configurable via `APP_BASE_URL`), with automatic fallback to `https://<LAN_IP>` using SAN certificate if internal DNS is unavailable. | Ensures Secure cookies (`Secure`, `HttpOnly`, `SameSite=Lax`) and Web Crypto APIs work cleanly on LAN. |
| `ASM-018` | Browser Support | Latest 2 stable versions of Chrome, Edge, Firefox, and Safari on desktop (>=1280px primary; 768px–1279px responsive tablet; mobile read/triage view). Zero IE11 support. | Covers 100% of modern office workstations while enabling modern CSS (`:has`, container queries, Tailwind v4). |
| `ASM-019` | Attachment Safety | Max single upload 25 MB, max 100 MB per ticket; allowlisted MIME types verified by magic bytes (images, PDF, Office docs, plain text/JSON/CSV/logs, ZIP); executables (`.exe`, `.sh`, `.bat`, `.ps1`, `.js`, `.html`, `.svg` served inline) blocked or forced to download with `Content-Disposition: attachment`. | Prevents stored XSS via SVG/HTML uploads and disk exhaustion on single-host storage. |
| `ASM-020` | Backup Storage | Automated daily `pg_dump` (custom format) + attachment tarballs encrypted via `age` or AES-256 and written to `/var/backups/aegispm` + optional rsync/rclone target supplied at `HG-005`. | Protects against host disk failure when off-box target is configured; local backups protect against logical corruption. |
| `ASM-021` | Concurrent Sessions | Max 10 concurrent sessions per user; idle timeout 12 hours, absolute session lifetime 14 days; admin can force-revoke all sessions immediately on deactivation. | Balances daily-driver convenience (no daily re-login friction) with rapid offboarding revocation. |
| `ASM-022` | Slack Workspace Topology | Single Slack workspace per `AegisPM` organization in MVP. One bot app (`AegisPM Bot`) connects via Socket Mode and is invited only to bound private project channels. | Avoids multi-workspace OAuth token-broker complexity while maintaining strict channel isolation (`08-slack-integration.md`). |
| `ASM-023` | Ticket Key Mutability | Project keys (`2–8` uppercase alphanumeric characters, e.g., `CORE`, `DES`, `OPS`) are immutable after creation; ticket sequence numbers never reuse deleted IDs. | Prevents broken Slack links, Git commit references (`CORE-142`), and audit-log ambiguity. |
| `ASM-024` | Offline Dev & CI Parity | Every automated test suite (unit, integration, RBAC, FSM, Slack, Playwright E2E) MUST run 100% offline with zero external network calls after initial dependency lock/image pull. | Eliminates flaky CI, rate-limit failures, and waiting on live Slack credentials. |
| `ASM-025` | Single-Tenant Scope | `AegisPM` is single-organization (one office/company per deployment) with multi-project isolation, NOT a multi-tenant public SaaS. Schema still carries `org_id` on root tables for clean future expansion. | Eliminates multi-tenant billing/sharding overhead while avoiding a rewrite if a subsidiary needs logical separation. |

---

## 3. Setup Agent Capabilities Inventory

This inventory defines what the Antigravity Setup Agent assumes at startup and how `scripts/doctor` verifies each item before any work begins (`16-setup-runbook.md`).

| Capability | Assumed State (`ASM-012`–`015`) | Preflight Verification Check | Automated Workaround If Unavailable |
|---|---|---|---|
| **Shell & FS Access** | PowerShell 7+ (Windows) or Bash (WSL2/Linux); full R/W in repo root. | `Test-Path .` + write/delete temp probe file. | Dual scripts provided: `scripts/*.ps1` (Windows) and `scripts/*.sh` (Linux/WSL/CI). |
| **Container Runtime** | Docker Engine + Docker Compose v2 (`docker compose version`). | `docker info` + `docker compose version`. | If Docker daemon stopped: attempt `Start-Service` / WSL check; if missing/no admin rights: log blocker and trigger `HG-001`. |
| **OS Admin / Sudo** | **NOT assumed.** Agent must operate in user space. | Check non-root user; never invoke `sudo`/`Start-Process -Verb RunAs` silently. | All DBs, proxies, and tools run in containers; Python/Node toolchains install user-locally (`uv`, `fnm`/`corepack`). |
| **Outbound Internet** | Available during setup; may be restricted during test runs. | `curl -fsSI --max-time 5 https://pypi.org` (non-fatal if cache exists). | Pin lockfiles (`uv.lock`, `pnpm-lock.yaml`), persist local wheel/pnpm cache inside `.cache/`, run all tests offline. |
| **Git & CI** | Git CLI installed; GitHub remote optional at bootstrap. | `git --version`; check `git remote -v`. | Initialize local Git repo + `.githooks/pre-push` running containerized `./scripts/ci.sh` immediately; wire GitHub Actions YAML ready for first push. |
| **Slack Credentials** | Unavailable until Gate `HG-003`. | Check `SLACK_BOT_TOKEN` & `SLACK_APP_TOKEN` in `.env.secrets`. | Default `SLACK_MODE=fake` targeting local `tools/fake-slack` container so 100% of dev and E2E tests proceed unblocked. |
| **Prod LAN Host** | Unavailable until Gate `HG-005`. | Check `PROD_HOST` + `PROD_SSH_KEY_PATH` in `.env.deploy`. | Build and verify production Docker images + `dist/aegispm-release.tar.gz` + `deploy.sh` locally against a local `prod-sim` Compose profile. |

---

## 4. Open Questions & Ambiguity Resolution Protocol

No open question may block Milestone 0–2 development. Remaining soft questions are scheduled for empirical resolution rather than upfront guessing:

| Q-ID | Open Question | Temporary Default | Resolution Mechanism & Milestone |
|---|---|---|---|
| `OQ-001` | Which exact internal DNS name will IT assign (`pm.office.local` vs. `aegis.company.internal`)? | `pm.office.local` via `APP_BASE_URL` env var (`ASM-017`). | Resolved at Gate `HG-005` by editing one env var and regenerating Caddy cert. |
| `OQ-002` | Which existing spreadsheets/tools hold the pilot teams' active backlogs? | Standard CSV + Jira CSV + Trello JSON importers built (`REQ-076`). | Pilot PM drops sample export in `imports/staging/` prior to UAT (`HG-006`). |
| `OQ-003` | Should daily Slack overdue digests fire at 09:00 or 09:30 local office time? | `09:15` org timezone, configurable per project in Project Settings (`REQ-060`). | Tuned during 2-week pilot retrospective (`13-roadmap-and-uat.md`). |
| `OQ-004` | Will Slack Workspace Admin grant `groups:write` (auto-create private channels) or prefer pre-created channel binding? | Support both: auto-create when scope present, manual channel-ID bind fallback (`08-slack-integration.md`). | Confirmed automatically on first `auth.test` / scope check after `HG-003`. |
