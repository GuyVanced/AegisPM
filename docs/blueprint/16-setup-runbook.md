# 16 — Agent-Executable Setup Runbook (Preflight, Bootstrap, Verify & Rollback)

> **Primary Reader:** Setup / DevOps Agent (Antigravity Orchestrator).
> **Execution Contract:** 100% idempotent, re-runnable, user-space first (zero assumed `sudo`/Admin rights, `ASM-012`), zero manual human steps outside declared Human Gates (`17-human-gates-and-approvals.md`). Every step specifies exact paths, pinned versions, commands, expected outputs, verification checks, and workarounds.

---

## 1. Pinned Toolchain & Container Versions

Agents MUST pin exact versions in lockfiles and Dockerfiles rather than floating `latest` tags (`NFR-020`):

| Component | Pinned Version / Tag | Location |
|---|---|---|
| **Python** | `3.12.8` (managed via `uv python install 3.12.8`) | `apps/api/.python-version`, `apps/api/Dockerfile` |
| **uv** | `0.5.x` (pinned in `scripts/bootstrap.*`) | User space (`~/.local/bin` or `%USERPROFILE%\.local\bin`) |
| **Node.js** | `22.12.0` LTS (via `fnm`/`corepack` or container) | `apps/web/.nvmrc`, `apps/web/Dockerfile` |
| **pnpm** | `9.15.x` (pinned via `packageManager` in `package.json`) | `apps/web/package.json` |
| **PostgreSQL** | `postgres:16.6-alpine` | `infra/docker-compose.yml` |
| **Caddy** | `caddy:2.9.1-alpine` | `infra/docker-compose.yml` |
| **Mailpit (dev only)** | `axllent/mailpit:v1.21` | `infra/docker-compose.dev.yml` |
| **Playwright** | `1.49.x` (Chromium + Firefox user-space binaries) | `tests/e2e/package.json` |
| **gitleaks** | `zricethezav/gitleaks:v8.21.2` (containerized — zero host install) | `scripts/ci.sh` |
| **age (backups)** | `v1.2.0` (bundled in `infra/tools/Dockerfile.backup` container) | `scripts/backup.sh` |

---

## 2. Phase A — Preflight Doctor (`scripts/doctor.ps1` & `scripts/doctor.sh`)

Run at the start of **every** Antigravity session and before bootstrap. Never mutates state; exits `0` if ready, `2` if an auto-fixable user-space issue exists, or `3` if a genuine Human Gate (`HG-001`) is required.

### Exact Checks Executed by `doctor`
| Check ID | Target | Command / Probe | Pass Criteria | Failure Action / Workaround |
|---|---|---|---|---|
| `DOC-01` | Workspace R/W | Create & delete `.doctor_probe` in repo root | Exit `0` | Fatal: verify workspace mount/path. |
| `DOC-02` | Git CLI & LF endings | `git --version` & `git config core.autocrlf` | Git >= `2.39`; `.gitattributes` enforces LF on `*.sh`, `*.py`, `*.ts` | Auto-write `.gitattributes` (`* text=auto eol=lf` for scripts). |
| `DOC-03` | Docker Engine & Compose v2 | `docker info --format '{{.ServerVersion}}'` & `docker compose version` | Daemon responsive; Compose >= `2.24` | If daemon stopped on Windows: probe `wsl -l -v` / desktop process; if Docker missing and no admin rights -> log `BLK-001` and surface **`HG-001`**. |
| `DOC-04` | Disk Space | Free bytes on workspace volume & Docker root | >= `15 GB` free | Warn at `< 20 GB`; run `docker builder prune --filter until=168h -f` if `< 15 GB`. |
| `DOC-05` | Host Ports | TCP bind probe on `127.0.0.1`: `AEGIS_HTTPS_PORT` (`8443` dev / `443` prod), `AEGIS_API_PORT` (`8000`), `AEGIS_WEB_PORT` (`5173`), `AEGIS_PG_PORT` (`54329` non-default to avoid local Postgres clashes!), `AEGIS_SLACK_PORT` (`9090`) | All ports free OR already bound by `aegispm-*` containers | If a non-aegis process holds a port, auto-shift dev port in `.env.local` (e.g., `8444`) and log in `PROGRESS.md` — never kill unknown host processes. |
| `DOC-06` | User-Space Toolchains | `uv --version`, `node --version`, `pnpm --version` | Present OR containerized fallback available | Auto-install `uv` to user space (`%USERPROFILE%\.local\bin` / `~/.local/bin`); run Node/pnpm via `node:22.12-alpine` container if host Node absent. |
| `DOC-07` | Network & Cache | `curl -fsSI --max-time 5 [https://pypi.org](https://pypi.org)` (non-fatal) | Online OR `.cache/uv` & `.cache/pnpm` populated | If offline with populated cache, export `UV_OFFLINE=1` & `PNPM_OFFLINE=true`. |
| `DOC-08` | Secrets Hygiene | Verify `.env.secrets` is in `.gitignore` and NOT tracked by Git (`git ls-files .env.secrets` empty) | Empty output | Abort immediately if tracked; run `git rm --cached .env.secrets`. |

