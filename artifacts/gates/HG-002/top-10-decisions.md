# Gate HG-002 — Top 10 Decisions & Assumptions Summary

> Source: `docs/blueprint/00-README-and-index.md` Section 6 & `docs/blueprint/01-assumptions-and-open-questions.md` (`ASM-001`–`ASM-025`).

## Top 10 Decisions Requiring Confirmation
1. **Custom Build vs. Adopted Tool (`ADR-001`):** Build `AegisPM` custom rather than paying for Plane Enterprise / YouTrack or accepting weaker Slack isolation in Redmine/OpenProject.
2. **Primary Stack (`ADR-003`–`ADR-005`):** Python 3.12 (FastAPI + SQLAlchemy 2 + `uv`), React 19 + TypeScript (Vite), PostgreSQL 16 (zero Redis/RabbitMQ in MVP).
3. **Slack Connection Mode & Private Channels (`ADR-008`):** Outbound-only **Socket Mode** and **private Slack channels** per project (no shared public channels for confidential projects).
4. **Authentication for MVP (`ADR-010`, `ASM-006`):** Local email/password (Argon2id + sessions + PATs) in MVP; OIDC (Google Workspace / Entra ID) deferred to v1 behind `AuthProvider`.
5. **Project Invisibility Policy (`REQ-012`, `ASM-009`):** Non-members receive `404 Not Found` (zero leakage of project names, keys, or search counts) across all APIs, UI, and Slack.
6. **Non-Dev Project Support Scope (`REQ-022`, `ASM-004`):** 4 built-in templates in MVP (Software Scrum, Software Kanban, Design Review, General Digital/IT Ops) rather than arbitrary custom workflow graph builders.
7. **Time Tracking Exclusion from MVP (`REQ-044`):** Defer granular time-logging/timesheets to v1; story points + cycle-time metrics are in MVP.
8. **Email/SMTP Exclusion from MVP (`ASM-015`):** In-app + Slack alerts only in MVP (admin one-time reset links for password resets; optional SMTP relay in v1).
9. **Production Deployment Path (`ASM-013`, `HG-005`):** Single Ubuntu 24.04 LAN server running Docker Compose + Caddy internal HTTPS, deployed via agent SSH key (or fallback release tarball).
10. **Pilot Rollout & Dogfooding Policy (`13-roadmap-and-uat.md`):** 2-week pilot with 1 software sprint team + 1 non-dev team at M4, and dogfooding `AegisPM` (`AEGIS` project) from M3 exit onward.

## Key Logged Defaults (`ASM-001`–`ASM-025`)
- **Scale envelope (`ASM-003`):** 30–50 employees growing to 100, 10–25 active projects, 500–1,500 tickets/month, <= 25 MB/attachment.
- **Timezone & Domain (`ASM-016`, `ASM-017`):** UTC storage; default UI/org timezone `Asia/Kathmandu`; internal domain `https://pm.office.local` (or `https://<LAN_IP>`).
- **Session policy (`ASM-021`):** Max 10 concurrent sessions/user, 12h idle / 14d absolute expiry, instant revocation on deactivation.
- **Offline CI (`ASM-024`):** 100% offline automated tests against containerized Postgres + `tools/fake-slack`.
