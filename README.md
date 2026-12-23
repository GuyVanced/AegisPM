# AegisPM

Locally hosted, LAN-first project management system built for engineering and non-dev teams.

## Architecture

- **Backend:** Python 3.12, FastAPI, PostgreSQL 16 (immutable audit triggers, Alembic migrations, FTS + `pg_trgm` search)
- **Worker:** Background transactional outbox worker, daily burndown snapshotter, and DB-backed heartbeat
- **Frontend:** React 19, TypeScript, Vite (bundled and served by Caddy)
- **Proxy / TLS:** Caddy 2 with internal CA HTTPS (`:8443` in dev, `:443` in prod) and external `/metrics` blocking
- **Slack Integration:** Socket Mode with strict per-project isolated private channels (`SLACK_MODE=fake` uses the local `tools/fake-slack` emulator until live tokens are configured)

## Prerequisites

### Core / Production Host
- **Git** (repository enforces LF line endings via `.gitattributes`)
- **Docker Engine / Docker Desktop** with Compose v2 (`>= 15 GB` free disk space recommended)
- **Python 3.12+**
- **PowerShell 7+ (`pwsh`)** on Windows or **bash** on Linux/macOS
- **`age`** for encrypted production backups:
  - Windows: `winget install -e --id FiloSottile.age`
  - Ubuntu/Debian: `sudo apt install -y age`
  - macOS: `brew install age`

### Local Development / CI
- **`uv`** (Python package & virtualenv manager)
- **Node.js 22+** and **`pnpm` v9+**

## Quick Start — Local Development

### 1. Clone the repository
```bash
git clone https://github.com/GuyVanced/AegisPM.git
cd AegisPM
```

### 2. Run preflight checks (`doctor`)
- **Windows (PowerShell):**
  ```pwsh
  pwsh -NoProfile -File .\scripts\doctor.ps1 -Strict
  ```
- **Linux / macOS:**
  ```bash
  ./scripts/doctor.sh --strict
  ```
If any default dev port (`8443`, `8000`, `5173`, `54329`, `9090`) is already occupied by another process, `doctor` automatically shifts it in gitignored `.env.local`.

### 3. One-command bootstrap
- **Windows (PowerShell):**
  ```pwsh
  pwsh -NoProfile -File .\scripts\bootstrap.ps1
  ```
- **Linux / macOS:**
  ```bash
  ./scripts/bootstrap.sh
  ```
`bootstrap` automatically handles:
1. Git config (`core.autocrlf=false`, `core.eol=lf`, `core.hooksPath=.githooks`)
2. Secret & `.env` generation (`.env` and `.env.secrets`, both gitignored)
3. `uv sync`, `pnpm install`, and offline font verification
4. Docker Compose dev stack build & boot (`postgres`, `api`, `worker`, `caddy`, `fake-slack`)
5. Alembic database migrations (`upgrade head` + `check`)
6. Idempotent admin bootstrap + dev seed (9 personas across isolated `CORE`, `DES`, and `OPS` projects)
7. OpenAPI export & TypeScript API client type generation
8. Internal Caddy Root CA export to `infra/certs/aegis-root-ca.crt`
9. End-to-end smoke suite (`scripts/smoke.py`)

### 4. Access & Default Dev Logins
- **App URL:** `https://127.0.0.1:8443` (or the shifted `AEGIS_HTTPS_PORT` in `.env` / `.env.local`)
- **Password:** `INITIAL_ADMIN_PASSWORD` in your local `.env.secrets` file (never committed)
- **Seeded accounts:**
  - `admin@office.local` (`ORG_ADMIN`)
  - `pm.sara@office.local` (`PROJECT_LEAD` on `CORE` & `DES`)
  - `dev.arjun@office.local` (`CONTRIBUTOR` on `CORE` only)
  - `qa.priya@office.local` (`QA_REVIEWER` on `CORE`)
  - `design.elena@office.local` (`CONTRIBUTOR` on `DES`)
  - `exec.david@office.local` (`ORG_AUDITOR`)

*(Optional: trust `infra/certs/aegis-root-ca.crt` on your workstation to remove browser TLS warnings; see commands below.)*

## LAN Production Hosting (Windows & Ubuntu/Linux)

