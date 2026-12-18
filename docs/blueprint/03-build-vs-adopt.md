# 03 — Build vs. Adopt Audit

> **Objective:** Honestly evaluate current self-hostable project management platforms against `AegisPM`'s hard constraints before recommending a custom build. Building custom is ONLY justified if existing tools fail mandatory invariants or cost more to bend and maintain than owning a small, focused modular monolith.

---

## 1. Hard Evaluation Criteria (Weighted by Failure Risk)

1. **Strict Per-Project Slack Isolation (25%):** Outbound-only LAN operation (Socket Mode or outbound webhook without inbound public URLs), strict private channel isolation per project, transactional outbox/resilience, curated low-noise events.
2. **RBAC Depth & Project Invisibility (20%):** Deny-by-default project isolation, project-scoped roles, state/field-level guards (e.g., QA approval gate), immutable audit logs without commercial paywalls.
3. **Daily-Driver UX & Multi-Team Fit (20%):** Fast keyboard-first UI for devs + clean Kanban/approval UX for non-dev teams without Jira-style config bloat (`ASM-002`).
4. **Local Self-Hosting & Resource Footprint (15%):** Single-host Docker Compose on 16 GB RAM Ubuntu LAN server, simple backups, low operational moving parts (`ASM-005`).
5. **Unattended Agent Setup & Customization Cost (10%):** Ability for Antigravity agent to configure, seed, test, customize, and maintain cleanly via code/CLI without brittle UI clicking or fragile third-party plugins.
6. **24-Month TCO & Maintenance Weight (10%):** License cost at 50–100 users (`ASM-003`) + weekly engineering maintenance within 2–4 hrs/week (`ASM-001`).

---

## 2. Candidate Evaluation

*Tool capabilities below reflect documented product features (`FACT`, per official vendor documentation/open-source repositories as of 2026) evaluated against our logged assumptions (`ASM-001`–`ASM-015`).*

### 2.1 Plane (Community Edition, Self-Hosted)
* **Profile (`FACT`):** Modern open-source Linear-inspired PM tool (Django + Next.js + PostgreSQL + Redis + RabbitMQ + MinIO; AGPLv3/mixed commercial licensing).
* **Strengths:** Fast modern UI; Cycles (sprints), Modules, Views, and Kanban feel great for dev and digital teams; official Docker Compose setup.
* **Critical Gaps:**
  * **Paywalled Governance:** Fine-grained custom roles, advanced RBAC, audit logs, and enterprise integrations sit behind commercial paid tiers (Plane One/Pro/Business). Community Edition only offers coarse workspace/project roles (Admin, Member, Guest).
  * **Slack Isolation:** Native Slack integration in CE is workspace-oriented and lacks strict server-enforced Socket Mode + transactional outbox + per-project isolated channel/credential guarantees without custom patching.
  * **Operational Weight:** Runs 8+ containers (API, worker, beat, web, space, admin, Postgres, Redis, RabbitMQ, MinIO) and has a history of fast-moving schema/compose changes that increase upgrade risk on a 2–4 hr/week maintenance budget.

### 2.2 OpenProject (Community Edition)
* **Profile (`FACT`):** Mature open-source Ruby on Rails + Angular + PostgreSQL PM suite (GPLv3).
* **Strengths:** Strong RBAC (custom roles, workflow transitions per role), solid PostgreSQL backend, mature audit/enterprise history, official Docker deployment.
* **Critical Gaps:**
  * **Adoption Risk (`ASM-002`):** Heavy, form-dense traditional enterprise UX; slow keyboard workflow; feels closer to classic Jira/Redmine than a fast daily driver.
  * **Commercial Feature Gates:** Agile Boards (action boards, status/assignee boards beyond basic), custom actions, and several reporting/SSO features require Enterprise add-on licensing per user.
  * **Slack:** Relies on community plugins or basic outgoing webhooks with no native Socket Mode, outbox, or strict per-project isolation verification.