### Verification Command
```bash
# Linux / WSL2 / macOS
./scripts/doctor.sh --strict

# Windows PowerShell 7+
pwsh -NoProfile -File .\scripts\doctor.ps1 -Strict
```
* **Expected Output:** JSON/table summary ending with `DOCTOR_STATUS=PASS (8/8 checks passed)`.

---

## 3. Phase B — One-Command Idempotent Bootstrap (`scripts/bootstrap.sh` / `.ps1`)

The entire local development, CI, and `fake-slack` environment bootstraps from a fresh clone with **one command**:
```bash
# Linux / WSL2
./scripts/bootstrap.sh

# Windows PowerShell 7+
pwsh -NoProfile -File .\scripts\bootstrap.ps1
```

Below is the exact ordered sequence executed inside `bootstrap` (every step is idempotent and self-verifying):

### Step 1 — Repo & Git Hook Initialization
* **Action:** Ensure Git repo exists, configure `.gitattributes` (LF normalization for shell/Python/TS files), configure `git config core.hooksPath .githooks`, and mark `.githooks/pre-commit` (secret scan + `ruff`/`eslint`) and `.githooks/pre-push` (fast lint + contract check) executable.
* **Command:**
  ```bash
  git init -b main
  git config core.hooksPath .githooks
  ```
* **Expected Output:** `git config --get core.hooksPath` prints `.githooks`.
* **Verification:** `test -x .githooks/pre-push` (Linux) / `Test-Path .githooks/pre-push` (Windows).

### Step 2 — Deterministic Env & Secret Generation (No Overwrite)
* **Action:** Create `.env` from `.env.example` (if missing) and generate `.env.secrets` (if missing) with cryptographically random 32-byte values for `DB_PASSWORD`, `SESSION_SECRET`, `APP_ENCRYPTION_KEY` (valid Fernet base64 key), and `INITIAL_ADMIN_PASSWORD` (dev only), setting `SLACK_MODE=fake` and `SLACK_API_BASE_URL=http://fake-slack:9090/api`. Never overwrites existing `.env.secrets` on re-run.
* **Command:**
  ```bash
  python3 scripts/init_secrets.py --env-file .env --secrets-file .env.secrets --mode dev
  ```
* **Expected Output:** `SECRETS_READY created=true|false path=.env.secrets mode=0600` (never prints secret values).
* **Verification:** `python3 scripts/init_secrets.py --verify-only` exits `0` and confirms all required keys exist and `APP_ENCRYPTION_KEY` decrypts a test token.

### Step 3 — User-Space Toolchain Sync & Offline Cache Priming
* **Action:** Install pinned `uv` in user space if absent; sync Python 3.12 backend & dev dependencies using `uv.lock`; sync frontend & E2E dependencies using `pnpm-lock.yaml`; vendor self-hosted `Inter` and `JetBrains Mono` WOFF2 fonts into `apps/web/public/fonts/` (skip if checksums already match `apps/web/public/fonts/SHA256SUMS`).
* **Commands:**
  ```bash
  uv sync --directory apps/api --frozen
  pnpm --dir apps/web install --frozen-lockfile
  pnpm --dir tests/e2e install --frozen-lockfile
  uv run --directory apps/api python ../../scripts/verify_fonts.py --fetch-if-missing
  ```
* **Expected Output:** Zero lockfile drift; `FONTS_VERIFIED count=6 offline_ready=true`.
* **Verification:** `uv run --directory apps/api python -c "import fastapi, sqlalchemy, argon2; print('PY_OK')"` prints `PY_OK`; `pnpm --dir apps/web exec tsc --version` exits `0`.

### Step 4 — Container Build & Stack Boot (`postgres`, `fake-slack`, `api`, `worker`, `caddy`)
* **Action:** Build pinned multi-stage containers and boot the full dev stack via Docker Compose v2 with healthcheck wait.
* **Command:**
  ```bash
  docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml up -d --build --wait
  ```
