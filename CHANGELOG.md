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