### 2.3 Redmine
* **Profile (`FACT`):** Battle-tested open-source Ruby on Rails + PostgreSQL/MySQL issue tracker (GPLv2).
* **Strengths:** Deepest free RBAC and role-based workflow transitions of any OSS tool; lightweight footprint; rock-solid stability.
* **Critical Gaps:**
  * **Severe UX / Adoption Failure (`ASM-002`):** Dated 2010s web UI with no native fast Kanban board, no modern keyboard command palette, and poor UX for UI/UX designers and non-dev teams. Teams routinely abandon Redmine for Trello/Slack within weeks.
  * **Plugin Fragility:** Adding Agile boards, modern themes, and Slack integration requires stacking third-party plugins that frequently break across Redmine minor upgrades.

### 2.4 Taiga
* **Profile (`FACT`):** Open-source Agile Scrum/Kanban platform (Django + Angular + PostgreSQL + RabbitMQ; MPL 2.0).
* **Strengths:** Clean Scrum + Kanban separation; genuinely friendly for mixed dev and design teams; self-hostable via Docker.
* **Critical Gaps:**
  * **Maintenance Momentum:** Development pace on Taiga v6 has been slow relative to modern ecosystems; Angular frontend is aging.
  * **RBAC & Audit Depth:** Lacks field/state-level transition guards and immutable compliance-grade audit logs.
  * **Slack Integration:** Basic webhook plugin only; lacks Socket Mode, transactional outbox, digest scheduling, and strict cross-project isolation testing.

### 2.5 Kanboard
* **Profile (`FACT`):** Ultra-minimal open-source PHP Kanban board (MIT license; SQLite/PostgreSQL).
* **Strengths:** Tiny footprint (<100 MB RAM), easy Docker deployment, simple plugin model.
* **Critical Gaps:**
  * **Scope Mismatch:** No native Sprints, Epics, velocity/burndown reporting, rich RBAC state guards, or modern multi-team UX. Extending it to meet `REQ-031`–`REQ-075` means rewriting half the application in PHP.

### 2.6 YouTrack (JetBrains, Self-Hosted)
* **Profile (`FACT`):** Commercial Java-based issue tracker with self-hosted Docker option; free for up to 10 users, paid per-user licensing thereafter.
* **Strengths:** Best-in-class keyboard-first UX, powerful JS workflow scripting, strong RBAC, Agile boards, time/reporting.
* **Critical Gaps:**
  * **Licensing Cost at 50–100 Users (`ASM-003`):** Exceeds the 10-user free tier immediately; recurring per-seat commercial licensing conflicts with building an owned internal asset.
  * **Closed Source:** Antigravity cannot inspect/modify core behavior, enforce custom database-level Slack isolation invariants, or embed custom internal diagnostics cleanly.

### 2.7 Vikunja / Focalboard (Mattermost)
* **Profile (`FACT`):** Lightweight open-source task/board tools (Go + Vue/React).
* **Strengths:** Fast, clean, easy single-container local hosting.
* **Critical Gaps:** Personal/small-team task managers, not software lifecycle platforms — lack Sprint planning/rollover, velocity/burndown, QA state guards, audit trails, and isolated per-project Slack routing.

---

## 3. Weighted Decision Matrix

*Scale: 1 (Fails hard requirement) to 5 (Exceeds requirement). Weighted max = 5.00.*

