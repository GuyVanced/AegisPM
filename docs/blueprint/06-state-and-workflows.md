# 06 — Lifecycle State Machines & Frontend/Backend State Architecture

> **Traces to:** `REQ-038`, `REQ-039`, `REQ-043`, `REQ-047`–`REQ-054`, `REQ-067`, `NFR-003`.
> **Principle:** All workflow transitions are validated on the server by pure, deterministic Finite State Machine (FSM) evaluators before touching the database. Invalid transitions are impossible to persist regardless of client behavior.

---

## 1. Ticket Lifecycle State Machine (`REQ-038`)

### 1.1 Canonical States & Template Mapping
| State Key | Category | Active In Templates | Semantic Meaning |
|---|---|---|---|
| `BACKLOG` | `TODO` | Scrum, Kanban, Design, Ops | Captured work not yet committed for immediate execution. |
| `TODO` | `TODO` | Scrum, Kanban, Design, Ops | Ready to start (refined, prioritized, or in active sprint). |
| `IN_PROGRESS` | `IN_PROGRESS` | Scrum, Kanban, Design, Ops | Actively worked on; starts cycle-time clock (`started_at`) on first entry. |
| `BLOCKED` | `BLOCKED` | Scrum, Kanban, Design, Ops | Impeded; requires non-empty `blocker_reason`; tracks `blocked_duration_sec`. |
| `IN_REVIEW` | `REVIEW` | Scrum, Kanban, Design | Code PR / Design review / Stakeholder approval pending. |
| `QA_READY` | `REVIEW` | Scrum (optional toggle), Kanban (optional) | Ready for formal QA verification (`qa_gate_enabled=true`). |
| `DONE` | `DONE` | Scrum, Kanban, Design, Ops | Verified complete; records `completed_at` and `resolution`. |
| `CANCELLED` | `CANCELLED` | Scrum, Kanban, Design, Ops | Explicitly dropped/won't-do/duplicate; requires `resolution`. |

### 1.2 Ticket State Transition Table (Exhaustive)

