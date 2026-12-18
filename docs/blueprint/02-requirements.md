# 02 — Requirements Audit, Personas, Competitor Teardown & Gap Analysis

> **Traceability Rule:** Every requirement ID (`REQ-001`–`REQ-085`, `NFR-001`–`NFR-020`) is referenced by specs (`04`–`11`), implementation tasks (`12`), UAT scripts (`13`), and automated test assertions (`10`).
> **MoSCoW Legend:** `MVP` (Milestone 1–4 pilot launch) | `v1` (Post-pilot office hardening, Milestone 5) | `Later` (v2+ backlog, out of current implementation scope).

---

## 1. Personas & Role Profiles

Every persona maps to one or more RBAC roles defined in `05-rbac-and-auth.md`.

### P1. Software Developer (`PROJECT_CONTRIBUTOR`)
* **Jobs-to-be-Done:** Grab the next highest-priority sprint ticket, update status in <2 seconds without touching a mouse, link PRs/branches, flag blockers to the right channel without spamming everyone.
* **Daily Workflow:** Opens "My Work" -> scans assigned tickets -> moves ticket `In Progress` via keyboard (`S` -> `I`) -> posts technical update/PR link -> moves to `In Review`.
* **Pain Points:** 15-field ticket creation forms, laggy boards, Slack channels flooded with minor label edits, stale tickets assigned to people on leave.
* **Must NEVER Be Able To:** View projects they are not a member of; modify project RBAC or Slack bindings; delete other users' tickets/comments; close/archive sprints; access org audit logs.

### P2. QA / Test Engineer (`QA_REVIEWER`)
* **Jobs-to-be-Done:** Filter all tickets in `In Review` / `QA Ready`, verify acceptance criteria, attach bug screenshots/logs, transition tickets to `Done` or reject back to `In Progress` with mandatory failure reason.
* **Daily Workflow:** Uses saved view `QA Queue` -> tests ticket -> either approves (`Done`) or reopens with linked Bug ticket and repro steps.
* **Pain Points:** Tickets reaching QA without acceptance criteria or environment details; developers silently marking unverified tickets `Done`.
* **Must NEVER Be Able To:** Alter project Slack tokens/settings; delete audit events; bulk-delete backlog tickets; view non-member projects.

### P3. UI/UX Designer (`PROJECT_CONTRIBUTOR` — Design Template)
* **Jobs-to-be-Done:** Track design tasks from `Brief` -> `Exploring` -> `Design Review` -> `Approved` -> `Handed Off`, attach Figma links/PNG mockups, collect sign-off from PM/Dev without sprint story-point theater.
* **Daily Workflow:** Opens Design Kanban board -> updates mockup link -> mentions PM/FE lead -> tracks revision requests cleanly.
* **Pain Points:** Being forced into rigid Scrum sprint velocities when design runs ahead of dev; losing design feedback across Slack threads.
* **Must NEVER Be Able To:** Override engineering sprint locks; view confidential projects they aren't assigned to; manage org users.

### P4. Project Manager / Scrum Master (`PROJECT_LEAD`)
* **Jobs-to-be-Done:** Groom backlog, plan and start/complete sprints, handle rollover cleanly, balance workload, spot blocked/overdue items early, configure project Slack digest rules, export progress reports.
* **Daily Workflow:** Morning check on Project Overview & Blocked items -> runs standup from Board grouped by Assignee -> plans next sprint -> sends weekly report snapshot.
* **Pain Points:** Manual sprint rollover copying; chasing developers for status updates; building weekly status decks in spreadsheets.
* **Must NEVER Be Able To:** Read or bind Slack channels belonging to another project; promote themselves to `ORG_ADMIN`; alter system-wide auth/security settings or purge audit logs.

### P5. Tech Lead / Engineering Lead (`PROJECT_LEAD`)
* **Jobs-to-be-Done:** Break epics into technical tickets/subtasks, define dependencies (`blocks` / `blocked_by`), enforce `In Review` -> `QA` gates, monitor cycle time and scope creep mid-sprint.
* **Daily Workflow:** Reviews `Blocked` tickets and sprint scope changes -> triages incoming bugs -> adjusts priorities via drag-and-drop.
* **Pain Points:** Invisible mid-sprint scope additions; hidden dependencies causing blocked devs; slow search when hunting old bug context.
* **Must NEVER Be Able To:** Bypass project isolation boundaries; delete audit history; access unrelated client projects.

### P6. DevOps / Infrastructure Engineer (`PROJECT_CONTRIBUTOR` or `PROJECT_ADMIN` on Ops project)
* **Jobs-to-be-Done:** Track infra/deployment tickets alongside incident/maintenance requests, consume webhook/API events for CI/CD integration, monitor system health and backups.
* **Daily Workflow:** Triages `IT/Ops` Kanban queue -> uses Personal Access Token (PAT) for CLI/scripted ticket updates -> checks Admin Diagnostics (if granted `ORG_ADMIN`).
* **Pain Points:** Manual UI clicks for repetitive ops tickets; opaque system failures with no health metrics or restore tests.
* **Must NEVER Be Able To:** (Unless also `ORG_ADMIN`) view non-member project tickets or change org-wide RBAC.

