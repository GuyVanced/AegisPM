# 04 — Domain Model, Data Architecture & Persistence Strategy

> **Traces to:** `REQ-016`, `REQ-021`–`REQ-052`, `REQ-066`, `REQ-070`–`REQ-076`, `NFR-001`, `NFR-013`, `NFR-014`.
> **Database Engine:** PostgreSQL 16 (`ADR-005`, `ASM-010`). All timestamps use `TIMESTAMPTZ` in UTC (`ASM-016`). Primary keys use **UUIDv7** (`UUID` type generated in app layer for time-ordered B-tree locality) [`RECOMMENDATION`].

---

## 1. Entity Relationship Diagram (Mermaid)

```mermaid
erDiagram
    organizations ||--o{ teams : contains
    organizations ||--o{ users : employs
    organizations ||--o{ projects : owns
    organizations ||--o{ audit_events : records

    teams ||--o{ team_memberships : has
    users ||--o{ team_memberships : joins

    projects ||--o{ project_memberships : authorizes
    users ||--o{ project_memberships : holds
    projects ||--|| project_counters : sequences
    projects ||--|| workflow_configs : defines
    projects ||--o{ sprints : schedules
    projects ||--o{ tickets : contains
    projects ||--o{ labels : tags
    projects ||--o{ saved_views : saves
    projects ||--o{ project_slack_bindings : routes
    projects ||--o{ custom_field_definitions : extends

    workflow_configs ||--o{ workflow_statuses : has
    workflow_configs ||--o{ workflow_transitions : allows

    sprints ||--o{ tickets : includes
    sprints ||--o| sprint_report_snapshots : freezes

    tickets ||--o{ tickets : "parent_epic / parent_ticket"
    tickets ||--o{ ticket_links : links
    tickets ||--o{ ticket_labels : tagged_with
    labels ||--o{ ticket_labels : applied_to
    tickets ||--o{ ticket_watchers : watched_by
    tickets ||--o{ comments : discusses
    tickets ||--o{ attachments : attaches
    tickets ||--o{ ticket_key_aliases : redirects

    project_slack_bindings ||--o{ notification_rules : filters
    organizations ||--o{ notification_outbox : queues
    notification_outbox ||--o{ notification_deliveries : logs
    users ||--o{ in_app_notifications : receives
    users ||--o{ user_sessions : authenticates
    users ||--o{ api_tokens : automates
```

---

## 2. Core Entities, Ownership & Invariants

Every entity belongs to a single owning backend module (`07-architecture-and-adrs.md`). Cross-module writes MUST go through the owning module's service layer, never direct cross-module table updates.