| From State | To State | Allowed Roles | Guards (Must ALL Pass) | Side Effects |
|---|---|---|---|---|
| `BACKLOG` | `TODO` | `CONTRIBUTOR`+ | Project is `ACTIVE`. | Activity log; SSE broadcast. |
| `BACKLOG` | `IN_PROGRESS` | `CONTRIBUTOR`+ | Project `ACTIVE`; sets `assignee_id = actor` if unassigned. | Set `started_at` (if null); Activity log; SSE. |
| `BACKLOG` | `CANCELLED` | `PROJECT_LEAD`+, or `CONTRIBUTOR` (own) | `resolution` provided (`WONT_DO`, `DUPLICATE`, `OBSOLETE`). | Activity log; SSE. |
| `TODO` | `BACKLOG` | `CONTRIBUTOR`+ | If in `ACTIVE` sprint, requires `PROJECT_LEAD`+ (clears `sprint_id` if moving to backlog). | Scope-change log (if active sprint); SSE. |
| `TODO` | `IN_PROGRESS` | `CONTRIBUTOR`+ | Auto-assigns actor if unassigned. | Set `started_at` (if null); Activity log; SSE. |
| `TODO` | `BLOCKED` | `CONTRIBUTOR`+ | `blocker_reason` non-empty (min 5 chars). | Set `blocked_since=NOW()`; **Enqueue `ticket.blocked` Slack alert (REALTIME)**; Audit/Activity. |
| `TODO` | `CANCELLED` | `PROJECT_LEAD`+, or `CONTRIBUTOR` (own) | `resolution` non-empty. | Activity log; SSE. |
| `IN_PROGRESS` | `TODO` | `CONTRIBUTOR`+ | None. | Activity log; SSE. |
| `IN_PROGRESS` | `BLOCKED` | `CONTRIBUTOR`+ | `blocker_reason` non-empty (min 5 chars). | Set `blocked_since=NOW()`; **Enqueue `ticket.blocked` Slack alert**; SSE. |
| `IN_PROGRESS` | `IN_REVIEW` | `CONTRIBUTOR`+ | Project template includes `IN_REVIEW`. | **Enqueue `ticket.status_changed` (if rule active)**; SSE. |
| `IN_PROGRESS` | `QA_READY` | `CONTRIBUTOR`+ | `qa_gate_enabled == true`. | **Enqueue `ticket.status_changed`**; SSE. |
| `IN_PROGRESS` | `DONE` | `CONTRIBUTOR`+ (ONLY if `qa_gate_enabled == false` AND template != `DESIGN`); else `PROJECT_LEAD`+ | If `qa_gate_enabled == true`, direct `IN_PROGRESS -> DONE` is **FORBIDDEN for Contributors** (`403`). Unfinished subtasks trigger a warning flag (overrideable by `PROJECT_LEAD`+). | Set `completed_at=NOW()`; Activity log; Slack rule check; SSE. |
| `IN_PROGRESS` | `CANCELLED` | `PROJECT_LEAD`+ | `resolution` non-empty. | Activity log; SSE. |
| `BLOCKED` | `IN_PROGRESS` / `TODO` | `CONTRIBUTOR`+ | None. | Add `(NOW() - blocked_since)` to `blocked_duration_sec`, clear `blocked_since`; Enqueue `ticket.unblocked` if configured; SSE. |
| `BLOCKED` | `CANCELLED` | `PROJECT_LEAD`+ | `resolution` non-empty. | Accumulate blocked duration; Activity log; SSE. |
| `IN_REVIEW` | `IN_PROGRESS` | `CONTRIBUTOR`+, `QA_REVIEWER` | Optional comment (mandatory reason if rejected by `QA_REVIEWER`). | Notify assignee (in-app + Slack mention); SSE. |
| `IN_REVIEW` | `QA_READY` | `CONTRIBUTOR`+, `QA_REVIEWER` | `qa_gate_enabled == true`. | Notify QA watchers; Slack rule check; SSE. |
| `IN_REVIEW` | `DONE` | `QA_REVIEWER`, `PROJECT_LEAD`, `PROJECT_ADMIN` (or `CONTRIBUTOR` if `qa_gate_enabled == false`) | `resolution` defaults to `COMPLETED`. | Set `completed_at=NOW()`; Slack rule check; SSE. |
| `QA_READY` | `IN_PROGRESS` | `QA_REVIEWER`, `PROJECT_LEAD`+ | **Mandatory rejection comment/reason** (min 5 chars). | Notify assignee; Activity log; SSE. |
| `QA_READY` | `BLOCKED` | `QA_REVIEWER`, `PROJECT_LEAD`+ | `blocker_reason` non-empty. | Set `blocked_since=NOW()`; **Slack `ticket.blocked` alert**; SSE. |
| `QA_READY` | `DONE` | `QA_REVIEWER`, `PROJECT_LEAD`, `PROJECT_ADMIN` | None. | Set `completed_at=NOW()`; Slack rule check; SSE. |
| `DONE` | `IN_PROGRESS` (Reopen) | `QA_REVIEWER`, `PROJECT_LEAD`, `PROJECT_ADMIN` | **Mandatory reopen reason** (min 5 chars); ticket's sprint must not be `ARCHIVED` (if completed sprint, detaches or warns). | Clear `completed_at`; Audit event `ticket.reopened`; Notify assignee; SSE. |
| `CANCELLED` | `BACKLOG` / `TODO` (Reopen) | `PROJECT_LEAD`, `PROJECT_ADMIN` | **Mandatory reopen reason**. | Clear `resolution`; Audit event `ticket.reopened`; SSE. |