### P7. Executive / Leadership (`ORG_AUDITOR` or `PROJECT_VIEWER`)
* **Jobs-to-be-Done:** See cross-project health (on-track, at-risk, blocked count, velocity trends, workload distribution) across projects they are authorized to view, without micromanaging ticket chatter.
* **Daily Workflow:** Opens Org/Portfolio Dashboard once or twice weekly -> drills into red/blocked milestones -> exports CSV/PDF summary.
* **Pain Points:** Asking PMs for manual status slides; tools that require 6 clicks to see whether a project is slipping.
* **Must NEVER Be Able To:** Accidentally drag/mutate tickets or sprint states; see confidential projects they lack explicit membership/auditor access to; alter Slack configs.

### P8. Client-Facing Account / Delivery Manager (`PROJECT_LEAD` or `PROJECT_VIEWER`)
* **Jobs-to-be-Done:** Track milestone progress, log client change requests as structured tickets, filter internal-only technical chatter from milestone deliverables, export clean status reports.
* **Daily Workflow:** Checks milestone progress -> creates prioritized client requests -> monitors overdue dates.
* **Pain Points:** Accidentally leaking internal engineering notes or cross-client project names during screen shares.
* **Must NEVER Be Able To:** View projects for other clients they are not assigned to; see internal system admin settings.

### P9. Non-Dev Digital Team Member — Content / Marketing / IT Ops (`PROJECT_CONTRIBUTOR`)
* **Jobs-to-be-Done:** Manage repeatable multi-step deliverables (campaign launches, client onboarding, hardware provisioning) using simple Kanban columns, due dates, checklists, and clear ownership.
* **Daily Workflow:** Opens My Work -> checks due-today items -> ticks subtasks -> drags card to `Approval Needed` -> notifies reviewer in their project's Slack channel.
* **Pain Points:** Engineering jargon ("Story Points", "Epics", "Sprint Burndown") cluttering their workspace; complex query languages.
* **Must NEVER Be Able To:** View software engineering projects they aren't invited to; modify org settings.

### P10. System Administrator (`ORG_ADMIN`)
* **Jobs-to-be-Done:** Provision/deactivate employees, assign global/project admins, inspect system diagnostics & Slack delivery health, review audit logs, manage backup/restore verification.
* **Daily Workflow:** Onboards new hires, offboards leavers (instant session revocation + work reassignment), checks weekly Slack DLQ and backup status.
* **Pain Points:** Orphaned tickets when an employee leaves; silent Slack token expiry; manual DB intervention for routine admin tasks.
* **Must NEVER Be Able To:** Silently edit or delete immutable audit log records; impersonate another user without an explicit audited action; read plaintext user passwords or raw unmasked Slack secrets after entry.

---

## 2. Leading Tool Pattern Teardown

*Labels reflect established product architecture documented by each vendor (`FACT`) paired with adoption recommendations (`RECOMMENDATION`).*

| Tool | Patterns to Adopt (`RECOMMENDATION`) | Anti-Patterns to Explicitly Avoid (`RECOMMENDATION`) |
|---|---|---|
| **Linear** | Keyboard-first navigation (`C` create, `Cmd/Ctrl+K` command palette), instant optimistic UI, minimal mandatory ticket fields (Title only to create), clean Cycle/Sprint rollover, high-density list + board parity, URL-encoded filters. | Opinionated lock-in to software-only terminology (non-dev teams need optional Kanban/approval templates without sprint jargon); lack of self-hosting (`FACT`: Linear is cloud-only SaaS). |
| **Jira** | Immutable `PROJ-123` keys, explicit workflow transitions with role guards, structured ticket links (`blocks`, `duplicates`), robust sprint velocity/burndown reporting, audit trail depth. | Screen/field/scheme configuration sprawl (requiring an admin PhD to add a status), sluggish page loads, bloated 20-field creation modals, noisy firehose Slack bots (`ASM-002`). |
| **Asana** | Friendly non-dev onboarding, clean "My Tasks" daily focus view, clear single-assignee ownership, lightweight project templates for ops/design teams. | Weak engineering sprint rigor, shallow role/state-level RBAC guards, lack of strict self-hosted local-first control. |
| **ClickUp** | Flexible views (List, Board, Workload) over the same underlying entity model, saved view presets. | Kitchen-sink feature overload (docs, whiteboards, chat, time, goals all half-baked), cluttered UI chrome, inconsistent performance. |