Production mode uses `infra/docker-compose.yml` + `infra/docker-compose.prod.yml`, exposing only Caddy on ports `80`/`443` and keeping PostgreSQL and the API internal to the Docker network.

### 1. Generate production env & secrets
- **Windows:** `python scripts/init_secrets.py --env-file .env --secrets-file .env.secrets --mode prod`
- **Linux:** `python3 scripts/init_secrets.py --env-file .env --secrets-file .env.secrets --mode prod`

### 2. Generate offline `age` backup keypair
Generate the keypair **outside** the repository:
```bash
age-keygen -o aegis-backup.key
```
- Store the private key (`AGE-SECRET-KEY-...`) **offline** in your password vault — never commit it or leave it on the server.
- Copy the `# public key: age1...` value for `.env` below.

### 3. Configure `.env` (and optional live Slack in `.env.secrets`)
Update `.env` (gitignored):
```dotenv
APP_ENV=prod
APP_DOMAIN=192.168.1.50        # Your host's LAN IP or internal DNS (e.g. pm.office.local)
APP_BASE_URL=https://192.168.1.50
BACKUP_AGE_PUBLIC_KEY=age1...  # Public key from step 2

# Optional overrides
ORG_NAME=Office Engineering
ORG_DEFAULT_TIMEZONE=Asia/Kathmandu
INITIAL_ADMIN_EMAIL=admin@office.local
```
To connect real Slack instead of the default fake mode, set `SLACK_MODE=live`, `SLACK_BOT_TOKEN=xoxb-...`, and `SLACK_APP_TOKEN=xapp-...` in `.env.secrets`.

### 4. First deploy
- **Windows (PowerShell):**
  ```pwsh
  pwsh -NoProfile -File .\scripts\deploy.ps1 -FirstRun
  ```
- **Linux:**
  ```bash
  ./scripts/deploy.sh --first-run
  ```
This builds images, runs `alembic upgrade head`, starts `postgres`, `api`, `worker`, and `caddy`, waits for `https://127.0.0.1/readyz` (`200 OK`), and records a `DEPLOY` maintenance entry.

### 5. Bootstrap the initial admin (fresh database only)
```bash
docker compose --env-file .env --env-file .env.secrets \
  -f infra/docker-compose.yml -f infra/docker-compose.prod.yml \
  exec -T api uv run aegis-cli bootstrap-admin --password-env INITIAL_ADMIN_PASSWORD
```
*(Log in as `INITIAL_ADMIN_EMAIL` with `INITIAL_ADMIN_PASSWORD` from `.env.secrets`, then rotate the password immediately.)*

### 6. Export & trust the internal Root CA
Export Caddy's generated Root CA if `infra/certs/aegis-root-ca.crt` does not exist yet:
```bash
docker compose --env-file .env --env-file .env.secrets \
  -f infra/docker-compose.yml -f infra/docker-compose.prod.yml \
  cp caddy:/data/caddy/pki/authorities/local/root.crt infra/certs/aegis-root-ca.crt
```
Trust it on the host and any LAN workstations:
- **Windows (Administrator PowerShell):**
  ```pwsh
  certutil -addstore -f "Root" infra\certs\aegis-root-ca.crt
  ```
- **macOS:**
  ```bash
  sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain infra/certs/aegis-root-ca.crt
  ```
- **Ubuntu / Debian:**
  ```bash
  sudo cp infra/certs/aegis-root-ca.crt /usr/local/share/ca-certificates/aegispm-root-ca.crt
  sudo update-ca-certificates
  ```

### 7. Allow LAN traffic through the firewall
- **Windows (Administrator PowerShell):**
  ```pwsh
  New-NetFirewallRule -DisplayName "AegisPM HTTPS/HTTP" -Direction Inbound -Protocol TCP -LocalPort 80,443 -Action Allow
  ```
- **Ubuntu (`ufw`):**
  ```bash
  sudo ufw allow 80,443/tcp
  ```

### 8. Install scheduled backups & restore drills
Registers nightly encrypted backups (`02:00`) and monthly ephemeral restore verification drills:
- **Windows (Administrator PowerShell):**
  ```pwsh
  pwsh -NoProfile -File .\scripts\install-host-tasks.ps1
  ```