| Entity (`table_name`) | Owning Module | Key Columns | Hard Invariants |
|---|---|---|---|
| **Organization** (`organizations`) | `identity` | `id`, `name`, `slug`, `default_timezone`, `settings_json`, `created_at` | Single active row in MVP (`ASM-025`); `slug` unique lowercase `[a-z0-9-]`. |
| **Team** (`teams`, `team_memberships`) | `identity` | `id`, `org_id`, `name`, `description` | Unique `(org_id, name)`; deleting a team removes memberships only, never users or projects (`REQ-028`, v1). |
| **User** (`users`) | `identity` | `id`, `org_id`, `email` (CITEXT), `password_hash`, `display_name`, `global_role`, `status` (`ACTIVE`/`DEACTIVATED`), `timezone`, `preferences_json`, `slack_user_id`, `failed_login_count`, `locked_until` | `email` unique case-insensitively (`CITEXT`); users are NEVER hard-deleted (`REQ-005`); `password_hash` never returned in API DTOs or logs. |
| **UserSession / ApiToken** (`user_sessions`, `api_tokens`) | `identity` | `id`, `user_id`, `token_hash` (SHA-256), `scopes[]`, `expires_at`, `revoked_at`, `last_used_at`, `ip_address` | Max 10 active sessions per user (`ASM-021`); plaintext token returned ONLY once at creation (`REQ-008`). |
| **Project** (`projects`) | `projects` | `id`, `org_id`, `key` (`2-8` chars), `name`, `description`, `template_type`, `visibility` (`PRIVATE`), `status` (`ACTIVE`/`ARCHIVED`), `sprints_enabled`, `qa_gate_enabled`, `lead_user_id`, `created_at`, `archived_at` | `key` matches `^[A-Z][A-Z0-9]{1,7}$`, unique per org, **immutable** after creation (`ASM-023`); `visibility` defaults `PRIVATE` (`REQ-012`); cannot delete if ticket count > 0 (`REQ-030`). |
| **ProjectCounter** (`project_counters`) | `tickets` | `project_id` (PK), `last_ticket_number` (BIGINT) | Updated atomically inside the ticket-creation transaction via `UPDATE ... SET last_ticket_number = last_ticket_number + 1 RETURNING last_ticket_number`. Never decremented (`ASM-023`). |
| **ProjectMembership** (`project_memberships`) | `rbac` | `id`, `project_id`, `user_id`, `role` (`PROJECT_ADMIN`/`PROJECT_LEAD`/`CONTRIBUTOR`/`QA_REVIEWER`/`VIEWER`), `created_at`, `updated_by` | Unique `(project_id, user_id)`; **cannot remove or demote the last active `PROJECT_ADMIN`** (`REQ-023`). |
| **WorkflowConfig / Status / Transition** (`workflow_configs`, `workflow_statuses`, `workflow_transitions`) | `workflows` | `project_id`, `status_key`, `display_name`, `category` (`TODO`/`IN_PROGRESS`/`BLOCKED`/`REVIEW`/`DONE`/`CANCELLED`), `wip_limit`, `from_status`, `to_status`, `allowed_roles[]`, `requires_reason` | Instantiated from one of 4 validated templates (`REQ-022`); every project has >= 1 `TODO` and 1 `DONE` status; transition table is the sole authority alongside FSM guards (`06-state-and-workflows.md`). |
| **Sprint** (`sprints`) | `sprints` | `id`, `project_id`, `name`, `goal`, `status` (`PLANNED`/`ACTIVE`/`COMPLETED`/`ARCHIVED`), `start_date` (DATE), `end_date` (DATE), `capacity_points`, `started_at`, `completed_at`, `version` | **Partial unique index** `UNIQUE (project_id) WHERE status = 'ACTIVE'` enforces max 1 active sprint per project (`REQ-047`); `end_date >= start_date`. |
| **Ticket** (`tickets`) | `tickets` | `id`, `project_id`, `ticket_number`, `key` (`PROJ-123`), `type` (`EPIC`/`STORY`/`TASK`/`BUG`/`DESIGN`/`OPS`), `title`, `description_md`, `status_key`, `priority` (`URGENT`/`HIGH`/`MEDIUM`/`LOW`), `assignee_id`, `reporter_id`, `sprint_id`, `epic_id`, `parent_ticket_id`, `story_points`, `due_date`, `rank` (TEXT COLLATE "C"), `blocker_reason`, `resolution`, `custom_fields_json`, `started_at`, `completed_at`, `blocked_since`, `blocked_duration_sec`, `version` (INT), `deleted_at`, `search_tsv` (TSVECTOR) | `parent_ticket_id` MUST belong to the same `project_id` and MUST NOT itself have a `parent_ticket_id` (enforces max 1 subtask nesting level, `REQ-033`); `epic_id` MUST reference a ticket with `type = 'EPIC'` in the same project; `sprint_id` MUST belong to the same `project_id`; `version` increments on every mutation (`REQ-039`). |
| **TicketLink** (`ticket_links`) | `tickets` | `id`, `source_ticket_id`, `target_ticket_id`, `link_type` (`BLOCKS`/`RELATES_TO`/`DUPLICATES`), `created_by`, `created_at` | `source_ticket_id != target_ticket_id`; unique `(source_ticket_id, target_ticket_id, link_type)`; inverse (`BLOCKED_BY`) computed dynamically at read time to avoid dual-row drift (`REQ-034`). |
| **TicketKeyAlias** (`ticket_key_aliases`) | `tickets` | `old_key` (PK), `ticket_id` (FK), `created_at` | Preserves permalink resolution when tickets move between projects in v1 (`REQ-041`). |
| **Label** (`labels`, `ticket_labels`) | `tickets` | `id`, `project_id`, `name`, `color_token` | Unique `(project_id, lower(name))`; `color_token` restricted to approved design-system semantic palette tokens (`09-ux-ia-and-design-system.md`). |
| **TicketWatcher** (`ticket_watchers`) | `tickets` | `ticket_id`, `user_id`, `created_at` | Composite PK `(ticket_id, user_id)`; `user_id` must be a member of ticket's project. |
| **Comment** (`comments`) | `tickets` | `id`, `ticket_id`, `project_id`, `author_id`, `body_md`, `mentioned_user_ids[]`, `edited_at`, `deleted_at`, `created_at` | `project_id` denormalized with FK check for fast tenant/project filtering; mentions restricted to active project members (`REQ-035`). |
| **Attachment** (`attachments`, `file_blobs`) | `attachments` | `file_blobs(sha256 PK, storage_path, size_bytes, mime_type, ref_count)`; `attachments(id, project_id, ticket_id, comment_id, blob_sha256, original_filename, uploaded_by, deleted_at)` | `size_bytes <= 26214400` (25 MB); sum of active attachments per ticket <= 104857600 (100 MB) (`ASM-019`); verified MIME via magic bytes. |
| **CustomFieldDefinition** (`custom_field_definitions`) | `projects` | `id`, `project_id`, `field_key`, `label`, `field_type` (`TEXT`/`NUMBER`/`SELECT`/`DATE`/`URL`), `options_json`, `required` | Hard cap <= 10 definitions per project (`REQ-045`, v1). |
| **ProjectSlackBinding** (`project_slack_bindings`) | `notifications` | `id`, `project_id`, `slack_channel_id`, `slack_channel_name`, `is_private`, `status` (`ACTIVE`/`DEGRADED`/`DISABLED`), `override_bot_token_enc`, `quiet_hours_json`, `digest_time_local`, `created_by` | **CRITICAL ISOLATION INVARIANT:** `UNIQUE (slack_channel_id) WHERE status != 'DISABLED'` prevents two projects from ever binding to the same active Slack channel (`REQ-057`, `NFR-006`). |
| **NotificationRule** (`notification_rules`) | `notifications` | `id`, `binding_id`, `event_type`, `enabled`, `filter_json` (e.g., `target_statuses: ["IN_REVIEW","DONE"]`), `delivery_mode` (`REALTIME`/`DIGEST`) | Unique `(binding_id, event_type)`. |
| **NotificationOutbox / Delivery** (`notification_outbox`, `notification_deliveries`) | `notifications` | `id`, `project_id`, `binding_id`, `event_type`, `dedupe_key`, `payload_json`, `status` (`PENDING`/`PROCESSING`/`SENT`/`RETRYING`/`DLQ`/`CONFIG_ERROR`), `attempts`, `next_attempt_at`, `locked_by` | Written inside the **same DB transaction** as the domain mutation (`REQ-061`); `dedupe_key` unique prevents duplicate Slack blasts. |
| **InAppNotification** (`in_app_notifications`) | `notifications` | `id`, `user_id`, `project_id`, `ticket_id`, `event_type`, `title`, `body`, `read_at`, `created_at` | Scoped strictly to recipient `user_id`; indexed on `(user_id, read_at NULLS FIRST, created_at DESC)`. |
| **AuditEvent** (`audit_events`) | `audit` | `id`, `org_id`, `project_id`, `actor_id`, `actor_ip`, `request_id`, `action`, `resource_type`, `resource_id`, `override_flag`, `before_json`, `after_json`, `created_at` | **Append-only:** PostgreSQL `BEFORE UPDATE OR DELETE` trigger raises an exception for the application DB role (`NFR-013`). |
| **ReportSnapshot** (`sprint_report_snapshots`, `daily_burndown_points`) | `reports` | `sprint_id`, `snapshot_date`, `total_points`, `completed_points`, `scope_added_points`, `scope_removed_points`, `metrics_json` | Frozen permanently when sprint transitions to `COMPLETED` (`REQ-049`, `REQ-071`). |
| **IdempotencyKey** (`idempotency_keys`) | `shared` | `key`, `actor_id`, `endpoint`, `request_hash`, `response_status`, `response_body_json`, `expires_at` | Unique `(key, actor_id, endpoint)`; TTL 24 hours; returns cached response on retry or `409` if payload hash differs. |