### Architectural Challenge to Original Prompt (`RECOMMENDATION`)
1. **Challenge on Custom Workflows:** Full arbitrary graph/workflow editors (Jira-style) are the #1 driver of configuration sprawl and state-machine bugs. **Decision:** In MVP, ship **4 battle-tested workflow templates** (Software Scrum, Software Kanban, Design Review, General Ops) with strict, verified state machines (`06-state-and-workflows.md`), allowing per-project toggle of optional states (e.g., `QA Ready`, `Client Approval`) rather than unrestricted custom workflow graphs until v1+.
2. **Challenge on Time Tracking:** Tracking hours per ticket causes severe developer friction and perceived micromanagement unless billing strictly requires it. **Decision:** Defer time-logging to `v1` (`REQ-044`); provide story-point estimates and automatic cycle-time / lead-time metrics in `MVP`.
3. **Challenge on Rich Custom Fields:** Unbounded EAV custom fields destroy query performance and UI consistency. **Decision:** Defer typed custom fields (`select`, `number`, `date`, `url`) to `v1` (`REQ-045`) with a hard cap of 10 fields per project stored in indexed JSONB with schema validation.

---

## 3. Functional Requirements (`REQ-001`–`REQ-085`)

### Module A — Identity, Authentication & User Lifecycle
| ID | Requirement | Priority | Acceptance Anchor |
|---|---|---|---|
| `REQ-001` | Local user login with email + password hashed via Argon2id, HttpOnly/Secure/SameSite=Lax session cookies. | `MVP` | `05-rbac-and-auth.md` |
| `REQ-002` | Brute-force protection: rate limit + progressive account lockout (5 failed attempts -> 15 min cooldown, audited). | `MVP` | `05-rbac-and-auth.md` |
| `REQ-003` | Non-interactive CLI bootstrap creates initial `ORG_ADMIN` and default roles idempotently on first run. | `MVP` | `16-setup-runbook.md` |
| `REQ-004` | Admin user provisioning (invite/create user with one-time setup token) and password reset token generation (no SMTP required in MVP). | `MVP` | `05-rbac-and-auth.md` |
| `REQ-005` | User deactivation immediately revokes all active sessions and PATs, blocks login, preserves historical authorship, and prompts reassignment of open tickets. | `MVP` | `05-rbac-and-auth.md` |
| `REQ-006` | User profile preferences: display name, IANA timezone, theme (light/dark/system), UI density (comfortable/compact), Slack handle mapping. | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-007` | Optional TOTP MFA (RFC 6238) with recovery codes, individually enrollable or org-enforced by `ORG_ADMIN`. | `v1` | `05-rbac-and-auth.md` |
| `REQ-008` | Personal Access Tokens (PATs) with scoped permissions, expiration date, SHA-256 storage, and instant revocation for CLI/DevOps automation. | `MVP` | `05-rbac-and-auth.md` |
| `REQ-009` | External OIDC SSO provider integration (Google Workspace / Microsoft Entra ID / Keycloak) behind `AuthProvider` abstraction. | `v1` | `05-rbac-and-auth.md` |
| `REQ-010` | Active session manager allowing users and admins to view and revoke active browser sessions. | `MVP` | `05-rbac-and-auth.md` |

### Module B — RBAC, Isolation & Audit Logging
| ID | Requirement | Priority | Acceptance Anchor |
|---|---|---|---|
| `REQ-011` | Dual-layer RBAC: Global roles (`ORG_ADMIN`, `ORG_MEMBER`, `ORG_AUDITOR`) + Project-scoped roles (`PROJECT_ADMIN`, `PROJECT_LEAD`, `CONTRIBUTOR`, `QA_REVIEWER`, `VIEWER`). | `MVP` | `05-rbac-and-auth.md` |
| `REQ-012` | Deny-by-default isolation: non-members receive `404 Not Found` on any project, sprint, ticket, comment, attachment, or search hit for projects they lack access to (zero existence leakage). | `MVP` | `05-rbac-and-auth.md` |
| `REQ-013` | Single centralized server-side Policy Decision Point (PDP); every API route and SSE subscription must pass explicit policy authorization before data access. | `MVP` | `05-rbac-and-auth.md` |
| `REQ-014` | State-level & field-level permission guards (e.g., only `QA_REVIEWER`/`PROJECT_LEAD` can transition `In Review -> Done` when QA gate is enabled; only `PROJECT_LEAD`+ can modify sprint scope or lock tickets). | `MVP` | `05-rbac-and-auth.md` |
| `REQ-015` | UI permission reflection: backend returns computed capability flags (`can_edit`, `can_transition_to[]`, `can_delete`) so UI hides/disables forbidden controls without trusting client checks. | `MVP` | `05-rbac-and-auth.md` |
| `REQ-016` | Immutable append-only `audit_events` table recording actor, timestamp, IP, request ID, entity, action, before/after diff for auth, RBAC changes, project lifecycle, Slack bindings, ticket deletions, and sprint state transitions. | `MVP` | `04-domain-and-data.md` |
| `REQ-017` | Audit log viewer for `ORG_ADMIN` / `ORG_AUDITOR` with filter by actor, project, event type, date range, and CSV/JSON export. | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-018` | Admin override rule: `ORG_ADMIN` can manage org settings and project membership/recovery, but cannot silently mutate project work without being recorded in `audit_events` with `override=true`. | `MVP` | `05-rbac-and-auth.md` |
| `REQ-019` | Automated RBAC matrix test suite verifying every `(Role x Resource x Action)` cell (both positive allow and negative deny) on every CI run. | `MVP` | `10-quality-and-observability.md` |
| `REQ-020` | Temporary delegation / out-of-office handover allowing a `PROJECT_LEAD` to nominate a backup lead with expiry date. | `Later` | `05-rbac-and-auth.md` |