### 1.3 Explicitly Forbidden Ticket Transitions
* `BACKLOG -> DONE`, `TODO -> DONE` (must pass through `IN_PROGRESS` or be explicitly moved by `PROJECT_LEAD` via documented fast-close with reason — prevents zero-cycle-time phantom closures).
* `BACKLOG -> IN_REVIEW` or `BACKLOG -> QA_READY` (skipping execution state).
* `IN_PROGRESS -> DONE` by `CONTRIBUTOR` when `qa_gate_enabled == true`.
* Any transition on a soft-deleted ticket (`deleted_at IS NOT NULL`) or an `ARCHIVED` project.
* Reopening `DONE -> BACKLOG` directly (must reopen to `IN_PROGRESS` or `TODO` with reason).

---

## 2. Sprint Lifecycle State Machine (`REQ-047`–`REQ-050`)

```mermaid
stateDiagram-v2
    [*] --> PLANNED : create_sprint()
    PLANNED --> ACTIVE : start_sprint() [no other ACTIVE sprint, >=1 ticket, dates valid]
    PLANNED --> ARCHIVED : cancel_planned_sprint() [moves tickets to BACKLOG]
    ACTIVE --> COMPLETED : complete_sprint() [atomic rollover + freeze snapshot]
    COMPLETED --> ARCHIVED : archive_sprint() [read-only historical]
```

### 2.1 Sprint Transition Rules & Rollover Protocol
| Transition | Trigger Roles | Guards | Atomic Side Effects |
|---|---|---|---|
| `[*] -> PLANNED` | `PROJECT_LEAD`+ | `project.sprints_enabled == true`; `end_date >= start_date`. | Audit event `sprint.created`. |
| `PLANNED -> ACTIVE` | `PROJECT_LEAD`+ | Zero other `ACTIVE` sprints in this project (enforced by DB partial unique index); `start_date` and `end_date` set; >= 1 ticket in sprint. | Sets `started_at=NOW()`, records initial committed point total for burndown baseline, **enqueues `sprint.started` Slack alert**, writes `audit_events`. |
| `ACTIVE -> COMPLETED` | `PROJECT_LEAD`+ | Rollover destination explicitly chosen (`BACKLOG` or `<target_planned_sprint_id>` belonging to same project). | **Single DB Transaction:** (1) Compute & freeze immutable `sprint_report_snapshots` (committed, added, removed, completed, rolled-over counts & points); (2) Move all non-`DONE`/non-`CANCELLED` tickets to rollover destination (recording `rollover_count += 1` metadata); (3) Mark sprint `COMPLETED` with `completed_at=NOW()`; (4) **Enqueue `sprint.completed` Slack summary**; (5) Write `audit_events`. |
| `COMPLETED -> ARCHIVED` | `PROJECT_ADMIN` | None. | Hides from active sprint filters; report snapshot remains readable in Velocity history. |
| **Forbidden** | Any | `COMPLETED -> ACTIVE` (cannot un-complete a frozen sprint), `ACTIVE -> PLANNED`, deleting a sprint with historical completed tickets. | Returns `409 Conflict` (`INVALID_SPRINT_TRANSITION`). |

---

## 3. Client & Server State Management Architecture

`AegisPM` enforces a strict four-bucket state architecture in the React 19 frontend (`apps/web/`) so client and server state never drift.

| State Bucket | Owner / Library | Examples | Rules & Invariants |
|---|---|---|---|
| **1. Server State** | **TanStack Query v5** (`@tanstack/react-query`) | Projects, boards, tickets, sprints, comments, notifications, reports, `_permissions` | Server is the sole source of truth. Never mirror server entities into Redux/Zustand stores. |
| **2. URL State** | **TanStack Router** (typed search params with Zod validation) | Filters (`status`, `assignee`, `priority`, `label`), sort, group-by, search query `q`, selected ticket drawer `?ticket=CORE-42`, active tab | Every shareable view serializes completely into the URL (`REQ-067`). Copying the address bar reproduces the exact screen state for another authorized member. |
| **3. Ephemeral UI State** | **Zustand** (tiny scoped stores) | Sidebar collapsed, command palette open, selected bulk ticket IDs, active drag state, density/theme preference (persisted in `localStorage` + user profile) | Zero domain entities stored here. Bulk selection automatically clears on project/view change. |
| **4. Form & Draft State** | **React Hook Form + Zod** + `sessionStorage` draft autosave | Ticket creation modal, comment composer, sprint planning edits | Unsaved comment/description drafts autosave per `draft:<entity_id>` key in `sessionStorage` and clear on successful submit, surviving accidental tab refreshes without leaking across browser sessions. |

