# 17 — Consolidated Human Gates, Approvals & Credentials Checklist

> **Execution Model:** The Antigravity Orchestrator and its agents perform **100% of setup, coding, testing, packaging, and verification work**. The human's ONLY role is approving decisions and supplying privileged credentials/consents at the **6 explicit Human Gates (`HG-001`–`HG-006`)** below.
> **Non-Blocking Rule:** Gates are ordered and paired with local mocks/fallbacks so the agent NEVER sits idle waiting on a human when independent milestone tasks remain executable.

---

## 1. Approval Protocol & Governance

### 1.1 Recording Approvals (`docs/approvals/APPROVALS.md`)
Every gate decision is appended to `docs/approvals/APPROVALS.md` (committed to Git, never overwritten) in this exact format:
```markdown
## HG-002 — Blueprint, ADRs & RBAC Policy Sign-Off
- **Status:** APPROVED (or APPROVED_WITH_OVERRIDES / REJECTED)
- **Approved By:** <Human Name>
- **Timestamp (UTC):** 2026-12-18T12:00:00Z
- **Artifact Commit / Hash:** `git-sha-here`
- **Overrides / Notes:** Accepted all defaults ASM-001..ASM-025 (or list exact overrides).
- **Post-Gate Verification:** `PASS` (verified by Orchestrator at `<timestamp>`)
```

### 1.2 What the Agent May Do Autonomously vs. Must Escalate
* **Autonomous (Zero Human Interrupt):** Repo scaffolding, coding, local Docker Compose builds/resets, local DB migrations/seeds, running `./scripts/ci.sh`, testing against `tools/fake-slack`, generating screenshots & review reports, building release bundles, updating `docs/state/*` and `tasks/*`.
* **Always Requires Human Gate Approval:**
  1. Installing host OS / admin-level software (`HG-001`, conditional).
  2. Approving blueprint architecture, schema/RBAC model, or modifying `.agent/rules/**` (`HG-002`).
  3. Supplying real Slack tokens or posting to ANY real company Slack channel (`HG-003`).
  4. Approving visual UX / design system before pilot (`HG-004`).
  5. Supplying production LAN server credentials/DNS/secrets, executing production deploy, or running any destructive production DB/schema/data action (`HG-005`).
  6. Conducting real-employee UAT & authorizing office-wide Go-Live (`HG-006`).

### 1.3 Agent Behavior While Waiting on Any Gate
1. Write a concise gate presentation pack into `artifacts/gates/HG-00X/` (summary, diffs, screenshots, exact copy-paste checklist).
2. Surface the single gate prompt to the human.
3. **Keep working immediately** on every independent task not blocked by that gate (e.g., while waiting on `HG-003` Slack tokens, continue building Reports, Importer, Diagnostics, and `fake-slack` E2E tests).

---

## 2. Gate Execution Sequence (Minimal-Wait Ordering)

```text
[Bootstrap M0]
   ├── (Only if Docker missing) -> HG-001: Host Docker Prerequisite
   ├── HG-002: Blueprint, ADRs & Top-10 Decisions Sign-Off  <-- Unlocks M1..M3 full speed
   │     (M1 Auth/RBAC + M2 Tickets/FSM + M3 Sprints/Board/fake-slack run autonomously)
   ├── HG-003: Slack App Install & Live Tokens (can be signed anytime during M1–M3!)
   │     (Agent wires live Socket Mode + continues M4 Reports/Importer/Diagnostics)
   ├── HG-004: UX / Visual Screenshot Pack Sign-Off (End of M4)
   ├── HG-005: LAN Production Server Provisioning, Cert Trust & First Deploy
   └── HG-006: 5-Employee Pilot UAT & Office Go-Live Sign-Off
```

---

## 3. Detailed Human Gate Specifications (`HG-001`–`HG-006`)