### Module C — Projects, Templates & Archival
| ID | Requirement | Priority | Acceptance Anchor |
|---|---|---|---|
| `REQ-021` | Create project with name, immutable key (`2–8` chars, e.g., `CORE`), description, template type, visibility (`PRIVATE` default — members only), and lead. | `MVP` | `04-domain-and-data.md` |
| `REQ-022` | Four built-in project templates at creation: **Software Scrum**, **Software Kanban**, **Design Review**, **General Digital / IT Ops**, pre-configuring workflow states, ticket types, and optional sprint module. | `MVP` | `14-onboarding-and-ops.md` |
| `REQ-023` | Project membership management: add/remove users, assign/change project role, prevent removing the last `PROJECT_ADMIN`. | `MVP` | `05-rbac-and-auth.md` |
| `REQ-024` | Project archival: transitions project to read-only `ARCHIVED` state, disables Slack notifications, excludes from default active lists, remains searchable by members when "Include Archived" is toggled; reversible by `ORG_ADMIN`. | `MVP` | `06-state-and-workflows.md` |
| `REQ-025` | Project Overview page showing active sprint summary, blocked tickets, overdue items, recent activity, member roster, and Slack binding status. | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-026` | Project-level settings: toggle Sprints on/off, toggle QA review gate, configure default assignee, manage labels, configure Slack mapping and alert rules. | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-027` | Org-wide reusable custom project templates saved from an existing project's structure. | `v1` | `14-onboarding-and-ops.md` |
| `REQ-028` | Teams / Departments grouping (e.g., Backend, QA, Design) for workload filtering and bulk project onboarding. | `v1` | `04-domain-and-data.md` |
| `REQ-029` | Seeded sample project (`DEMO`) installable/removable via CLI for onboarding and UAT without polluting production metrics. | `MVP` | `14-onboarding-and-ops.md` |
| `REQ-030` | Project deletion forbidden via UI if tickets exist; only archival allowed (hard purge restricted to audited CLI maintenance command for legal/data-hygiene cases). | `MVP` | `04-domain-and-data.md` |