* **Expected Output:** All 5 services (`postgres`, `fake-slack`, `api`, `worker`, `caddy`) report `healthy` / `running`.
* **Verification:**
  ```bash
  docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml ps --format json
  ```
  Assert every container `.State == "running"` and healthchecks pass.

### Step 5 — Database Migrations & Append-Only Audit Trigger Verification
* **Action:** Execute Alembic migrations to head and verify DB schema matches SQLAlchemy metadata (`alembic check`).
* **Command:**
  ```bash
  docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml exec -T api uv run alembic upgrade head
  docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml exec -T api uv run alembic check
  ```
* **Expected Output:** `Running upgrade ... -> <head>` (or already at head) and `No new upgrade operations detected.`
* **Verification:** `curl -ksS [https://127.0.0.1](https://127.0.0.1):${AEGIS_HTTPS_PORT:-8443}/readyz` returns HTTP `200` with `"db": "ok", "migrations": "current"`.

### Step 6 — Non-Interactive Admin Bootstrap & Realistic Seed Data
* **Action:** Idempotently create the org, default roles, initial `ORG_ADMIN`, and seed realistic isolated projects (`CORE`, `DES`, `OPS`) plus `fake-slack` private channel bindings (`#proj-core-private`, `#proj-des-private`, `#proj-ops-private`).
* **Commands:**
  ```bash
  docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml exec -T api uv run aegis-cli bootstrap-admin \
    --org-name "Office Engineering" \
    --timezone "Asia/Kathmandu" \
    --email "admin@office.local" \
    --name "System Admin" \
    --password-env INITIAL_ADMIN_PASSWORD

  docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml exec -T api uv run aegis-cli seed --profile dev
  ```
* **Expected Output:** `BOOTSTRAP_ADMIN_OK`, `SEED_OK projects=3 users=9 tickets=36 slack_bindings=3`.
* **Verification:** Re-running both commands a second time produces identical counts (idempotency check) and exits `0`.

### Step 7 — OpenAPI Contract Export & TypeScript Codegen
* **Action:** Export authoritative OpenAPI 3.1 schema and regenerate frontend TypeScript types.
* **Commands:**
  ```bash
  docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml exec -T api uv run aegis-cli export-openapi --out /contracts/openapi.json
  pnpm --dir apps/web run generate:api-types
  ```
* **Expected Output:** `contracts/openapi.json` and `apps/web/src/api/generated.ts` written cleanly.
* **Verification:** `pnpm --dir apps/web exec tsc --noEmit` exits `0`.

### Step 8 — Internal TLS CA Export Verification
* **Action:** Confirm Caddy generated its local internal Root CA and export the public root certificate to `infra/certs/aegis-root-ca.crt` (never exporting the private key out of the Caddy data volume).
* **Command:**
  ```bash
  docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml cp caddy:/data/caddy/pki/authorities/local/root.crt infra/certs/aegis-root-ca.crt
  ```
* **Expected Output:** PEM certificate saved at `infra/certs/aegis-root-ca.crt`.
* **Verification:** `curl --cacert infra/certs/aegis-root-ca.crt -fsS [https://127.0.0.1](https://127.0.0.1):${AEGIS_HTTPS_PORT:-8443}/healthz` returns `200 OK` with verified TLS chain (no `-k` flag needed!).

### Step 9 — User-Space Playwright Browser Setup
* **Action:** Install Playwright Chromium & Firefox into project-local `.cache/playwright` (no system root install required).
* **Command:**
  ```bash
  PLAYWRIGHT_BROWSERS_PATH=.cache/playwright pnpm --dir tests/e2e exec playwright install chromium firefox
  ```
* **Expected Output:** Browsers cached under `.cache/playwright`.
* **Verification:** `PLAYWRIGHT_BROWSERS_PATH=.cache/playwright pnpm --dir tests/e2e exec playwright --version` exits `0`.

### Step 10 — End-to-End Smoke Test Suite (`scripts/smoke.py`)
* **Action:** Runs a fast (<15s) black-box smoke suite over HTTPS verifying the full vertical stack:
  1. `GET /healthz` & `GET /readyz` -> `200`
  2. `POST /api/v1/auth/login` as `dev.arjun@office.local` -> receives `__Host-` / `HttpOnly` cookie + CSRF token
  3. `GET /api/v1/projects/DES/tickets` as `dev.arjun` (non-member of `DES`) -> asserts **`404 Not Found`** (isolation live check)
  4. `POST /api/v1/projects/CORE/tickets` -> creates `CORE-xx`
  5. `POST /api/v1/tickets/{id}/transition` -> `BLOCKED` with reason -> polls `[http://127.0.0.1:9090/_admin/messages?channel=C_CORE_01](http://127.0.0.1:9090/_admin/messages?channel=C_CORE_01)` -> asserts message delivered to `CORE` channel and **0** messages in `C_DES_01`
  6. Cleans up smoke test ticket.