### 3.1 Query Key Taxonomy & Invalidation Discipline
Every query key follows a strict hierarchical prefix so invalidations are surgical and bug-free:
```ts
export const queryKeys = {
  me: ['me'] as const,
  projects: {
    all: ['projects'] as const,
    detail: (projectId: string) => ['projects', projectId] as const,
    members: (projectId: string) => ['projects', projectId, 'members'] as const,
  },
  tickets: {
    list: (projectId: string, filters: TicketFilterParams) =>
      ['projects', projectId, 'tickets', 'list', filters] as const,
    detail: (projectId: string, ticketKey: string) =>
      ['projects', projectId, 'tickets', 'detail', ticketKey] as const,
  },
  sprints: {
    list: (projectId: string) => ['projects', projectId, 'sprints'] as const,
  },
  notifications: {
    inbox: ['notifications', 'inbox'] as const,
  },
};
```
* **Defaults:** `staleTime: 15_000` ms (15s) for lists/boards (supplemented by live SSE invalidation), `gcTime: 5 * 60_000` ms, `refetchOnWindowFocus: true`.

### 3.2 Optimistic Updates & Rollback (`NFR-003`)
* **Allowed ONLY on fast, reversible, well-bounded mutations:** Board drag-and-drop status/rank move, toggle ticket watch, mark notification read, quick priority/assignee toggle.
* **NOT used on:** Ticket creation (wait ~50ms for authoritative `PROJ-123` key), Sprint start/complete rollover, RBAC changes, or Slack binding edits.
* **Pattern:** `onMutate` cancels inflight queries, snapshots previous cache, patches cache optimistically (<30ms paint), includes `If-Match: W/"<version>"`. On `onError`, immediately restores exact snapshot and displays contextual toast (or Conflict Resolution modal on `409`). On `onSettled`, reconciles with authoritative server response.

### 3.3 Real-Time Updates via Project-Scoped SSE (`REQ-053`)
* **Transport (`ADR-007`):** Server-Sent Events (`GET /api/v1/projects/{project_id}/events` and `GET /api/v1/notifications/stream`) backed by PostgreSQL `LISTEN/NOTIFY` channels (`project_events:<project_id>` and `user_events:<user_id>`).
* **Authorization:** SSE connection authenticates session and runs PDP `project:read` on connect AND re-validates membership periodically (every 60s) + immediately disconnects on `membership.revoked` or `user.deactivated` notify signal.
* **Payload Discipline:** SSE events carry **minimal invalidation envelopes** (zero confidential body text in Postgres `NOTIFY` payload, staying well under Postgres's 8 KB `NOTIFY` limit [`FACT`: PostgreSQL documentation]):
  ```json
  { "event": "ticket.updated", "project_id": "...", "ticket_key": "CORE-142", "version": 7, "actor_id": "..." }
  ```
* **Client Handling:** When an SSE event arrives whose `actor_id != currentUser.id` (or `version > cachedVersion`), TanStack Query invalidates only the affected ticket detail + project list query. On reconnect (`Last-Event-ID` or network recovery), the client invalidates active project queries to eliminate stale drift.

### 3.4 Conflict Handling (`409 Conflict` UX, `REQ-039`)
When User A saves a description edit on `CORE-142` (`version: 5`) after User B already committed `version: 6`:
1. Server rejects with `409 Conflict` + `latest_server_state` payload.
2. Client does **NOT** silently overwrite User B's changes and does **NOT** wipe User A's unsaved text.
3. UI opens an inline **Conflict Banner** offering two explicit choices:
   * **Reload latest (copy my text to clipboard)**
   * **Review diff & force save as version 7** (explicitly re-submits with `version: 6` after inspecting changed fields).