### Module D — Tickets, Subtasks, Links, Comments, Attachments & Workflows
| ID | Requirement | Priority | Acceptance Anchor |
|---|---|---|---|
| `REQ-031` | Fast ticket creation requiring only `title` (and `project`), auto-generating monotonic `PROJ-123` key, defaulting type=`Task`, priority=`Medium`, status=`Backlog`/`Todo`. | `MVP` | `04-domain-and-data.md` |
| `REQ-032` | Ticket attributes: type (`Epic`, `Story`, `Task`, `Bug`, `Design`, `Ops`), priority (`Urgent`, `High`, `Medium`, `Low`), status, single assignee, reporter, labels, story points/estimate, due date, sprint, parent epic, markdown description. | `MVP` | `04-domain-and-data.md` |
| `REQ-033` | Subtasks (1 level deep under any non-Epic ticket) with independent status/assignee and progress roll-up bar on parent card. | `MVP` | `04-domain-and-data.md` |
| `REQ-034` | Typed ticket links within authorized projects: `blocks`, `blocked_by`, `relates_to`, `duplicates`; attempting to link across unauthorized projects returns `404`. | `MVP` | `04-domain-and-data.md` |
| `REQ-035` | Markdown comments with `@mention` autocomplete (restricted strictly to project members), edit history indicator, soft-delete, and reaction-free clean thread layout. | `MVP` | `04-domain-and-data.md` |
| `REQ-036` | Watchers: reporter and assignee auto-watch; members can toggle watch/unwatch on a ticket to receive in-app/Slack updates. | `MVP` | `04-domain-and-data.md` |
| `REQ-037` | File attachments on tickets/comments: drag-and-drop upload up to 25 MB, magic-byte MIME validation, SHA-256 deduplication, authenticated download endpoint, thumbnail preview for safe raster images (PNG/JPEG/WebP). | `MVP` | `11-security.md` |
| `REQ-038` | Explicit ticket state machine (`Backlog`, `Todo`, `In Progress`, `Blocked`, `In Review`, `QA Ready`, `Done`, `Cancelled`) with enforced transitions, mandatory blocker reason on `Blocked`, mandatory resolution on `Cancelled`/`Done`. | `MVP` | `06-state-and-workflows.md` |
| `REQ-039` | Optimistic concurrency (`version` integer / `ETag` / `If-Match`) on ticket updates preventing silent lost updates when two users edit simultaneously, with explicit conflict resolution UI. | `MVP` | `06-state-and-workflows.md` |
| `REQ-040` | Full ticket activity timeline combining status changes, field edits, comments, and link events chronologically. | `MVP` | `04-domain-and-data.md` |
| `REQ-041` | Ticket move between projects (requires `PROJECT_LEAD`+ in both source and destination projects); assigns new key, retains old key as redirect alias (`OLD-12` -> `NEW-44`), logs audit event. | `v1` | `04-domain-and-data.md` |
| `REQ-042` | Inline editing on ticket detail and list view (click/keyboard to edit title, status, assignee, priority, estimate without full-page reload). | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-043` | Automatic cycle-time and lead-time timestamp tracking (`started_at` on first `In Progress`, `completed_at` on `Done`, `blocked_duration_seconds`). | `MVP` | `06-state-and-workflows.md` |
| `REQ-044` | Optional lightweight time-logging entries per ticket with project-level toggle. | `v1` | `02-requirements.md` |
| `REQ-045` | Typed per-project custom fields (up to 10 fields: `text`, `number`, `select`, `date`, `url`) validated via JSON Schema. | `v1` | `04-domain-and-data.md` |

### Module E — Backlog, Sprints, Boards & Bulk Operations
| ID | Requirement | Priority | Acceptance Anchor |
|---|---|---|---|
| `REQ-046` | Drag-and-drop ordering in Backlog and Board columns backed by LexoRank fractional indexing (`rank` string) with keyboard reorder fallback (`Alt+Up`/`Alt+Down`). | `MVP` | `04-domain-and-data.md` |
| `REQ-047` | Sprint lifecycle (`Planned` -> `Active` -> `Completed` -> `Archived`): only one `Active` sprint per project by default (configurable), goal statement, start/end dates, capacity points. | `MVP` | `06-state-and-workflows.md` |
| `REQ-048` | Sprint planning view: split pane (Backlog left, Planned Sprint right), live point/ticket counter, drag/keyboard move between backlog and sprint. | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-049` | Sprint completion & rollover wizard: automatically identifies incomplete tickets and atomically moves them to chosen destination (Backlog or Next Planned Sprint), freezing an immutable sprint report snapshot. | `MVP` | `06-state-and-workflows.md` |
| `REQ-050` | Mid-sprint scope-change tagging: tickets added to or removed from an `Active` sprint are flagged in sprint metrics/burndown. | `MVP` | `06-state-and-workflows.md` |
| `REQ-051` | Kanban/Sprint Board view with columns mapped to workflow states, swimlanes (None, Assignee, Epic, Priority), WIP limit warnings on columns, and real-time SSE updates. | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-052` | Bulk selection and atomic bulk actions on Backlog/List views (change status, assignee, sprint, priority, labels) respecting per-ticket RBAC and state-machine guards, reporting partial failures clearly. | `MVP` | `06-state-and-workflows.md` |
| `REQ-053` | Real-time board/list synchronization via project-scoped SSE so team standups see status moves within <1s without refreshing. | `MVP` | `06-state-and-workflows.md` |
| `REQ-054` | Non-dev Kanban mode cleanly hides Sprint navigation, story points, and velocity widgets when Sprints are disabled on the project. | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-055` | Multi-sprint parallel execution toggle for large projects running dual tracks. | `Later` | `06-state-and-workflows.md` |

