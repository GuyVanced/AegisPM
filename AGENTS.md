# AGENTS.md — AegisPM Autonomous Engineering Boot Protocol

> **Project:** `AegisPM` — Locally hosted, LAN-first project management system (`Python 3.12 / FastAPI / PostgreSQL 16` + `React 19 / TypeScript / Vite` + `Caddy` + `Slack Socket Mode`).
> **Source-of-Truth Hierarchy:** `docs/approvals/APPROVALS.md` > `docs/blueprint/02-requirements.md` > `docs/blueprint/04..11` > `docs/blueprint/07-architecture-and-adrs.md` > `tasks/` > `apps/` code.

## 1. Mandatory 4-Tier Context Boot Routine (L0 -> L1 -> L2 -> L3)

Every session and post-compaction recovery MUST boot in this exact order. **NEVER bulk-read `docs/blueprint/`.**

1. **L0 — Session Boot (~2k tokens):** Read ONLY:
   - `AGENTS.md` (this file)
   - `docs/state/PROGRESS.md` (check `ACTIVE_MILESTONE` and `FORBIDDEN_HORIZON`)
   - `docs/state/BLOCKERS.md`
   - Latest file in `docs/state/handoffs/`
   - Index table at top of `docs/state/KNOWN_PITFALLS.md`
   - `docs/state/CODE_MAP.md` (<150 lines — public service/PDP signatures, RBAC actions, routers, import-linter boundaries)
2. **L1 — Active Milestone Horizon (~3k tokens):** Read ONLY `docs/state/milestones/<ACTIVE_MILESTONE>-brief.md`. Strictly exclude `FORBIDDEN_HORIZON` milestones (`v1`, `Later`, future `M+1`).
3. **L2 — Active Task Packet (~2.5k tokens):** Read ONLY the single `tasks/active/TASK-xxx.md` (or next `tasks/backlog/TASK-xxx.md`) and follow its `Context Read Manifest` (exact `file:start-end` blueprint ranges are embedded directly — do not open `BLUEPRINT_MAP.yaml`).
4. **L3 — Surgical Blueprint Lookup:** Only if a task lacks an embedded blueprint range, query `docs/state/BLUEPRINT_MAP.yaml` with `Select-String`/`rg` (<=20 lines) to get `path:start-end` and read ONLY that line range.

## 2. Hard Read-Discipline & Module Hygiene Rules

- **NEVER call full-file `Read()`** on `BLUEPRINT_MAP.yaml`, `TRACEABILITY.csv`, `scripts/ci.*`, `pyproject.toml`, or `contracts/openapi.json` — use targeted search (`Select-String` / `rg`) returning `<= 20` lines unless directly editing that file.
- **250-Line Targeted-Slice Rule:** Any source file `> 250` lines MUST be searched by symbol/line first and read with explicit line ranges (`start..end`), never dumped in full.
- **300-Line Module Ceiling:** Keep new/edited service and UI modules `<= 300` lines; split into focused submodules before exceeding `350` lines.
- **Pre-Edit Discovery Budget:** Finish pre-edit discovery in `<= 6` targeted reads (`< 25k` total context before first edit).
- **End-of-Task Hygiene:** Run `uv run --directory apps/api python ../../scripts/gen_code_map.py`, run `pwsh -NoProfile -File .\scripts\ci.ps1`, and commit every completed `TASK-xxx` immediately after CI passes so `git status` stays clean.

## 3. Operating Mandates & Protected Paths

- **Human Only Approves (`HG-001`..`HG-006`):** Never ask the human to install deps, write configs, run preflight/migrations/seeds, or fix tooling. Wait only at declared gates in `docs/blueprint/17-human-gates-and-approvals.md`; continue unblocked tasks using `SLACK_MODE=fake` (`tools/fake-slack`).
- **Blocker Protocol:** After **3 distinct diagnostic hypotheses**, log `BLK-xxx` in `docs/state/BLOCKERS.md` and pivot immediately to the next independent task.
- **No Test/Gate Weakening:** Never skip, delete, or weaken tests, `mypy --strict`, `tsc`, `ruff`, `import-linter`, `eslint-plugin-boundaries`, RBAC matrix assertions, or `scripts/check_design_system.py`. Every bug fix requires a failing-first regression test + `docs/state/KNOWN_PITFALLS.md` entry.
- **Protected Paths (Security Reviewer Required):**
  - `apps/api/src/aegispm/rbac/**`
  - `apps/api/src/aegispm/identity/**`
  - `apps/api/alembic/versions/**`
  - `apps/api/src/aegispm/notifications/isolation*` & `outbox*`
  - `infra/docker-compose.prod.yml`, `infra/caddy/**`, `scripts/deploy.sh`
  - **`.agent/rules/**` is strictly read-only without explicit human approval.**

## 4. Standard Verification Commands

- **Preflight Doctor:** `pwsh -NoProfile -File .\scripts\doctor.ps1 -Strict` (or `./scripts/doctor.sh --strict`)
- **One-Command Bootstrap:** `pwsh -NoProfile -File .\scripts\bootstrap.ps1` (or `./scripts/bootstrap.sh`)
- **Regenerate Code Map:** `uv run --directory apps/api python ../../scripts/gen_code_map.py`
- **Full Local CI Parity:** `pwsh -NoProfile -File .\scripts\ci.ps1` (or `./scripts/ci.sh`)
- **Smoke Suite:** `uv run --directory apps/api python ../../scripts/smoke.py`