---

## 3. Data Strategy & Engineering Decisions

### 3.1 ID & Ticket Key Strategy (`REQ-031`, `ASM-023`)
* **Internal Primary Keys:** UUIDv7 (`uuid6.uuid7()` in Python 3.12) stored in native Postgres `UUID` columns. Provides globally unique non-enumerable IDs while remaining monotonically sortable for B-tree index locality [`RECOMMENDATION`].
* **Human-Readable Ticket Keys (`PROJ-123`):**
  * Generated inside the ticket-creation transaction by locking the single row in `project_counters` (`UPDATE project_counters SET last_ticket_number = last_ticket_number + 1 WHERE project_id = :pid RETURNING last_ticket_number`).
  * **Lock duration:** Microseconds (single-row update at the end of transaction, zero gapless requirement on rollback).
  * Keys are unique org-wide via `UNIQUE (org_id, key)` and never reused on soft-delete.

### 3.2 Drag-and-Drop Ordering: LexoRank (`REQ-046`)
* **Problem:** Integer `position` columns force O(N) row updates on every drag-and-drop and break under concurrent board moves.
* **Solution (`RECOMMENDATION`):** Base-36 fractional indexing (`rank TEXT COLLATE "C" NOT NULL`, e.g., `"0|hzzzzz:"`) using a deterministic 60-line pure-Python `lexorank` module in `apps/api/src/aegispm/shared/lexorank.py`.
* **Operation:** Moving ticket X between A and B computes `mid(A.rank, B.rank)` — updating **1 row** in O(1).
* **Rebalance Guard:** If `len(rank) > 48` (extreme repeated insertions at identical seam), the service triggers a background single-project rebalance job under an advisory lock (`pg_advisory_xact_lock(hashtext(project_id))`), resetting ranks cleanly with wide spacing without blocking reads.

