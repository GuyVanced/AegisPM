# AegisPM — Pilot User Acceptance Testing (UAT) Pack (`HG-006`)

## 1. Environment Preparation
```bash
# Start UAT stack & seed realistic CORE (Scrum), DES (Design Kanban), OPS (IT Ops Kanban)
pwsh -NoProfile -File .\scripts\bootstrap.ps1
uv run --directory apps/api aegis-cli seed --profile=uat
```
- **Default UAT Accounts** (password from `.env.secrets` `INITIAL_ADMIN_PASSWORD`):
  - Admin: `admin@office.local` (`ORG_ADMIN`)
  - PM: `pm.sara@office.local` (`PROJECT_LEAD` on `CORE` & `DES`)
  - Dev: `dev.arjun@office.local` (`CONTRIBUTOR` on `CORE` only — must NEVER see `DES`)
  - QA: `qa.priya@office.local` (`QA_REVIEWER` on `CORE`)
  - Designer: `design.elena@office.local` (`CONTRIBUTOR` on `DES`)
  - Auditor: `exec.david@office.local` (`ORG_AUDITOR`)

## 2. Module Acceptance Criteria
| Module | Pass Criteria (100% Required) |
|---|---|
| **Auth & RBAC** | Deactivating a user revokes access immediately & prompts ticket reassignment; `dev.arjun` searching `DES` gets 0 hits and `404` on `/p/DES/overview`; `CONTRIBUTOR` blocked from closing QA-gated ticket directly to `Done`. |
| **Tickets & Board** | First ticket created in `<= 90s` (`<= 15s` repeat); drag/drop & keyboard `M` sync across two open browser tabs `< 1s` via SSE; concurrent edit shows non-destructive `409` conflict banner. |
| **Sprints & Reports** | Completing a sprint atomically rolls incomplete tickets & freezes Velocity/Burndown snapshots matching manual spot-check. |
| **Slack Isolation** | Blocking a `CORE` ticket posts only to `#proj-core-private` (0 messages in `#proj-des-private`); outage does not slow ticket writes and queues drain on recovery. |
| **Non-Dev Flow** | `DES`/`OPS` boards & reports show zero Sprint/Story-Point/Velocity controls. |
| **Import / Export / Admin** | Dry-run import catches malformed rows with line numbers; re-run creates 0 duplicates; CSV export prefixes `'=1+1`; `/admin/diagnostics` shows green DB, Worker, Storage, and Backup status. |

## 3. Persona Test Scripts (5 Employees)
1. **UAT-DEV (15 min):** Sign in as `dev.arjun` -> press `C` to create bug -> move to `In Progress` -> add subtask & attachment -> mark `Blocked` with reason -> unblock -> move to `In Review` -> confirm direct `Done` is blocked by QA gate.
2. **UAT-QA (15 min):** Sign in as `qa.priya` -> filter `In Review` -> reject to `In Progress` with comment -> approve another ticket to `Done` -> export filtered backlog to CSV and confirm `=1+1` title is sanitized.
3. **UAT-PM (20 min):** Sign in as `pm.sara` -> reorder backlog -> bulk-assign tickets -> inspect `/p/CORE/sprints` & `/p/CORE/reports` (Burndown, Velocity, Workload) -> complete sprint with rollover -> check `/portfolio`.
4. **UAT-NONDEV (15 min):** Sign in as `design.elena` -> open `/p/DES/board` -> verify zero Scrum controls -> create deliverable with due date -> move to review -> copy filtered URL into new tab and verify exact reproduction.
5. **UAT-ADMIN (15 min):** Sign in as `admin@office.local` -> create test user & copy setup link -> test duplicate Slack channel binding (`409`) -> deactivate test user with reassignment -> inspect `/admin/audit` diff & `/admin/diagnostics`.

## 4. Go-Live Sign-Off Criteria (`HG-006`)
- `0` unresolved P0/P1 defects.
- `>= 90%` task completion rate across the 5 employee sessions without facilitator rescue.
- Median first-ticket creation time `<= 90s` (`NFR-019`).
- Verified backup + ephemeral restore drill passed on production host (`NFR-005`).