* **Command:**
  ```bash
  uv run --directory apps/api python ../../scripts/smoke.py --base-url https://127.0.0.1:${AEGIS_HTTPS_PORT:-8443} --ca-cert infra/certs/aegis-root-ca.crt
  ```
* **Expected Output:** `SMOKE_SUITE_PASS (6/6 assertions passed in <10s)`.

---

## 4. Built-In Workarounds for Agent Blockers

The Setup Agent MUST apply these designed workarounds automatically instead of stopping to ask the human:

| Potential Blocker | Automated Workaround Designed Into Repo |
|---|---|
| **No admin/sudo rights on agent host (`ASM-012`)** | Zero OS package installs (`apt`/`choco`/`winget`). `uv` installs to user home; `gitleaks`, `age`, `postgres`, `caddy`, `k6`, and Node fallback all execute inside Docker containers. |
| **No outbound network during test/CI runs (`ASM-024`)** | All tests run 100% offline against containerized `postgres` + `fake-slack`; fonts are self-hosted WOFF2 in repo; `UV_CACHE_DIR=.cache/uv` and `pnpm store` persist across runs. |
| **Waiting on Slack Workspace Admin (`HG-003`)** | Default `SLACK_MODE=fake` points `worker` at `http://fake-slack:9090`. Every Slack feature, retry, DLQ, isolation test, and UI screenshot works before real Slack tokens exist. |
| **UI-only Slack App creation** | Agent writes complete `infra/slack/app-manifest.yaml` (`08-slack-integration.md`) so the human pastes ONE manifest block instead of clicking 15 OAuth/Socket-Mode checkboxes. |
| **Missing `groups:write` Slack scope** | `aegis-cli slack verify` inspects granted scopes automatically; if `groups:write` is absent, UI hides auto-create and activates "Bind Existing Private Channel ID" cleanly (`OQ-004`). |
| **Windows host CRLF vs. Linux container LF** | `.gitattributes` forces LF on `*.sh`, `*.py`, `*.ts`, `*.yml`, `Caddyfile`; Dockerfiles strip `\r` on entrypoint scripts defensively. |
| **Port 443/5432/8000 already used on dev host** | Dev Compose binds non-colliding defaults (`8443`, `54329`, `8000`) configurable via `.env`; `doctor` detects conflicts and shifts dev ports automatically. |
| **No SSH connectivity to LAN prod server (`ASM-013`)** | `scripts/build-release-bundle.sh` saves immutable Docker images (`docker save | gzip`), `infra/`, and `scripts/deploy.sh` into `dist/aegispm-release-<sha>.tar.gz` + SHA256 checksum for 1-command handoff at `HG-005`. |
| **No hosted CI runner available (`ASM-014`)** | `./scripts/ci.sh` / `.\scripts\ci.ps1` runs the exact containerized CI pipeline locally and via `.githooks/pre-push`; GitHub Actions `.github/workflows/ci.yml` simply calls `./scripts/ci.sh`. |
| **Flaky E2E visual diffs across OS font renderers** | Playwright screenshot baselines are generated and verified strictly inside the official Linux Playwright container (`[mcr.microsoft.com/playwright:v1.49.0-noble](https://mcr.microsoft.com/playwright:v1.49.0-noble)`), guaranteeing byte-consistent rendering across Windows and Linux hosts. |

---

## 5. Rollback & Clean Reset Procedures

### 5.1 Local Dev Clean Reset (Idempotent)
```bash
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml down -v --remove-orphans
./scripts/bootstrap.sh
```
* **Verification:** `SMOKE_SUITE_PASS` exits `0` on freshly recreated volumes.

### 5.2 Production Upgrade Rollback (`scripts/rollback.sh`)
Executed automatically by `scripts/deploy.sh` if `/readyz` fails within 60s, or triggered manually on the LAN host:
```bash
# Restore previous known-good image tag recorded in /var/lib/aegispm/last_known_good_tag
./scripts/rollback.sh --to-previous

# If an Alembic schema migration already ran and must be reverted:
./scripts/restore-prod.sh --backup /var/backups/aegispm/pre-upgrade-<tag>.tar.age --confirm
```
* **Verification:** `curl --cacert infra/certs/aegis-root-ca.crt -fsS [https://127.0.0.1/readyz](https://127.0.0.1/readyz)` returns `200 OK` with previous version SHA.
