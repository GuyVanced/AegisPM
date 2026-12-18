# 00 — README & Blueprint Index (`AegisPM`)

> **Primary Reader:** Antigravity Orchestrator and autonomous setup/coding agents.
> **Human Role:** Decision approval and credential provisioning strictly at declared Human Gates (`17-human-gates-and-approvals.md`).
> **Project Codename:** `AegisPM` (configurable via `APP_NAME`; locally hosted office project management system).
> **Blueprint Version:** `1.0.0` | **Status:** Ready for Gate `HG-002` Approval & Bootstrap Execution.

---

## 1. Executive Summary

`AegisPM` is a locally hosted, LAN-first project management application for an IT company office (30–50 employees growing to 100 over 24 months, 10–25 concurrent software and non-dev digital projects) [`ASSUMPTION: ASM-003`, `ASM-004`].

It solves two specific historical adoption failures [`ASSUMPTION: ASM-002`]:
1. **Tool bloat and slow UIs** that drive engineers and non-dev teams back to spreadsheets and Slack DMs.
2. **Noisy, cross-leaking Slack integrations** that cause employees to mute notifications and miss critical blockers.

### Core Architectural Decisions at a Glance
* **Build vs. Adopt (`ADR-001`):** **Custom Modular Monolith** (`RECOMMENDATION`). Self-hosted OSS tools fail either on strict deny-by-default project isolation + field/state RBAC without commercial paywalls (Plane CE, OpenProject CE) or on modern daily-driver UX and Socket Mode per-project isolated Slack routing (Redmine, Taiga, Kanboard). YouTrack is closed-source and commercial beyond 10 users.
* **Stack (`ADR-002`–`ADR-006`):** Python 3.12 + FastAPI + SQLAlchemy 2.0 + Alembic + `uv` (backend), TypeScript + React 19 + Vite + TanStack Query/Router + Tailwind CSS v4 + Radix UI (frontend), PostgreSQL 16 (relational data, full-text search, transactional outbox, job queue, and `LISTEN/NOTIFY` SSE — zero Redis/RabbitMQ in MVP).
* **Local Hosting & Slack Isolation (`ADR-008`, `ADR-009`):** Single-host Docker Compose v2 behind Caddy with an agent-generated internal CA. Slack connects via **Socket Mode** + Web API (zero inbound public ports; outbound HTTPS 443 only), backed by a transactional outbox and strict server-enforced per-project private channel bindings.
* **Agentic Execution (`12-agentic-harness.md`, `16-setup-runbook.md`):** Spec-driven vertical slices with hard automated verification gates (pytest, RBAC matrix suite, state-machine property tests, Vitest, Playwright E2E + visual/axe checks, `import-linter`). Development and CI run offline against a local `tools/fake-slack` server so the agent never stalls waiting for Slack credentials.

---

## 2. Source-of-Truth Hierarchy

When any conflict exists between documents or code, agents MUST resolve it strictly in this order:

1. **Human-Signed Approvals** (`docs/approvals/APPROVALS.md` and `17-human-gates-and-approvals.md`)
2. **Requirements** (`02-requirements.md`, IDs `REQ-001`–`REQ-085`, `NFR-001`–`NFR-020`)
3. **Domain, RBAC, State & Integration Specs** (`04`, `05`, `06`, `08`, `09`, `11`)
4. **Architecture Decision Records** (`07-architecture-and-adrs.md`, IDs `ADR-001`–`ADR-014`)
5. **Implementation Plans, Tasks & Code** (`tasks/`, `apps/`, `tests/`)

No agent may silently weaken a requirement, bypass an ADR, or delete/loosen a test to make CI pass. Conflicts must follow the Blocker Protocol in `12-agentic-harness.md`.

---

## 3. Claim & Traceability Conventions

Every non-trivial statement in this blueprint carries one of three epistemic labels:
* **`FACT`**: Verifiable technical behavior grounded in official vendor/standards documentation (cited inline).
* **`ASSUMPTION`**: Project/environment parameter not yet overridden by the human, logged with an ID (`ASM-xxx`) in `01-assumptions-and-open-questions.md`.
* **`RECOMMENDATION`**: Architectural, product, or process decision proposed by this blueprint (major ones backed by an `ADR-xxx`).

Every requirement carries a unique ID (`REQ-xxx` or `NFR-xxx`) traced forward as:
`REQ-xxx` -> `Spec Section` -> `TASK-xxx` -> `Code Path` -> `Test ID (pytest/Playwright)`

---

## 4. Complete File Index

