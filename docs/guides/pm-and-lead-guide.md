# AegisPM — PM & Project Lead Guide

## 1. Backlog Grooming & Bulk Triage
- Open `/p/<KEY>/backlog` to filter by status, priority, assignee, label, or sprint. Every filter is serialized in the URL—copy the address bar to share exact standup or QA views in Slack.
- Save recurring filters as **Saved Views** (personal or project-shared, e.g., `QA Queue`, `Blocked This Sprint`).
- Select multiple rows to run **Bulk Actions** (status, assignee, sprint, priority, labels). Any ticket blocked by RBAC or FSM guards is reported clearly without corrupting valid updates.
- Export any filtered view via the **CSV** or **JSON** buttons (CSV exports include UTF-8 BOM and formula-injection sanitization).

## 2. Sprint Planning, Execution & Atomic Rollover
1. Open `/p/<KEY>/sprints` (split pane: Backlog left, Planned Sprint right).
2. Create a Planned Sprint with dates, goal, and capacity points; move tickets from Backlog while watching the live capacity counter.
3. Click **Start Sprint** (max 1 active sprint per project). Any ticket added or removed mid-sprint is automatically tagged in `sprint_scope_events`.
4. Run daily standups from `/p/<KEY>/board` with **Swimlanes** (None, Assignee, Epic, Priority), WIP limit warning headers, and live real-time SSE updates.
5. Click **Complete Sprint** to atomically roll incomplete tickets to the Backlog or Next Planned Sprint and freeze an immutable **Sprint Report Snapshot**.

## 3. Reading Reports & Portfolio
- `/p/<KEY>/reports`: inspect **Sprint Burndown** (ideal vs. actual + mid-sprint scope markers), **Velocity** (last 6 completed sprints), **Cycle-Time & Status Aging** (median/p85 + tickets stuck `>= 3` days), and **Team Workload** (highlighting overloaded assignees).
- `/portfolio`: view cross-project active, blocked, overdue, sprint progress, and Slack health metrics strictly across projects you are authorized to access.

## 4. Migrating an Existing Backlog
- Open `/p/<KEY>/settings/import` (or run `aegis-cli import --dry-run` / `--execute`).
- Supports **AegisPM CSV**, **Jira CSV**, and **Trello JSON** with mandatory dry-run validation, idempotent `external_ref` deduplication, and automatic Slack flood suppression.
