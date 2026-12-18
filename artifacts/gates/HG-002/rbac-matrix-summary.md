# Gate HG-002 — RBAC Policy & Isolation Summary

> Source: `docs/blueprint/05-rbac-and-auth.md`

## Dual-Layer Roles
- **Global Roles (`users.global_role`):**
  - `ORG_ADMIN`: Org settings, user lifecycle, diagnostics, project registry. No silent day-to-day project bypass — project administration outside membership requires explicit audited `override=true` (`audit_events`).
  - `ORG_AUDITOR`: Read-only access to Audit Log, Diagnostics, and portfolio across member or `auditor_visible=true` projects.
  - `ORG_MEMBER`: Zero access to any project unless explicitly listed in `project_memberships`.
- **Project Roles (`project_memberships.role`):**
  - `PROJECT_ADMIN`: Full project settings, members/roles, Slack bindings, archival, soft-delete restore. Last `PROJECT_ADMIN` cannot be removed/demoted (`409`).
  - `PROJECT_LEAD`: Sprints, backlog, ticket edits, QA approval, bulk mutations, CSV/JSON export & import.
  - `QA_REVIEWER`: Contributor rights + exclusive right (with Lead/Admin) to approve `In Review`/`QA Ready` -> `Done` when `qa_gate_enabled=true`.
  - `CONTRIBUTOR`: Create/edit/move working tickets, comment, upload attachments, watch; cannot alter active sprint scope or bypass QA gate.
  - `VIEWER`: Strict read-only access; zero mutations or comments.

## Core Security Invariants
- **Deny by default:** Non-members always receive `404 Not Found` (zero project existence leakage).
- **Centralized PDP + Static Introspection:** Every route requires `AuthenticatedActor` + `PolicyCheck` (enforced by `test_route_auth_coverage.py`).
- **300+ Cell Matrix Suite:** Parameterized `(Role x Resource x Action)` verification across isolated projects on real PostgreSQL 16.
