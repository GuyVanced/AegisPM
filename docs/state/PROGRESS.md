# AegisPM Progress Board

- **ACTIVE_MILESTONE:** `M0` (Complete; awaiting `HG-002` sign-off to advance to `M1`)
- **FORBIDDEN_HORIZON:** `[M1, M2, M3, M4, M5, v1, Later]`
- **Current Phase:** Milestone 0 Verified & Packaged; Gate `HG-002` Surfaced
- **Pending Human Gate:** `HG-002` (`artifacts/gates/HG-002/HG-002-pack.md`)

## Milestone Status
- [x] **M0** — Harness, Infrastructure & Walking Skeleton (`DONE`, verified by `bootstrap.ps1` + `ci.ps1` + `smoke.py`)
- [ ] **M1** — Identity, RBAC PDP, Projects & Audit Spine (`READY_FOR_HG-002_SIGN_OFF`: `TASK-001`..`TASK-015` in `tasks/backlog/`)
- [ ] **M2** — Tickets, FSM, Subtasks, Attachments, Search & My Work (`LOCKED`)
- [ ] **M3** — Sprints, Real-Time Board, Bulk Actions & Isolated Slack (`LOCKED`)
- [ ] **M4** — Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut (`LOCKED`)
- [ ] **M5** — Post-Pilot Hardening & v1 Enhancements (`LOCKED`)

## Port & Environment Notes
- Dev default ports configured in `.env.example`; `doctor.ps1` (`DOC-05`) detected host port `8000` in use and auto-shifted `AEGIS_API_PORT=18000` in `.env.local` (merged into `.env` by `init_secrets.py`).