### Module F — Slack Isolated Integration & Notifications
| ID | Requirement | Priority | Acceptance Anchor |
|---|---|---|---|
| `REQ-056` | Outbound-only Slack **Socket Mode** + Web API integration requiring zero inbound public ports on the office LAN. | `MVP` | `08-slack-integration.md` |
| `REQ-057` | Strict per-project channel isolation: each project binds explicitly to 1+ designated private Slack channel(s) (`project_slack_bindings`); a channel bound to Project A cannot receive events from Project B (enforced by DB constraints + outbound router verification). | `MVP` | `08-slack-integration.md` |
| `REQ-058` | Support both single workspace bot token (encrypted at rest) and optional per-project bot/webhook override credentials stored encrypted with `APP_ENCRYPTION_KEY`. | `MVP` | `08-slack-integration.md` |
| `REQ-059` | Curated high-signal event catalogue (per-project configurable): `ticket.assigned`, `ticket.blocked`, `ticket.status_changed` (configurable target states only, e.g., `In Review`/`Done`), `ticket.mentioned`, `sprint.started`, `sprint.completed`, `ticket.overdue_digest`. Default noisy events (description edits, label tweaks) OFF. | `MVP` | `08-slack-integration.md` |
| `REQ-060` | Real-time alerts for high-urgency events (`Blocked`, `@mention`, `Urgent` assignment) vs. scheduled daily digest for `Overdue` and summary updates; per-project quiet hours and per-user notification preferences/mute rules. | `MVP` | `08-slack-integration.md` |
| `REQ-061` | Transactional Outbox pattern (`notification_outbox`): core app mutations commit locally and never fail or block if Slack is unreachable or rate-limited (`429 Retry-After` honored with exponential backoff + jitter -> Dead-Letter Queue after 5 attempts). | `MVP` | `08-slack-integration.md` |
| `REQ-062` | Slack delivery audit log & retry UI in Project Settings / Admin Diagnostics showing status (`sent`, `retrying`, `dlq`), latency, HTTP code, and one-click replay (redacting secret tokens). | `MVP` | `08-slack-integration.md` |
| `REQ-063` | Notification channel abstraction (`NotificationChannel` interface) cleanly decoupling domain events from Slack formatting so Email/SMTP or Teams/Webhook channels can be added in v1 without rewriting business logic. | `MVP` | `08-slack-integration.md` |
| `REQ-064` | In-app notification inbox (unread badge, mark read/all read, filter by mention/assignment/watch) synchronized via SSE. | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-065` | Optional interactive Slack slash command (`/aegis my` or `/aegis create`) scoped strictly to the channel's bound project, verifying Slack user-to-AegisPM user mapping and RBAC before returning data. | `v1` | `08-slack-integration.md` |

### Module G — Search, Saved Views, Dashboards & Reporting
| ID | Requirement | Priority | Acceptance Anchor |
|---|---|---|---|
| `REQ-066` | Global & project-scoped full-text search (PostgreSQL `tsvector` + `pg_trgm` fuzzy key/title matching) returning results in <300ms p95, strictly filtered by caller's project memberships. | `MVP` | `04-domain-and-data.md` |
| `REQ-067` | URL-as-state filtering: every filter, sort, group-by, and search query serializes into URL query parameters so any filtered view can be bookmarked or shared in Slack. | `MVP` | `06-state-and-workflows.md` |
| `REQ-068` | Saved views (personal and project-shared) built on top of URL filter schemas (e.g., "QA Queue", "Blocked This Sprint", "My Overdue"). | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-069` | "My Work" personal home dashboard: assigned active tickets grouped by urgency/due date, watched blocked items, unread mentions, quick-create bar. | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-070` | Sprint Burndown chart (ideal vs. actual remaining points/count by day) generated from daily snapshots + scope-change markers. | `MVP` | `04-domain-and-data.md` |
| `REQ-071` | Sprint Velocity report (committed vs. completed points over last 6 sprints) from immutable `sprint_report_snapshots`. | `MVP` | `04-domain-and-data.md` |
| `REQ-072` | Project Cycle-Time & Status Aging report (median/p85 days from `In Progress` -> `Done`, tickets stuck >3 days). | `MVP` | `04-domain-and-data.md` |
| `REQ-073` | Team Workload distribution view (active tickets & points per project member, highlighting overloaded assignees). | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-074` | Org-level Portfolio Dashboard for `ORG_ADMIN` / `ORG_AUDITOR` / `PROJECT_LEAD` showing status roll-up strictly across projects the viewer is authorized to see. | `MVP` | `05-rbac-and-auth.md` |
| `REQ-075` | Export any filtered ticket list or report snapshot to CSV and JSON (with formula-injection sanitization on CSV cells starting with `=`, `+`, `-`, `@`). | `MVP` | `11-security.md` |

