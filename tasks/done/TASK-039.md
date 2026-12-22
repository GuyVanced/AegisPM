# TASK-039: Reports (Burndown, Velocity, Cycle-Time, Workload), Portfolio & Sanitized Export API

- **Milestone:** M4 (Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut)
- **Traces to:** REQ-070, REQ-071, REQ-072, REQ-073, REQ-074, REQ-075
- **Owner Role(s):** Backend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-038

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/reports/models.py`
  - `apps/api/src/aegispm/sprints/models.py`
  - `apps/api/src/aegispm/sprints/router.py`
  - `apps/api/src/aegispm/projects/router.py`
- **Blueprint Line Ranges:**
  - `req_module_g_search_reports`: `docs/blueprint/02-requirements.md:183-196`
  - `data_import_export`: `docs/blueprint/04-domain-and-data.md:163-166`

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/reports/schemas.py`
- `apps/api/src/aegispm/reports/service.py`
- `apps/api/src/aegispm/reports/export_service.py`
- `apps/api/src/aegispm/reports/router.py`
- Register `reports_router` in `apps/api/src/aegispm/main.py`
- `apps/api/tests/test_reports_and_export.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** a project with completed and active sprints,
   **When** calling `/reports/burndown`, `/reports/velocity`, `/reports/cycle-time`, `/reports/workload`,
   **Then** accurate metrics, ideal burndown points, scope-change markers, median/p85 cycle time, aging tickets (>3d), and workload overload flags are returned, while non-members receive `404`.
2. **Given** an `ORG_MEMBER` calling `GET /api/v1/portfolio`,
   **Then** only projects authorized via the centralized PDP are returned (zero leakage of non-member projects).
3. **Given** a ticket containing formula payloads (`=1+1`, `+cmd`, `-2+3`, `@SUM(A1)`),
   **When** exporting CSV via `/export/tickets?format=csv` or `/reports/export?format=csv`,
   **Then** UTF-8 BOM is emitted and all dangerous cells are prefixed with `'`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_reports_and_export.py`
- `uv run --directory apps/api ruff check src/aegispm/reports tests/test_reports_and_export.py`
- `uv run --directory apps/api mypy --strict src/aegispm/reports`