### 3.3 Soft Delete vs. Hard Delete Policy
| Entity | Deletion Policy | Rationale |
|---|---|---|
| **Users** | **Deactivate only** (`status = 'DEACTIVATED'`) | Preserves audit history, comment authorship, and ticket reporter links (`REQ-005`). |
| **Projects** | **Archive only** (`status = 'ARCHIVED'`) via UI; audited CLI purge only if 0 tickets or explicit legal purge | Prevents accidental destruction of office deliverables (`REQ-024`, `REQ-030`). |
| **Tickets & Comments** | **Soft delete** (`deleted_at TIMESTAMPTZ`) | Allows `PROJECT_ADMIN` recovery within 30 days and keeps audit trail/key sequence intact; excluded from all default queries and FTS via `WHERE deleted_at IS NULL`. |
| **Attachments** | Soft-delete join row; weekly GC job decrements `file_blobs.ref_count` and removes unreferenced blobs >7 days old | Prevents disk leaks on 250 GB SSD while supporting undo window. |
| **Audit Events & Sprint Snapshots** | **Immutable / Never deleted** (24+ month retention; cold archive export after 24 months) | Compliance and historical velocity integrity (`NFR-013`). |
| **Sessions, Idempotency Keys, Old Outbox Sent Rows** | **Hard delete** via daily scheduled cleanup worker (sessions expired >7d, idempotency >24h, sent outbox >30d) | Keeps hot tables lean and vacuum-friendly. |

### 3.4 Optimistic Concurrency & Idempotency (`REQ-039`)
* Every mutable aggregate (`tickets`, `sprints`, `project_slack_bindings`) carries an integer `version` column starting at `1`.
* Read responses include `ETag: W/"<version>"` and `"version": <int>` in JSON.
* Write endpoints (`PATCH /tickets/{id}`, transition endpoints) require `If-Match` header or `version` field in payload:
  ```sql
  UPDATE tickets
  SET ..., version = version + 1, updated_at = NOW()
  WHERE id = :id AND version = :expected_version AND deleted_at IS NULL
  RETURNING *;
  ```
* If `rowcount == 0` while ticket exists, API returns **`409 Conflict`** containing the latest server representation so the frontend renders the Conflict Resolution banner (`06-state-and-workflows.md`).
* Mutating `POST` endpoints (create ticket, create sprint, upload attachment, bulk transition) accept `Idempotency-Key: <uuid>` header, cached in `idempotency_keys` for 24 hours.

### 3.5 Full-Text Search & Indexing (`REQ-066`, `NFR-001`)
* **Extensions:** `pg_trgm` and `citext` enabled in Migration `0001`.
* **Search Vector (`tickets.search_tsv`):** PostgreSQL generated/trigger-maintained `tsvector` weighting:
  * Weight `A`: `key` + `title`
  * Weight `B`: label names + `description_md`
  * Weight `C`: aggregated active comments (updated asynchronously or via lightweight trigger)