| Option | Slack Isolation (25%) | RBAC & Audit (20%) | UX & Multi-Team (20%) | Local Ops Footprint (15%) | Agent Setup & Extensibility (10%) | 24-Mo TCO / Maint (10%) | **Weighted Score** | Verdict |
|---|---|---|---|---|---|---|---|---|
| **Custom Build (`AegisPM`)** | **5** (Socket Mode + Outbox + DB isolation) | **5** (Exact PDP + automated matrix) | **5** (Linear-grade + non-dev templates) | **5** (5 lean containers, 1 DB) | **5** (100% agent-authored & tested) | **3** (Owned code; offset by harness) | **4.80** | **SELECT** |
| **YouTrack (Self-Hosted)** | 3 (Workflow scripts; no native outbox/isolation proof) | 4 (Strong, closed internals) | 5 (Excellent keyboard UX) | 3 (JVM RAM heavy) | 2 (Closed source, UI config) | 2 (Paid seats for 50–100 users) | **3.35** | Reject (Cost + Closed) |
| **Plane CE** | 2 (Basic CE Slack; no strict isolation) | 2 (Granular RBAC/audit paywalled) | 5 (Great modern UI) | 2 (8+ containers: Redis+RMQ+MinIO) | 3 (Open source, heavy fork drift) | 3 (Upgrade churn risk) | **2.75** | Reject (Paywall + Bloat) |
| **OpenProject CE** | 2 (Plugin/webhook only) | 4 (Strong RBAC; some features paid) | 2 (Heavy UI, slow daily flow) | 3 (Moderate Rails stack) | 3 (API good, UI config heavy) | 3 (Enterprise upsell friction) | **2.70** | Reject (UX + Paywall) |
| **Redmine** | 2 (Fragile 3rd-party plugins) | 5 (Deep free RBAC) | 1 (High abandonment risk) | 4 (Lightweight) | 2 (Fragile plugin upgrades) | 3 (Plugin breakage) | **2.70** | Reject (UX failure) |
| **Taiga** | 2 (Legacy webhooks) | 2 (No state guards/audit) | 4 (Nice Scrum/Kanban) | 3 (RMQ + multi-container) | 2 (Aging Angular codebase) | 2 (Low upstream momentum) | **2.50** | Reject (RBAC + Slack) |
| **Kanboard** | 1 (Basic plugin) | 2 (Coarse roles) | 2 (Too barebones) | 5 (Tiny footprint) | 2 (PHP plugin limits) | 4 (Low ops) | **2.35** | Reject (Missing Sprints) |

---

## 4. Honest Recommendation & Revisit Conditions (`ADR-001` Preview)

* **Recommendation:** **Build Custom (`AegisPM`) as a lean, single-database Modular Monolith.**
* **Why Custom Wins *Specifically Here* (and When It Wouldn't):**
  * Usually, building a custom PM tool is a trap because teams underestimate maintenance and drift into rebuilding Jira.
  * Here, **two hard constraints eliminate the OSS field**: (1) strict, verifiable **per-project Slack channel isolation over an inbound-blocked LAN** (Socket Mode + transactional outbox + noise suppression), and (2) **deny-by-default RBAC with state-level guards and immutable audit logs** without per-seat commercial paywalls for 50–100 employees.
  * Forking Plane CE or OpenProject to rip out paywalls and re-engineer Slack/RBAC internals creates worse maintenance burden (permanent merge conflicts against 8-container upstream monoliths) than owning a clean, ~15–20k LOC FastAPI + React + Postgres codebase protected by an automated Antigravity harness and strict scope discipline.
* **Guardrails to Prevent the Custom-Build Trap:**
  1. **Zero feature creep:** Strictly enforce MVP MoSCoW (`02-requirements.md`); say NO to custom workflow graph builders, embedded wikis, Gantt charts, and time-tracking in MVP.
  2. **Single-database simplicity:** PostgreSQL 16 handles storage, FTS, job queue, outbox, and SSE `LISTEN/NOTIFY` — zero Redis/RabbitMQ/Elasticsearch ops in MVP.
  3. **Dogfooding & Regression Lock:** From Milestone 3 onward, `AegisPM` manages its own development, and every bug permanently adds a regression test.
* **Conditions to Revisit (Switch to Adopt):**
  * If company approves commercial budget for **YouTrack Server** (50–100 seats) or **Plane Enterprise**, AND accepts relaxing strict outbox/Socket-Mode Slack guarantees (or building a thin sidecar relay service).
  * If internal engineering maintenance allocation drops to **0 hours/week** permanently.