- **Linux (`systemd`):**
  ```bash
  sudo ./scripts/install-host-timers.sh
  ```

### 9. Verify the deployment
- **Windows:**
  ```pwsh
  pwsh -NoProfile -File .\scripts\deploy.ps1 -VerifyOnly
  pwsh -NoProfile -File .\scripts\backup.ps1 -Label first-run
  pwsh -NoProfile -File .\scripts\restore-verify.ps1 -AgeIdentityFile C:\path\to\aegis-backup.key
  ```
- **Linux:**
  ```bash
  ./scripts/deploy.sh --verify-only
  ./scripts/backup.sh --label first-run
  ./scripts/restore-verify.sh --age-identity /path/to/aegis-backup.key
  ```
Check `https://<APP_DOMAIN>/readyz` returns `200 OK` and `https://<APP_DOMAIN>/metrics` returns `403`.

## Day-2 Operations

| Task | Windows (`pwsh`) | Linux (`bash`) |
|---|---|---|
| Upgrade (auto pre-backup + auto-rollback) | `pwsh -File .\scripts\deploy.ps1 -Tag <release>` | `./scripts/deploy.sh --tag <release>` |
| Rollback to previous version | `pwsh -File .\scripts\rollback.ps1 -ToPrevious` | `./scripts/rollback.sh --to-previous` |
| Manual encrypted backup | `pwsh -File .\scripts\backup.ps1 -Label manual` | `./scripts/backup.sh --label manual` |
| Ephemeral restore drill | `pwsh -File .\scripts\restore-verify.ps1 -AgeIdentityFile <key>` | `./scripts/restore-verify.sh --age-identity <key>` |
| Stop stack (keeps volumes) | `docker compose --env-file .env --env-file .env.secrets -f infra/docker-compose.yml -f infra/docker-compose.prod.yml down` | same |

## Testing, CI & CLI Reference

### Local CI & Smoke Suite
- **Full CI parity** (lint, `mypy --strict`, `import-linter`, `pytest`, `tsc`, ESLint, `vitest`, design-system & bundle checks):
  - Windows: `pwsh -NoProfile -File .\scripts\ci.ps1`
  - Linux: `./scripts/ci.sh`
- **Smoke suite:**
  ```bash
  uv run --directory apps/api python ../../scripts/smoke.py
  ```

### `aegis-cli` Commands
Run inside the `api` container (`docker compose ... exec -T api uv run aegis-cli <cmd>`) or locally via `uv run --directory apps/api aegis-cli <cmd>`:
- `bootstrap-admin` — idempotently create the organization and initial admin user
- `seed --profile dev|ci|uat|demo` — seed baseline persona users and `CORE`/`DES`/`OPS` projects
- `demo-project --install | --remove` — toggle the optional demo project
- `import` — import backlogs from AegisPM CSV, Jira CSV, or Trello JSON
- `export-openapi --out /contracts/openapi.json` — export deterministic OpenAPI 3.1 schema
- `record-maintenance` — log `DEPLOY`, `BACKUP`, or `RESTORE_VERIFY` status to Admin Diagnostics

## Repository Layout

```text
apps/
  api/          FastAPI backend, worker, Alembic migrations, CLI, pytest suite
  web/          React 19 + TypeScript + Vite frontend, Playwright E2E
contracts/      Generated OpenAPI 3.1 contract
docs/           User/admin guides, UAT pack, blueprint, and state/handoff docs
infra/          Docker Compose (base/dev/prod), Caddyfile, and exported Root CA
scripts/        Cross-platform bootstrap, doctor, CI, deploy, backup & restore scripts
tools/
  fake-slack/   Local Slack API + Socket Mode emulator for dev/CI
```

## Documentation

- [Employee Quickstart](docs/guides/employee-quickstart.md)
- [PM & Lead Guide](docs/guides/pm-and-lead-guide.md)
- [Non-Dev Team Guide](docs/guides/non-dev-team-guide.md)
- [Admin Operations Guide](docs/guides/admin-operations-guide.md)
- [Pilot UAT Pack](docs/uat/UAT-PACK.md)
- [Changelog](CHANGELOG.md)
