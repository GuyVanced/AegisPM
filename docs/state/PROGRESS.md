# AegisPM Progress Board

- **ACTIVE_MILESTONE:** `M1` (Complete — ready to compile `M2-brief.md` and decompose M2 tasks)
- **FORBIDDEN_HORIZON:** `[M2, M3, M4, M5, v1, Later]`
- **Current Phase:** Milestone 1 Verified & Complete (`TASK-001`–`TASK-015` in `tasks/done/`)
- **Pending Human Gate:** None (`HG-002` signed with cross-platform Windows + Linux deployment override)

## Milestone Status
- [x] **M0** — Harness, Infrastructure & Walking Skeleton (`DONE`, commit `b20fc36`)
- [x] **M1** — Identity, RBAC PDP, Projects & Audit Spine (`DONE`, `TASK-001`–`TASK-015`)
- [ ] **M2** — Tickets, FSM, Subtasks, Attachments, Search & My Work (`NEXT`)
- [ ] **M3** — Sprints, Real-Time Board, Bulk Actions & Isolated Slack (`LOCKED`)
- [ ] **M4** — Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut (`LOCKED`)
- [ ] **M5** — Post-Pilot Hardening & v1 Enhancements (`LOCKED`)

## Port & Environment Notes
- Dev default ports configured in `.env.example`; `doctor.ps1` (`DOC-05`) detected host port `8000` in use and auto-shifted `AEGIS_API_PORT=18000` in `.env.local` (merged into `.env` by `init_secrets.py`).
