# AegisPM Progress Board

- **ACTIVE_MILESTONE:** `M4` (`DONE` — awaiting Human Gates `HG-004` Visual Sign-Off, `HG-005` Prod Deploy, and `HG-006` Pilot UAT before unlocking `M5`)
- **FORBIDDEN_HORIZON:** `[M5, v1, Later]`
- **Current Phase:** Milestone 4 Complete (`TASK-038`–`TASK-047` done); 100% MVP requirements & NFRs (`M0`–`M4`) implemented and CI-verified; ready for Human Gate `HG-004` inspection (`artifacts/gates/HG-004/gallery.html`).
- **Pending Human Gate:** `HG-004` (UX/Visual Polish Sign-Off — pre-prepared in `artifacts/gates/HG-004/`), followed by `HG-005` (LAN Production Deploy — `artifacts/gates/HG-005/`) and `HG-006` (Pilot UAT Go-Live — `artifacts/gates/HG-006/`). (`HG-003` real Slack tokens remain optional until prod pilot cutover; `SLACK_MODE=fake` active locally.)

## Milestone Status
- [x] **M0** — Harness, Infrastructure & Walking Skeleton (`DONE`, commit `b20fc36`)
- [x] **M1** — Identity, RBAC PDP, Projects & Audit Spine (`DONE`, `TASK-001`–`TASK-015`, commit `2b0df19`)
- [x] **M2** — Tickets, FSM, Subtasks, Attachments, Search & My Work (`DONE`, `TASK-016`–`TASK-027`, commit `950a298`)
- [x] **M3** — Sprints, Real-Time Board, Bulk Actions & Isolated Slack (`DONE`, `TASK-028`–`TASK-037`, commit `02fbdaf`)
- [x] **M4** — Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut (`DONE`, `TASK-038`–`TASK-047`)
- [ ] **M5** — Post-Pilot Hardening & v1 Enhancements (`LOCKED` until `HG-004`–`HG-006` signed)

## Port & Environment Notes
- Dev default ports configured in `.env.example`; `doctor.ps1` (`DOC-05`) detected host port `8000` in use and auto-shifted `AEGIS_API_PORT=18000` in `.env.local` (merged into `.env` by `init_secrets.py`).
- Live local preview running at `https://127.0.0.1:8443` (Caddy TLS) and `http://127.0.0.1:18000` (API).
