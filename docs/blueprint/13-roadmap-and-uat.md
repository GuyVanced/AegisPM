# 13 — Vertical-Slice Delivery Roadmap, Pilot Rollout & UAT Plan

> **Traces to:** `ASM-004`, `ASM-011`, `REQ-001`–`REQ-085`, `NFR-019`, `HG-002`–`HG-006`.
> **Target Timeline (`ASM-011`):** 5 weeks to MVP Pilot Launch (Milestones M0–M4) + 2 weeks Pilot UAT & Hardening before office-wide rollout (M5).

---

## 1. Vertical-Slice Milestones (M0–M5)

Every milestone delivers runnable, CI-verified vertical slices — never "backend-only month 1, frontend month 2."

### Milestone 0 — Harness, Infrastructure & Vertical Walking Skeleton (Week 1, Days 1–3)
* **Deliverables:** Repo layout, `AGENTS.md`, `.agent/rules/`, `scripts/doctor`, `scripts/bootstrap`, `scripts/ci.sh`, Docker Compose (`postgres`, `api`, `worker`, `caddy`, `fake-slack`), Caddy internal TLS, Alembic baseline `0001`, OpenAPI -> TS codegen pipeline, `/healthz` & `/readyz`, React 19 Industrial Slate token shell + `/login` stub, `check_design_system.py`.
* **Exit Gate:** Fresh-clone `./scripts/bootstrap.sh` exits `0`; `./scripts/ci.sh` passes end-to-end; **Gate `HG-001`** (if Docker missing) & **Gate `HG-002`** (Blueprint Sign-Off) recorded.

### Milestone 1 — Identity, RBAC PDP, Projects & Audit Spine (Week 1–2)
* **Requirements Covered:** `REQ-001`–`REQ-006`, `REQ-008`, `REQ-010`–`REQ-019`, `REQ-021`–`REQ-026`, `REQ-029`, `REQ-030`, `REQ-078`, `REQ-082`, `REQ-085`.
* **Vertical Slices:** Local Argon2id login + lockout + sessions + PATs; CLI `bootstrap-admin` & `seed`; centralized PDP + static route-auth coverage gate; Project CRUD with 4 templates (`Scrum`, `Kanban`, `Design`, `Ops`); Project Members & Roles UI; immutable `audit_events` + Audit Log viewer; Deactivate User + Reassign Work flow.
* **Exit Gate:** 300+ cell automated RBAC matrix test green (`REQ-019`); zero 404-leakage failures; migration up/down/up green.

### Milestone 2 — Tickets, FSM, Subtasks, Attachments, Search & My Work (Week 2–3)
* **Requirements Covered:** `REQ-031`–`REQ-040`, `REQ-042`, `REQ-043`, `REQ-046`, `REQ-064`, `REQ-066`–`REQ-069`, `REQ-083`.
* **Vertical Slices:** Atomic `PROJ-123` ticket creation (`C` quick modal), inline detail editor, Ticket FSM with QA gate & blocker reasons, Hypothesis FSM property tests, optimistic `version`/`409` conflict banner, subtasks, typed links, Markdown comments with member-scoped `@mention`, magic-byte validated attachments, Postgres FTS global search + `Cmd/Ctrl+K` command palette, URL-as-state filters, Saved Views, My Work home, In-App Inbox.
* **Exit Gate:** Hypothesis 50-step FSM fuzzing green; Playwright E2E conflict & keyboard-only creation tests green.

### Milestone 3 — Sprints, Real-Time Board, Bulk Actions & Isolated Slack (Week 3–4)
* **Requirements Covered:** `REQ-047`–`REQ-054`, `REQ-056`–`REQ-063`.
* **Vertical Slices:** Sprint lifecycle (`Planned` -> `Active` -> `Completed` atomic rollover + frozen snapshot), Split-pane Sprint Planning, Drag-and-drop + keyboard-accessible (`M`) Board with LexoRank and swimlanes, Non-dev Kanban clean chrome (`REQ-054`), SSE real-time board/inbox sync, Bulk actions, Transactional Outbox + Worker + `SlackChannel` + `fake-slack` isolation/chaos suite + Project Slack Settings + Delivery Log & Replay.
* **Exit Gate:** Zero cross-project leaks across `fake-slack` fuzz & outage chaos suite (`NFR-006`, `NFR-007`); **Gate `HG-003`** (Slack Workspace Install & Live Verification) ready; **Dogfooding begins** (`AEGIS` project active).