| # | File Path | Purpose | Primary Owner Agent |
|---|---|---|---|
| 00 | `docs/blueprint/00-README-and-index.md` | Master index, hierarchy, self-audit, top 10 human confirmations | Orchestrator |
| 01 | `docs/blueprint/01-assumptions-and-open-questions.md` | Phase 0 defaults (`ASM-001`–`ASM-025`), agent capabilities, resolution rules | Orchestrator / Planner |
| 02 | `docs/blueprint/02-requirements.md` | 10 personas, competitor teardown, `REQ-001`–`REQ-085`, `NFR-001`–`NFR-020`, gaps | Planner / Architect |
| 03 | `docs/blueprint/03-build-vs-adopt.md` | Audit of 7 self-hosted PM platforms vs. custom build, decision matrix | Architect |
| 04 | `docs/blueprint/04-domain-and-data.md` | ERD, invariants, keys (`PROJ-123`), LexoRank, FTS, migrations, seed scripts | Backend / Architect |
| 05 | `docs/blueprint/05-rbac-and-auth.md` | Global + project RBAC matrix, PDP, field/state guards, auth, automated RBAC tests | Security / Backend |
| 06 | `docs/blueprint/06-state-and-workflows.md` | Ticket & sprint state machines, guards, rollover rules, client/server state sync | Backend / Frontend |
| 07 | `docs/blueprint/07-architecture-and-adrs.md` | Modular monolith boundaries, stack, Docker/Caddy IaC, API contract, `ADR-001`–`ADR-014` | Architect / Setup |
| 08 | `docs/blueprint/08-slack-integration.md` | Socket Mode, per-project isolation, outbox, retries/DLQ, manifest, `fake-slack` | Backend / Setup |
| 09 | `docs/blueprint/09-ux-ia-and-design-system.md` | IA, keyboard-first flows, design tokens, component states, anti-slop rules, UX gates | Frontend / UX Reviewer |
| 10 | `docs/blueprint/10-quality-and-observability.md` | Risk-based test pyramid, local/remote CI gates, OpenTelemetry, diagnostics, drills | QA / Setup |
| 11 | `docs/blueprint/11-security.md` | STRIDE threat model, OWASP ASVS L2 mapping, secrets, upload safety, abuse cases | Security Reviewer |
| 12 | `docs/blueprint/12-agentic-harness.md` | Repo layout, agent roles, spec-driven loop, compaction recovery, pitfalls memory | Orchestrator |
| 13 | `docs/blueprint/13-roadmap-and-uat.md` | Vertical-slice milestones (M0–M5), MVP definition, UAT scripts, adoption KPIs | Planner / QA |
| 14 | `docs/blueprint/14-onboarding-and-ops.md` | First-run CLI/wizard, templates, CSV importer, backups, upgrades, handover runbooks | Setup / Docs Keeper |
| 15 | `docs/blueprint/15-risk-register.md` | Technical, adoption, security, Slack, and agentic-delivery risk register | Orchestrator |
| 16 | `docs/blueprint/16-setup-runbook.md` | Ordered, idempotent, one-command agent setup plan, doctor, verification, rollback | Setup Agent |
| 17 | `docs/blueprint/17-human-gates-and-approvals.md` | Consolidated human gates (`HG-001`–`HG-006`), prepared packs, post-checks, fallbacks | Orchestrator / Human |
| — | `ANTIGRAVITY-BOOTSTRAP.md` | Ready-to-paste Antigravity orchestrator bootstrap prompt | Orchestrator |

---

## 5. Blueprint Self-Audit & Coverage Checklist

*Audit performed across all 19 deliverables (`00`–`17` + `ANTIGRAVITY-BOOTSTRAP.md`) against the Execution Model and Operating Rules.*