### `HG-001` — Host Container Runtime Prerequisite *(CONDITIONAL — Skipped automatically if `doctor` passes `DOC-03`)*
* **Why Agent Cannot Do It:** Installing Docker Desktop / Docker Engine on Windows or Linux requires OS administrator/root elevation (`ASM-012`).
* **Agent Pre-Preparation:** Runs `scripts/doctor`, records exact missing runtime in `artifacts/gates/HG-001/prereq-report.txt`, and provides the exact 1-line installer command/URL.
* **Minimum Human Action:** Install & start Docker Desktop (with Compose v2) on the agent host, then reply `"HG-001 done"`.
* **Automated Post-Gate Verification:**
  ```bash
  ./scripts/doctor.sh --strict   # or pwsh -File .\scripts\doctor.ps1 -Strict
  ```
  Must print `DOCTOR_STATUS=PASS`.
* **Fallback While Waiting:** Agent proceeds immediately with pure-Python/TypeScript scaffolding, `AGENTS.md`, `.agent/rules/`, `docs/state/`, `apps/api` unit/FSM/LexoRank tests (using local `uv`), and `apps/web` design-token build.

---

### `HG-002` — Blueprint, Top-10 Decisions, Schema & RBAC Matrix Sign-Off *(Milestone 0 -> 1)*
* **Why Agent Cannot Do It:** Locks business, security, scope, and architectural accountability (build vs. adopt, project invisibility policy, MVP exclusions, stack) before writing production code.
* **Agent Pre-Preparation (`artifacts/gates/HG-002/`):**
  * `00-README-and-index.md` Section 6 (Top 10 Decisions checklist)
  * `01-assumptions-and-open-questions.md` (`ASM-001`–`ASM-025`)
  * `05-rbac-and-auth.md` (Role x Resource x Action matrix summary)
  * Passing M0 walking-skeleton smoke test log.
* **Minimum Human Action:** Reply `"Approve HG-002 (all defaults)"` or list specific overrides (e.g., `"Approve HG-002; override ASM-016 timezone to UTC"`).
* **Automated Post-Gate Verification:** Agent updates `docs/approvals/APPROVALS.md` (and `01-assumptions-and-open-questions.md` if overridden) and validates `scripts/check_traceability.py --init` exits `0`.
* **Fallback While Waiting:** Agent completes all M0 infrastructure, `tools/fake-slack`, `scripts/ci.sh`, and `apps/web/src/styles/tokens.css` setup without committing M1 domain tables until signed.

---

### `HG-003` — Slack App Manifest Approval & Token Provisioning *(Can be approved anytime during M1–M3)*
* **Why Agent Cannot Do It:** Installing a custom Slack App into the company Slack workspace and generating Bot/App tokens requires Slack Workspace Admin OAuth consent.
* **Agent Pre-Preparation (`artifacts/gates/HG-003/`):**
  * Ready-to-paste manifest: `infra/slack/app-manifest.yaml` (Socket Mode + exact least-privilege scopes pre-configured)
  * Exact 4-click instructions:
    1. Open `[https://api.slack.com/apps](https://api.slack.com/apps)` -> **Create New App** -> **From a manifest** -> select office workspace -> paste `infra/slack/app-manifest.yaml` -> **Create**.
    2. Under **Basic Information -> App-Level Tokens**, click **Generate Token and Scopes**, name `aegispm-socket`, add scope `connections:write` -> copy **`SLACK_APP_TOKEN`** (`xapp-...`).
    3. Under **OAuth & Permissions**, click **Install to Workspace** -> Allow -> copy **`SLACK_BOT_TOKEN`** (`xoxb-...`).
    4. Create one private test channel `#aegis-sandbox-private` and run `/invite @AegisPM` inside it (optional if `groups:write` was kept).
  * Local drop-file template `.env.slack.incoming` (gitignored, mode `0600`) so tokens are never pasted into chat history if preferred!