* **Key Indexes:**
  ```sql
  CREATE INDEX idx_tickets_search_tsv ON tickets USING GIN (search_tsv) WHERE deleted_at IS NULL;
  CREATE INDEX idx_tickets_key_trgm ON tickets USING GIN (key gin_trgm_ops) WHERE deleted_at IS NULL;
  CREATE INDEX idx_tickets_title_trgm ON tickets USING GIN (title gin_trgm_ops) WHERE deleted_at IS NULL;
  CREATE INDEX idx_tickets_board ON tickets (project_id, sprint_id, status_key, rank COLLATE "C") WHERE deleted_at IS NULL;
  CREATE INDEX idx_tickets_assignee_active ON tickets (assignee_id, priority, due_date) WHERE deleted_at IS NULL AND status_key NOT IN ('DONE', 'CANCELLED');
  CREATE INDEX idx_outbox_poll ON notification_outbox (status, next_attempt_at) WHERE status IN ('PENDING', 'RETRYING');
  ```
* **Security Filter:** Every search query joins `project_memberships pm ON pm.project_id = t.project_id AND pm.user_id = :actor_id` inside the innermost query so ranking, facets, and total counts NEVER leak non-member projects (`REQ-012`).

### 3.6 Migrations Strategy (`NFR-014`)
* **Tool:** Alembic with async SQLAlchemy 2.0 metadata.
* **Expand-and-Contract Discipline:** Never rename or drop columns in one step in production; add new column -> backfill -> switch reads/writes -> drop old column in subsequent release.
* **Automated CI Migration Gate:** Every PR runs:
  1. `alembic upgrade head` on fresh DB
  2. `aegis-cli seed --profile=ci`
  3. `alembic downgrade -1`
  4. `alembic upgrade head`
  5. `alembic check` (fails if SQLAlchemy models drift from migrations).

### 3.7 Deterministic Scripted Seed & Fixture Data (`REQ-029`)
The Setup Agent and QA suite NEVER rely on manual UI clicking to create test data. CLI command `uv run aegis-cli seed --profile=<dev|uat|demo|ci>` is idempotent and creates:
* **Users (8 realistic personas):** `admin@office.local` (`ORG_ADMIN`), `pm.sara@office.local` (`PROJECT_LEAD`), `lead.kenji@office.local` (`PROJECT_LEAD`), `dev.arjun@office.local` (`CONTRIBUTOR`), `dev.maya@office.local` (`CONTRIBUTOR`), `qa.priya@office.local` (`QA_REVIEWER`), `design.elena@office.local` (`CONTRIBUTOR`), `exec.david@office.local` (`ORG_AUDITOR`), plus 1 deactivated user `former.alex@office.local` for offboarding edge-case coverage.
* **Projects (3 realistic projects, strictly isolated):**
  1. `CORE` — *Internal Billing Platform* (Software Scrum template; Active Sprint 14 with 18 tickets across all states including 2 `Blocked`, 1 overdue, subtasks, links, comments, realistic velocity history across 4 completed sprints).
  2. `DES` — *Q1 Brand & Portal Refresh* (Design Review Kanban template; 10 design cards, Figma links, approval comments; excludes `dev.arjun` to verify cross-project isolation).
  3. `OPS` — *Office IT & Infrastructure* (General Ops Kanban template; 8 ops requests; `admin` + `dev.maya` only).
* **Slack Bindings:** Wired automatically to `fake-slack` channels `#proj-core-private` (`C_CORE_01`), `#proj-des-private` (`C_DES_01`), `#proj-ops-private` (`C_OPS_01`).

### 3.8 Import / Export Formats (`REQ-075`, `REQ-076`, `REQ-077`)
* **CSV Export:** UTF-8 with BOM (Excel-friendly), RFC 4180 quoting, **formula-injection sanitization** (`=`, `+`, `-`, `@`, `\t`, `\r` prefixed with `'`).
* **JSON Export (v1):** Versioned envelope `{ "schema_version": "1.0", "exported_at": "...", "project": {...}, "sprints": [...], "tickets": [...], "comments": [...] }`.
* **Importer (`aegis-cli import` & UI):** Accepts AegisPM CSV, Jira CSV export, or Trello JSON board export; performs dry-run schema validation, maps external IDs (`external_ref` column) for idempotent re-runs without duplicate tickets.