| Audit Dimension | Status | Verified Coverage & Specific File Anchors | Residual Flag / Action |
|---|---|---|---|
| **UI/UX & Anti-Slop** | PASS | Complete IA, 16 screens, keyboard/command-palette spec, custom Industrial Slate + Amber token system, zero emoji icons, automated Playwright screenshot + axe + token-lint gates (`09`). | Requires human visual sign-off at `HG-004`. |
| **Design System** | PASS | Coded CSS/Tailwind tokens, full component matrix across 8 states (empty, loading, partial, error, permission-denied, offline, conflict, success), dark mode, WCAG 2.2 AA (`09`). | None. |
| **Domain & Data** | PASS | 20+ entities, invariants, `PROJ-123` atomic counter, LexoRank, soft-delete, ETag/version optimistic concurrency, idempotency keys, Postgres FTS, deterministic seed CLI (`04`). | None. |
| **State & Workflows** | PASS | Explicit ticket & sprint FSMs with guards, forbidden transitions, rollover rules, TanStack Query + SSE invalidation + conflict recovery (`06`). | None. |
| **RBAC & Auth** | PASS | Global + project roles, complete Role x Resource x Action matrix, field/state guards, deny-by-default PDP returning 404 on hidden projects, automated matrix test generator (`05`). | OIDC deferred to v1 behind `AuthProvider` interface (`ASM-006`). |
| **Slack Isolation** | PASS | Socket Mode (zero inbound ports), encrypted per-project channel bindings, strict cross-project leak tests, transactional outbox, rate-limit backoff + DLQ, local `fake-slack` (`08`). | Slack workspace admin install required at `HG-003`. |
| **Observability** | PASS | Structured JSON logs with correlation IDs, OpenTelemetry traces/metrics, `/healthz` & `/readyz`, self-hosted error capture table + Sentry-compatible hook, Admin Diagnostics page, backup drills (`10`). | No external SaaS APM assumed; all local. |
| **Testing & Regression-Proofing** | PASS | Risk-based pyramid: unit, DB integration, OpenAPI contract, RBAC matrix, Hypothesis state-machine tests, Playwright E2E, visual diff, axe-core, migration up/down, `fake-slack`, `KNOWN_PITFALLS.md` (`10`, `12`). | Every bug fix requires a failing-first regression test enforced in CI. |
| **Scalability** | PASS | Explicit 100-user / 25-project / 100k-ticket envelope, bottleneck telemetry thresholds, documented scale-up path from Postgres queue/FTS to Redis/Meilisearch without API breaks (`07`). | None. |
| **Security** | PASS | STRIDE model, OWASP ASVS L2 checklist, Argon2id, secret encryption, magic-byte upload validation + sandboxed serving, per-role abuse cases (`11`). | Internal CA trust cert distribution is a one-time IT step at `HG-005`. |
| **Onboarding & UAT** | PASS | Non-interactive CLI + web wizard, 4 project templates, realistic seed project, CSV/Jira/Trello importer, persona UAT scripts, adoption KPIs (`13`, `14`). | Real employee UAT run by human at `HG-006`. |
| **Agentic Harness** | PASS | Strict repo layout, `AGENTS.md`, 9 specialized roles, spec-driven vertical slices, protected paths, compaction recovery, parallel worktree rules, dogfooding from M3 (`12`). | None. |
| **Agent-Executability Scan** | PASS | Zero manual human steps outside `HG-001`–`HG-006`; every setup step in `16` has exact command, expected output, verification check, and rollback; offline/sandbox workarounds defined (`16`, `17`). | If target LAN server blocks SSH from agent host, fallback tarball + `deploy.sh` activates automatically (`16`, `17`). |

---

## 6. Top 10 Decisions Requiring Personal Human Confirmation

Before signing Gate `HG-002`, confirm or override these 10 highest-leverage decisions:

1. **Custom Build vs. Adopted Tool (`ADR-001`):** Confirm building `AegisPM` custom rather than paying for Plane Enterprise / YouTrack or accepting weaker Slack isolation in Redmine/OpenProject.
2. **Primary Stack (`ADR-003`–`ADR-005`):** Confirm Python 3.12 (FastAPI + SQLAlchemy + `uv`), React 19 + TypeScript (Vite), and PostgreSQL 16 (with zero Redis/RabbitMQ in MVP).
3. **Slack Connection Mode & Private Channels (`ADR-008`):** Confirm outbound-only **Socket Mode** and enforcing **private Slack channels** per project (no shared public channels allowed for confidential projects).
4. **Authentication for MVP (`ADR-010`, `ASM-006`):** Confirm local email/password (Argon2id + optional TOTP) for MVP with OIDC (Google Workspace / Entra ID) deferred to v1.
5. **Project Invisibility Policy (`REQ-012`, `ASM-009`):** Confirm non-members receive `404 Not Found` (zero leakage of project names, keys, or search counts) across all APIs, UI, and Slack.
6. **Non-Dev Project Support Scope (`REQ-022`, `ASM-004`):** Confirm supporting 4 built-in templates in MVP (Software Scrum, Software Kanban, UI/UX Design Review, General Digital/IT Ops) rather than full custom workflow builders in MVP.
7. **Time Tracking Exclusion from MVP (`REQ-044`):** Confirm deferring granular time-logging/timesheets to v1 to avoid triggering employee surveillance resistance and adoption drop-off (story points + cycle-time metrics are in MVP).
8. **Email/SMTP Exclusion from MVP (`ASM-015`):** Confirm in-app + Slack as the sole MVP alert channels (password resets handled by admin one-time reset links in MVP; SMTP relay enabled as optional v1 config).
9. **Production Deployment Path (`ASM-013`, `HG-005`):** Confirm single Ubuntu 24.04 LAN server running Docker Compose + Caddy internal HTTPS, deployed via agent SSH key (or fallback release tarball).
10. **Pilot Rollout & Dogfooding Policy (`13-roadmap-and-uat.md`):** Confirm launching a 2-week pilot with 1 software sprint team + 1 non-dev team at Milestone 4, and dogfooding `AegisPM` to track its own v1 backlog from Milestone 3 onward.
