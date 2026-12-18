# TASK-008: Project CRUD, Immutable Keys & 4 Built-In Workflow Templates

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-021, REQ-022, REQ-030, ADR-013
- **Owner Role(s):** Backend Agent
- **Protected Paths Touched:** No (reviews boundary with `workflows` & `rbac`)
- **Dependencies:** TASK-001, TASK-004

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/projects/models.py`
  - `apps/api/src/aegispm/workflows/models.py`
  - `apps/api/src/aegispm/rbac/pdp.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `04_2_core_entities_ownership_invariants`: `docs/blueprint/04-domain-and-data.md` (`L66-L70`)
  - `14_2_built_in_project_templates_req_022_adr_013`: `docs/blueprint/14-onboarding-and-ops.md` (`L31-L46`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/workflows/templates.py` (4 verified templates: `SOFTWARE_SCRUM`, `SOFTWARE_KANBAN`, `DESIGN_REVIEW`, `GENERAL_OPS`)
- `apps/api/src/aegispm/projects/schemas.py`
- `apps/api/src/aegispm/projects/service.py` (create project, assign creator/lead as initial `PROJECT_ADMIN`, instantiate `workflow_configs/statuses/transitions`)
- `apps/api/src/aegispm/projects/router.py` (`GET/POST /api/v1/projects`, `GET /api/v1/projects/{key}`)
- `apps/api/tests/test_projects.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** an authorized creator submitting `POST /api/v1/projects` with `key="CORE"` and `template_type="SOFTWARE_SCRUM"`,
   **When** created,
   **Then** `projects` row is `PRIVATE`/`ACTIVE`, workflow statuses/transitions are instantiated, creator is `PROJECT_ADMIN`, and `key` cannot be mutated via `PATCH`.
2. **Given** a non-member requesting `GET /api/v1/projects/CORE`,
   **When** called,
   **Then** server returns `404 Not Found` (zero leakage) and `GET /api/v1/projects` lists only member projects.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_projects.py`
- `uv run --directory apps/api lint-imports`