* **Minimum Human Action:** Paste `SLACK_APP_TOKEN` and `SLACK_BOT_TOKEN` into `.env.slack.incoming` (or supply via vault/env) and reply `"HG-003 ready; test channel: <channel_id>"`.
* **Automated Post-Gate Verification:**
  ```bash
  uv run --directory apps/api aegis-cli slack verify --test-channel "${TEST_CHANNEL_ID}" --dry-post-confirm
  ```
  Verifies `auth.test` OK, Socket Mode WebSocket handshake OK, channel `is_private=true`, `is_member=true`, logs granted scopes (`groups:write` auto-detect), posts ONE verified sandbox message, and zeroes out `.env.slack.incoming` after encrypting into `.env.secrets`.
* **Fallback While Waiting:** `SLACK_MODE=fake` uses containerized `tools/fake-slack`; 100% of M1–M4 engineering, Slack UI, outbox retries, chaos tests, and E2E tests proceed unblocked.

---

### `HG-004` — UX / Visual Polish & Anti-Slop Design Sign-Off *(End of Milestone 4, Pre-Pilot)*
* **Why Agent Cannot Do It:** Final aesthetic, ergonomic, and brand-fit judgment belongs to the human product owner.
* **Agent Pre-Preparation (`artifacts/gates/HG-004/`):**
  * `gallery.html` — self-contained side-by-side Light & Dark mode PNG gallery of all 16 screens + 8 component states (empty, loading, partial, error, permission-denied, offline, 409 conflict, blocked) captured from seeded `CORE`/`DES`/`OPS` data.
  * `ux-review-m4.md` — Independent UX Reviewer Agent audit report against all 7 heuristics (`09-ux-ia-and-design-system.md`).
  * `axe-report.json` (0 critical/serious WCAG 2.2 AA violations) & `design-lint-report.txt` (0 anti-slop errors) & Vite bundle size report (`< 250 KB` gzipped).
  * Running local preview URL (`[https://127.0.0.1:8443](https://127.0.0.1:8443)`) with seeded demo credentials for interactive clicking.
* **Minimum Human Action:** Inspect `gallery.html` (and optionally click through local preview for 5 min); reply `"Approve HG-004"` or list specific visual tweaks.
* **Automated Post-Gate Verification:** Agent commits approved Playwright visual baselines (`tests/e2e/__snapshots__/`) so future PRs automatically guard against visual regressions, and logs `HG-004` in `APPROVALS.md`.
* **Fallback While Waiting:** Agent runs k6 load tests, backup/restore drills, and prepares the `HG-005` production release bundle & `HG-006` UAT scripts.

---

### `HG-005` — LAN Production Host Provisioning, Cert Trust & First Production Deploy *(Pre-Pilot Launch)*
* **Why Agent Cannot Do It:** Supplying the real office Ubuntu server IP/DNS, SSH deploy key (or running the release bundle on an SSH-isolated host), storing the offline `age` backup decryption private key, and distributing the internal Root CA cert to office workstations are IT/network-admin actions.
* **Agent Pre-Preparation (`artifacts/gates/HG-005/`):**
  * Verified production Docker images + fallback bundle `dist/aegispm-release-<sha>.tar.gz` + `.sha256`.
  * Idempotent production deploy script `scripts/deploy.sh` & backup timer installer `scripts/install-host-timers.sh`.
  * Freshly generated `age` keypair instructions (public key written into `.env.prod`; private key generated for human offline vault storage).
  * `infra/certs/aegis-root-ca.crt` + 1-page IT trust distribution commands (`certutil -addstore Root` for Windows, `security add-trusted-cert` for macOS, `update-ca-certificates` for Ubuntu).
  * Pre-validated `prod-sim` dry-run report proving clean boot, migration, backup, and ephemeral restore pass locally.
* **Minimum Human Action:**
  1. Supply `PROD_HOST` (LAN IP / internal DNS e.g. `pm.office.local`), `PROD_SSH_USER`, and dedicated deploy SSH key path in `.env.deploy` (OR if agent has no SSH access, copy `dist/aegispm-release-<sha>.tar.gz` to the Ubuntu server and run `sudo ./deploy.sh --first-run`).
  2. Save the generated `age` backup private key in the company password vault.
  3. Distribute `aegis-root-ca.crt` to pilot team workstations (or supply an IT-signed internal cert/key pair).
  4. Confirm `"Approve HG-005 prod deploy"`.