### Milestone 4 — Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut (Week 4–5)
* **Requirements Covered:** `REQ-070`–`REQ-076`, `REQ-079`–`REQ-081`, `NFR-001`–`NFR-020`.
* **Vertical Slices:** Sprint Burndown, Velocity, Cycle-Time/Aging, Team Workload, Org Portfolio Dashboard, CSV/JSON sanitized export, CSV/Jira/Trello dry-run & execution importer, Admin Diagnostics page, encrypted `backup.sh` + `restore-verify.sh` drill, full 16-screen light/dark Playwright screenshot & axe-core pass, k6/Locust load test (100k seeded tickets).
* **Exit Gate (MVP Complete):** 100% MVP `TRACEABILITY.csv` coverage; **Gate `HG-004`** (UX/Visual Sign-Off) + **Gate `HG-005`** (LAN Production Deploy) + **Gate `HG-006`** (Pilot UAT Launch).

### Milestone 5 — Post-Pilot Hardening & v1 Enhancements (Week 6–8, Tracked via Dogfooding)
* **Requirements Covered:** `REQ-007` (TOTP MFA), `REQ-009` (OIDC SSO), `REQ-027` (Custom templates), `REQ-028` (Teams), `REQ-041` (Move ticket with key alias), `REQ-044` (Optional time tracking), `REQ-045` (Typed custom fields <=10), `REQ-065` (`/aegis` Slack slash commands), `REQ-077` (Full JSON project export), `REQ-084` (Outbound signed webhooks), optional SMTP email channel.
* **Prioritization:** Driven directly by empirical feedback captured during the 2-week Pilot UAT.

---

## 2. Precise MVP Definition (Pilot Go-Live Boundary)

The MVP is strictly shippable when ALL of the following are true:
1. Two real pilot teams (1 Software Scrum project + 1 Non-Dev Design/Ops Kanban project) can run their full daily workflow inside `AegisPM` on office LAN HTTPS without touching spreadsheets or Jira.
2. Each pilot project posts high-signal alerts strictly to its own private Slack channel with zero cross-project leakage and verified outage recovery.
3. All `MVP`-tagged `REQ-xxx` and all `NFR-001`–`NFR-020` pass automated CI gates (`./scripts/ci.sh` = exit 0).
4. Automated daily encrypted backup + verified ephemeral restore drill have passed on the target production host.
5. Gates `HG-002`, `HG-003`, `HG-004`, `HG-005` are signed in `docs/approvals/APPROVALS.md`.

---

## 3. Pilot Rollout & Feedback Loop

1. **Pilot Cohort (2 Weeks):**
   * **Team A (Software Engineering — Scrum):** 6–10 people (1 PM/Lead, 4–6 Devs, 1–2 QA) running 1 full 2-week sprint on `AegisPM` (active backlog imported from existing CSV/tool by Setup Agent).
   * **Team B (Design or IT/Client Ops — Kanban):** 3–5 people running non-dev Kanban without sprint jargon.
2. **Feedback Capture (Zero Friction):**
   * Dedicated in-app feedback shortcut (`? -> Report Feedback`) or `#aegis-pilot-feedback` Slack channel routed strictly to the maintainer.
   * Mid-pilot 15-minute pulse check (Day 5) + End-of-pilot retrospective (Day 10) using agent-prepared scorecards.
3. **Rapid Iteration:** P0/P1 defects discovered in pilot are triaged into `AEGIS` dogfood project, fixed via the Antigravity bugfix loop (failing regression test + `KNOWN_PITFALLS.md` update), and deployed via zero-surprise `scripts/deploy.sh` during lunch/after-hours window.

---

## 4. User Acceptance Testing (UAT) Plan (`HG-006`)

The QA Agent prepares the isolated UAT Compose stack (`uat.office.local` or staging port), seeds realistic data (`aegis-cli seed --profile=uat`), and generates `docs/uat/UAT-PACK.md` + per-persona scripts below. The human facilitates sessions and signs off `HG-006`.

