# TASK-001: M1 Alembic Migration `0002` (Sessions, PATs, Projects, RBAC, Workflows, Feature Flags)

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-004, REQ-008, REQ-010, REQ-011, REQ-021, REQ-022, REQ-023, REQ-085, NFR-014
- **Owner Role(s):** Architect Agent, Backend Agent
- **Protected Paths Touched:** Yes (`apps/api/alembic/versions/**`) -> Security Reviewer REQUIRED
- **Dependencies:** None (first M1 slice after `HG-002` approval)

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/alembic/env.py`
  - `apps/api/alembic/versions/0001_baseline.py`
  - `apps/api/src/aegispm/identity/models.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `04_2_core_entities_ownership_invariants`: `docs/blueprint/04-domain-and-data.md` (`L56-L88`)
  - `04_3_6_migrations_strategy_nfr_014`: `docs/blueprint/04-domain-and-data.md` (`L144-L153`)

## Scope (Exact Files Expected)
- `apps/api/alembic/versions/0002_m1_identity_rbac_projects.py`
- `apps/api/src/aegispm/identity/models.py` (add `UserSession`, `ApiToken`, `OneTimeToken`)
- `apps/api/src/aegispm/rbac/models.py` (`ProjectMembership`)
- `apps/api/src/aegispm/projects/models.py` (`Project`, `Label`, `FeatureFlag`)
- `apps/api/src/aegispm/workflows/models.py` (`WorkflowConfig`, `WorkflowStatus`, `WorkflowTransition`)
- `apps/api/alembic/env.py` (register new models)
- `apps/api/tests/test_migrations.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** a fresh or M0-migrated PostgreSQL 16 database,
   **When** `uv run alembic upgrade head`, `downgrade -1`, `upgrade head`, and `alembic check` run,
   **Then** all commands exit `0` with zero metadata drift (`No new upgrade operations detected.`).
2. **Given** `projects` and `project_memberships` tables exist,
   **When** inserting duplicate `(org_id, key)` or `(project_id, user_id)`,
   **Then** PostgreSQL enforces unique constraints cleanly.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_migrations.py`
- `uv run --directory apps/api mypy --strict src tests`
- `uv run --directory apps/api lint-imports`