### Module H — Import/Export, Admin Console, Diagnostics & Operations
| ID | Requirement | Priority | Acceptance Anchor |
|---|---|---|---|
| `REQ-076` | Agent-run and UI-accessible CSV / Jira CSV / Trello JSON importer with dry-run validation preview, user/status mapping, idempotent external-ID deduplication, and error report. | `MVP` | `14-onboarding-and-ops.md` |
| `REQ-077` | Full project JSON export (tickets, comments, sprints, labels, metadata) for exit portability and archiving. | `v1` | `14-onboarding-and-ops.md` |
| `REQ-078` | Admin Console: user directory, role assignments, project registry, Slack global connection status, active sessions, audit log viewer. | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-079` | Admin Diagnostics page: live DB/worker/Slack Socket Mode health, outbox queue depth, DLQ count, disk usage, recent error summary, last verified backup timestamp, app version/commit SHA. | `MVP` | `10-quality-and-observability.md` |
| `REQ-080` | Health endpoints: `GET /healthz` (process liveness) and `GET /readyz` (DB + migration version + disk writable check). | `MVP` | `10-quality-and-observability.md` |
| `REQ-081` | Scripted automated daily encrypted backup (`scripts/backup.sh`) and tested restore drill (`scripts/restore-verify.sh`) booting an ephemeral Postgres container to validate restore integrity. | `MVP` | `14-onboarding-and-ops.md` |
| `REQ-082` | First-run setup experience supporting both non-interactive CLI/env bootstrap (agent path) and guided web onboarding checklist (human path). | `MVP` | `14-onboarding-and-ops.md` |
| `REQ-083` | Command Palette (`Cmd/Ctrl+K`) enabling instant jump to project/ticket by key, create ticket, switch theme/density, and run contextual actions. | `MVP` | `09-ux-ia-and-design-system.md` |
| `REQ-084` | Outbound signed webhooks per project (HMAC-SHA256) for CI/CD and Git integrations (e.g., auto-comment on PR merge). | `v1` | `07-architecture-and-adrs.md` |
| `REQ-085` | Feature flag registry (env + DB backed) allowing safe dark-launch and per-project opt-in for v1 capabilities. | `MVP` | `10-quality-and-observability.md` |

---

## 4. Non-Functional Requirements (`NFR-001`–`NFR-020`)

| ID | Category | Measurable Target | Verification Method |
|---|---|---|---|
| `NFR-001` | API Latency | p95 < 150 ms for ticket read/update and board load; p95 < 300 ms for full-text search at 100k tickets / 100 concurrent users. | k6 / Locust load test in CI staging profile (`10`). |
| `NFR-002` | Frontend Performance | First Contentful Paint < 1.0 s on LAN; interaction-to-next-paint (INP) < 100 ms for status change/board drag; initial JS bundle < 250 KB gzipped. | Playwright trace + Lighthouse CI + Vite bundle budget check (`09`, `10`). |
| `NFR-003` | Perceived Speed | Optimistic UI updates apply in < 30 ms for drag/drop, status change, and watch toggles, with clean rollback on server rejection. | Playwright E2E conflict/rollback test (`06`, `10`). |
| `NFR-004` | Availability | >= 99.5% during office business hours (max ~22 min unplanned downtime/month); single-host auto-restart via Docker `restart: unless-stopped`. | Uptime probe + `/readyz` checks (`10`). |
| `NFR-005` | Backup RPO / RTO | RPO <= 24 hours (daily automated encrypted backup; pre-migration snapshot before every upgrade); RTO <= 30 minutes to full recovery on replacement host. | Monthly automated `scripts/restore-verify.sh` drill (`14`). |
| `NFR-006` | Slack Isolation Guarantee | **0** cross-project message leaks across all failure, retry, concurrency, and misconfiguration scenarios. | Dedicated automated isolation & fuzz test suite against `fake-slack` (`08`, `10`). |
| `NFR-007` | Slack Resilience | 100% of core ticket/sprint writes succeed with < 150 ms latency even when Slack is completely unreachable for 24 hours; queued alerts drain automatically on recovery. | Chaos test stopping `fake-slack` container during writes (`08`, `10`). |
| `NFR-008` | Authentication Security | Passwords hashed with Argon2id (OWASP recommended minimum: `m=19456`, `t=2`, `p=1` or stronger); session tokens >= 256 bits entropy; zero secrets in logs/URLs. | Security unit tests + secret-scan CI gate (`11`). |
| `NFR-009` | Transport & Headers | All LAN traffic over TLS 1.3/1.2 via Caddy; strict CSP (no `unsafe-inline` scripts), `HSTS`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`. | Automated header inspection test (`11`). |
| `NFR-010` | RBAC Enforcement | 100% of non-public API endpoints enforce centralized PDP check; automated static test fails CI if any router registers an endpoint without an explicit auth/policy dependency. | FastAPI route-introspection test (`05`, `10`). |
| `NFR-011` | Accessibility | WCAG 2.2 Level AA compliance across all core screens; full keyboard operability (including board card movement without mouse); 0 critical/serious axe-core violations in CI. | Automated `@axe-core/playwright` check on every key screen (`09`, `10`). |
| `NFR-012` | Browser Support | Verified rendering and E2E pass on Chromium and Firefox (latest 2 versions); CSS standards compatible with Safari/Edge (`ASM-018`). | Playwright multi-browser CI matrix (`10`). |
| `NFR-013` | Audit Retention | Append-only `audit_events` retained >= 24 months (DB trigger blocks `UPDATE`/`DELETE` on `audit_events` for app DB user). | DB permission integration test (`04`, `11`). |
| `NFR-014` | Migration Safety | Every Alembic migration must be reversible (`upgrade` + `downgrade` tested in CI), zero-downtime-friendly (expand/contract for breaking renames), and verified against seeded data. | CI migration up/down/up test (`04`, `10`). |
| `NFR-015` | Architecture Fitness | Zero cross-module internal imports violating module boundaries (backend `import-linter`, frontend `eslint-plugin-boundaries`). | Hard CI gate (`07`, `10`). |
| `NFR-016` | Type & Lint Strictness | Backend: `mypy --strict` + `ruff` 0 errors; Frontend: `tsc --noEmit` (`strict: true`, `noUncheckedIndexedAccess: true`) + ESLint 0 warnings. | Hard CI gate (`10`). |
| `NFR-017` | Observability | Structured JSON logs with `request_id`, `actor_id`, `project_id`; OpenTelemetry traces + Prometheus-format `/metrics` (LAN/internal-only); zero PII/passwords in logs. | Log schema lint test (`10`). |
| `NFR-018` | Container Footprint | Full production stack runs comfortably within <= 4 GB RAM idle / <= 8 GB RAM under peak load on 16 GB office server. | Docker stats check in load test (`07`, `16`). |
| `NFR-019` | Onboarding Speed | New employee creates their first ticket in <= 90 seconds without reading a manual; new project + Slack binding completes in <= 3 minutes. | UAT timed usability benchmark (`13`). |
| `NFR-020` | Reproducibility | Fresh host bootstrap (`./scripts/bootstrap.sh` / `.ps1`) completes idempotently in <= 5 minutes with cached images/deps and exits `0` only after smoke tests pass. | Fresh-clone CI bootstrap test (`16`). |