* **Automated Post-Gate Verification:**
  * Agent runs `scripts/deploy.sh --verify-only` against `PROD_HOST`: checks `https://${APP_DOMAIN}/readyz` (`200 OK`), verifies Caddy TLS cert SAN & security headers, verifies systemd backup timer active, executes live `scripts/backup.sh` + `scripts/restore-verify.sh` on prod host, and verifies `aegis-cli slack verify` on prod worker.
* **Fallback While Waiting:** Agent validates 100% of deployment, upgrade, rollback, and backup/restore scripts locally against `docker-compose.prod.yml` (`prod-sim` profile).

---

### `HG-006` — Pilot Employee UAT Execution & Office-Wide Go-Live Sign-Off *(End of Pilot)*
* **Why Agent Cannot Do It:** Real employees must validate daily usability, and leadership must authorize office-wide rollout.
* **Agent Pre-Preparation (`artifacts/gates/HG-006/`):**
  * Isolated UAT / Pilot environment live with pilot teams' imported active backlogs (`aegis-cli import --dry-run` verified).
  * 5 persona UAT scripts (`docs/uat/UAT-PACK.md`: Dev, QA, PM, Non-Dev, Admin) + timed task scorecard (`<= 90s` first ticket).
  * 15-minute pilot kick-off walkthrough deck/script with fresh screenshots (`docs/guides/training-walkthrough-script.md`).
  * Structured feedback capture Markdown sheet (`docs/uat/feedback-intake.md`).
* **Minimum Human Action:** Facilitate the 5 observed 15–20 min employee UAT sessions (or 2-week pilot), drop raw notes into `docs/uat/feedback-intake.md`, and reply `"Approve HG-006 Go-Live"` (or list P0/P1 blockers for agent fix cycle).
* **Automated Post-Gate Verification:** Agent ingests UAT feedback into dogfooded `AEGIS` project tickets, verifies 0 open P0/P1 defects, tags `v1.0.0`, records `HG-006` in `APPROVALS.md`, and transitions to Milestone 5 (`v1`) backlog.
* **Fallback While Waiting:** Agent maintains automated nightly backup checks and prepares Milestone 5 (`v1`) task specifications in `tasks/backlog/`.

---

## 4. Consolidated Human Credentials & Inputs Summary (One-Glance Sheet)

| Item | Needed At | Stored In (Never Committed to Git) | Required For MVP? |
|---|---|---|---|
| Blueprint / Top-10 confirmation | `HG-002` | `docs/approvals/APPROVALS.md` | **Yes** |
| `SLACK_APP_TOKEN` (`xapp-...`) | `HG-003` | `.env.secrets` (encrypted/0600) | **Yes** (mocked until supplied) |
| `SLACK_BOT_TOKEN` (`xoxb-...`) | `HG-003` | `.env.secrets` (encrypted/0600) | **Yes** (mocked until supplied) |
| `PROD_HOST` (LAN IP / DNS `pm.office.local`) | `HG-005` | `.env.deploy` / `.env.prod` | **Yes** |
| Prod SSH Deploy Key (or tarball handoff) | `HG-005` | `.env.deploy` (0600) | **Yes** (tarball fallback ready) |
| Offline storage of `age` backup private key | `HG-005` | Company Password Vault (offline) | **Yes** |
| Pilot backlog CSV/Jira/Trello export files | `HG-006` | `imports/staging/` (gitignored) | Optional (clean start supported) |
| Internal SMTP Relay credentials | v1 (M5) | `.env.secrets` | **No** (`ASM-015`) |
| Google Workspace / Entra ID OIDC Client Secret | v1 (M5) | `.env.secrets` | **No** (`ASM-006`) |