### 4.1 Module Acceptance Criteria
| Module | Pass Criteria (Must Be 100% Verified) |
|---|---|
| **Auth & RBAC** | Deactivating a user revokes access within 5s and prompts ticket reassignment; non-member searching known secret project title receives 0 hits and `404` on direct URL; `CONTRIBUTOR` blocked from closing QA-gated ticket. |
| **Core Tickets & Board** | Ticket creation takes <= 15s (<= 90s for first-time user); drag-and-drop and keyboard move (`M`) reflect on a second open browser within 1s via SSE; concurrent edit triggers non-destructive `409` conflict banner. |
| **Sprints & Reports** | Completing Sprint 14 rolls incomplete tickets to Sprint 15 atomically and freezes Sprint 14 Velocity & Burndown snapshots matching manual spot-check. |
| **Slack Isolation** | Blocking a ticket in `CORE` posts to `#proj-core-private` within 5s and produces **0** messages in `#proj-des-private`; stopping Slack connectivity does not slow ticket creation, and alerts drain when restored. |
| **Non-Dev Flow** | Designer/Ops member sees zero Sprint/Story-Point controls on `DES`/`OPS` boards and completes an approval transition smoothly. |
| **Import / Export / Admin** | Dry-run CSV import catches malformed rows clearly; re-running import creates 0 duplicates; CSV export neutralizes `=1+1` formula test cell; Admin Diagnostics displays green DB/Worker/Slack/Backup status. |

### 4.2 Persona UAT Test Scripts (Executed by 5 Real Employees)
1. **Script UAT-DEV (Developer, 15 min):** Log in -> press `C` to create bug ticket -> move to `In Progress` via keyboard `S` -> add subtask & screenshot -> mark `Blocked` with reason (verify Slack alert in own channel only) -> unblock -> move to `In Review` -> attempt direct move to `Done` (confirm clear permission feedback).
2. **Script UAT-QA (QA Engineer, 15 min):** Open saved `QA Queue` view -> open `In Review` ticket -> reject back to `In Progress` with comment -> verify dev comment -> approve to `Done` -> reopen `Done` ticket with reason -> export QA view to CSV.
3. **Script UAT-PM (PM / Scrum Master, 20 min):** Groom backlog via drag-and-drop -> bulk-assign 3 tickets -> plan & start Sprint -> simulate mid-sprint scope addition -> inspect Burndown & Workload -> complete Sprint rolling incomplete items to next sprint -> inspect Slack summary.
4. **Script UAT-NONDEV (Designer / Ops, 15 min):** Open `DES` Kanban board -> verify zero Scrum clutter -> create deliverable with due date & Figma link -> move through `Design Review` -> `Approved` -> copy filtered URL and open in second tab -> confirm exact view reproduces.
5. **Script UAT-ADMIN (System Admin, 15 min):** Create new user & hand off one-time setup link -> bind private Slack channel & click Test Alert -> attempt to bind same channel to second project (confirm `409` rejection) -> deactivate test user & reassign open ticket -> inspect Audit Log diff & Diagnostics backup status.

### 4.3 Sign-Off Criteria & 30-Day Post-Launch Adoption Metrics
* **UAT Go-Live Sign-Off (`HG-006`):** 0 unresolved P0/P1 defects; >= 90% task completion rate across the 5 employee UAT sessions without facilitator rescue; verified backup/restore pass on prod host.
* **Adoption KPIs (Measured Locally via Read-Only SQL Query / Diagnostics — Zero External Analytics):**
  * **Onboarding Speed (`NFR-019`):** Median time to create first ticket <= 90 seconds.
  * **Weekly Active Users (WAU):** >= 80% of onboarded pilot team members active >= 4 days/week by Week 2.
  * **Slack Signal Ratio:** < 15% of employees muting their project Slack channel after 30 days (baseline failure mode in `ASM-002`).
  * **Ticket Hygiene:** >= 85% of active sprint tickets updated within last 5 business days (proving teams are updating `AegisPM` rather than drifting back to Slack DMs).
