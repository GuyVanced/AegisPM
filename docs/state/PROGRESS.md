# AegisPM Progress Board

- **ACTIVE_MILESTONE:** `M4`
- **FORBIDDEN_HORIZON:** `[M5, v1, Later]`
- **Current Phase:** Milestone 3 Complete (`TASK-028`–`TASK-037` done); ready to decompose & execute Milestone 4 (Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut)
- **Pending Human Gate:** None (`HG-002` signed with cross-platform Windows + Linux deployment override; `HG-003` Slack tokens optional during M2–M3, `SLACK_MODE=fake` active; `HG-004` UAT Pilot Readiness at end of M4)

## Milestone Status
- [x] **M0** — Harness, Infrastructure & Walking Skeleton (`DONE`, commit `b20fc36`)
- [x] **M1** — Identity, RBAC PDP, Projects & Audit Spine (`DONE`, `TASK-001`–`TASK-015`, commit `2b0df19`)
- [x] **M2** — Tickets, FSM, Subtasks, Attachments, Search & My Work (`DONE`, `TASK-016`–`TASK-027`, commit `950a298`)
- [x] **M3** — Sprints, Real-Time Board, Bulk Actions & Isolated Slack (`DONE`, `TASK-028`–`TASK-037`)
- [ ] **M4** — Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut (`READY`)
- [ ] **M5** — Post-Pilot Hardening & v1 Enhancements (`LOCKED`)

## Port & Environment Notes
- Dev default ports configured in `.env.example`; `doctor.ps1` (`DOC-05`) detected host port `8000` in use and auto-shifted `AEGIS_API_PORT=18000` in `.env.local` (merged into `.env` by `init_secrets.py`).
