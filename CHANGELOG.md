# Changelog

All notable changes to `AegisPM` are documented in this file following [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Milestone 0 (Walking Skeleton & Agentic Harness):**
  - Repository hygiene (`.gitattributes` LF enforcement, `.gitignore`, `.dockerignore`, Git `main`, `.githooks/pre-commit` & `pre-push`).
  - 4-Tier Progressive Context Harness (`AGENTS.md`, `.agent/rules/00..04`, 10 `.agent/roles/*`, 5 `.agent/workflows/*`, 4 `.agent/templates/*`, `docs/state/BLUEPRINT_MAP.yaml`, `docs/state/milestones/M0-brief.md` & `M1-brief.md`, `docs/state/TRACEABILITY.csv`, `tasks/backlog/TASK-001`..`TASK-015`).
  - Preflight & CI automation (`scripts/doctor.*`, `scripts/bootstrap.*`, `scripts/ci.*`, `scripts/init_secrets.py`, `scripts/verify_fonts.py`, `scripts/check_design_system.py`, `scripts/check_traceability.py`, `scripts/smoke.py`).
  - Infrastructure & offline Slack simulator (`infra/docker-compose*.yml`, `infra/caddy/Caddyfile`, `infra/slack/app-manifest.yaml`, `tools/fake-slack/`).
  - Backend walking skeleton (`apps/api/`: `shared`, `identity`, `audit`, module stubs, Alembic `0001_baseline` with `citext`/`pg_trgm`/`organizations`/`users`/`user_identities`/`audit_events` + append-only trigger, `/healthz`, `/readyz`, internal `/metrics`, `aegis-cli`, `aegis-worker`, `import-linter`, `mypy --strict`, `ruff`).
  - Frontend walking skeleton (`apps/web/`: React 19, TS strict, Vite 6, Tailwind v4.3.5, Industrial Slate `tokens.css`, self-hosted `Inter` + `JetBrains Mono` WOFF2, `/login` stub, `eslint-plugin-boundaries`, `openapi-typescript` generated client types, Vitest).
  - Prepared Gate `HG-002` pack in `artifacts/gates/HG-002/`.

### Milestone 1 — Identity, RBAC PDP, Projects & Audit Spine (`2026-12-18`)
- Recorded Gate `HG-002` (`APPROVED_WITH_OVERRIDES`, cross-platform Windows + Linux Docker Compose deployment override in `DEC-002`).
- Added Alembic migration `0002_m1_identity_rbac_projects` (`user_sessions`, `api_tokens`, `one_time_tokens`, `projects`, `labels`, `feature_flags`, `project_memberships`, `workflow_configs/statuses/transitions`, `organizations.initialized_at`).
- Implemented Argon2id auth, NIST password policy + denylist, 5-fail lockout, sliding-window rate limiter, `__Host-` session cookies, CSRF validation, PATs, one-time setup/reset tokens, and user deactivation revocation.
- Implemented centralized RBAC PDP (`policy_matrix.py`, `pdp.py`, `404` non-member isolation, `ORG_ADMIN` audited overrides), static route-auth coverage gate (`NFR-010`), and 318+ cell RBAC matrix integration suite (`REQ-019`).
- Implemented Project CRUD, 4 built-in templates (`SOFTWARE_SCRUM`, `SOFTWARE_KANBAN`, `DESIGN_REVIEW`, `GENERAL_OPS`), membership management + last `PROJECT_ADMIN` invariant, settings/labels/archival freeze, Audit Log query + formula-safe CSV/JSON export, and Feature Flags.
- Implemented M1 React 19 UI (Persistent Left Rail with adaptive non-dev chrome, `/setup`, `/login`, `/my-work`, `/settings/profile`, `/p/:key/overview`, `/p/:key/settings/*`, `/admin/{users,projects,audit}`) and upgraded `aegis-cli seed` (`CORE`, `DES`, `OPS`, `demo-project`) + 7/7 `smoke.py`.