---

## 5. Gap Analysis (Unspecified Operational & Edge Cases)

These critical edge cases were not explicitly stated in the initial brief and are now explicitly solved across this blueprint:

1. **Deactivated / Offboarded Users (`REQ-005`):** Leaving tickets assigned to deactivated accounts creates silent black holes. *Solution:* Deactivation triggers an atomic offboarding workflow showing all open tickets assigned to that user, offering bulk reassignment or marking `Unassigned`, revoking sessions/PATs immediately, and displaying `(Deactivated)` next to historical authorship without breaking foreign keys.
2. **Last Project Admin Lockout (`REQ-023`):** Removing or demoting the sole `PROJECT_ADMIN` orphans project administration. *Solution:* DB/service invariant blocks demoting/removing the last active `PROJECT_ADMIN` (only `ORG_ADMIN` can recover if the user is deactivated).
3. **Deleted/Archived Slack Channel Drift (`08-slack-integration.md`):** If someone archives or kicks the bot from a project's private Slack channel, deliveries fail silently. *Solution:* Outbox classifies `channel_not_found` / `not_in_channel` / `is_archived` as permanent config errors (no blind infinite retry), marks the binding `DEGRADED`, surfaces a visible banner in Project Settings & Admin Diagnostics, and never falls back to a general/default channel (zero-leak guarantee).
4. **Notification Fatigue Spiral (`ASM-002`, `REQ-059`, `REQ-060`):** Posting every minor ticket edit kills Slack adoption within two weeks. *Solution:* Curated default rule set (only `Blocked`, `Urgent assigned`, `Sprint started/completed`, and daily `Overdue` digest enabled by default), 60-second debounce/coalescing on rapid edits, per-project quiet hours, and per-user mute toggles.
5. **Mid-Sprint Editing & Drag-Drop Race Conditions (`REQ-039`, `REQ-046`):** Two people dragging cards or editing descriptions during standup cause silent overwrites. *Solution:* LexoRank fractional keys + `version` optimistic locking (`If-Match` / `409 Conflict` with side-by-side diff recovery UI) + SSE real-time refresh.
6. **Timezones & Sprint Boundary Midnight Drift (`ASM-016`):** Storing local dates without timezone clarity causes burndown charts to show off-by-one days. *Solution:* Store UTC `TIMESTAMPTZ` everywhere; sprint calendar dates (`start_date`, `end_date`) use ISO `DATE` anchored to the project's configured IANA timezone for daily snapshot rollups.
7. **Bulk Operations & Partial Permission Failures (`REQ-052`):** A user selects 20 tickets and tries to transition them to `Done`, when 3 are `Blocked` or require `QA_REVIEWER`. *Solution:* Server evaluates each ticket through the FSM + PDP and supports explicit `atomic=true` (all-or-nothing) or `best_effort=true` (apply valid ones, return itemized per-ticket failure reasons).
8. **CSV Formula Injection on Exports (`REQ-075`, `11-security.md`):** Malicious ticket titles starting with `=HYPERLINK(...)` execute formulas when managers open exported CSVs in Excel. *Solution:* Prefix cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r` with a single quote during CSV export.
9. **Attachment Storage Growth & Orphan Cleanup (`04-domain-and-data.md`):** Uploading screenshots to unsaved drafts or deleting tickets leaks disk space on a 250 GB single-host SSD. *Solution:* Content-addressed storage + reference counting + weekly scheduled garbage-collection job removing unreferenced blobs >7 days old.
10. **Cross-Project Leakage via Search, Mentions, or Ticket Links (`REQ-012`, `REQ-034`, `REQ-035`):** Autocomplete endpoints (`@mention`, ticket link picker, global search) are classic RBAC bypass vectors. *Solution:* All autocomplete and search SQL queries enforce mandatory `INNER JOIN project_memberships` scoped to the authenticated actor; unauthorized ticket keys return identical `404` responses to nonexistent keys.
