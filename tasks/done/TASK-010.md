# TASK-010: Project Settings (Sprints/QA Toggles, Labels) & Archival Freeze

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-024, REQ-026, REQ-030
- **Owner Role(s):** Backend Agent
- **Protected Paths Touched:** Yes (`apps/api/src/aegispm/rbac/pdp.py` archived-project freeze) -> Security Reviewer REQUIRED
- **Dependencies:** TASK-008, TASK-009

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/projects/service.py`
  - `apps/api/src/aegispm/projects/router.py`
  - `apps/api/src/aegispm/rbac/pdp.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `05_3_field_level_state_level_edge_case_rules`: `docs/blueprint/05-rbac-and-auth.md` (`L79-L88`)
  - `04_3_3_soft_delete_vs_hard_delete_policy`: `docs/blueprint/04-domain-and-data.md` (`L104-L113`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/projects/router.py` (`PATCH /settings`, `POST /archive`, `POST /unarchive`, `GET/POST/DELETE /labels`, `DELETE /api/v1/projects/{key}` guarded by `409 PROJECT_NOT_EMPTY`)
- `apps/api/src/aegispm/rbac/pdp.py` (reject mutations on `ARCHIVED` projects with `409 PROJECT_ARCHIVED`)
- `apps/api/tests/test_project_settings_and_archive.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** an `ARCHIVED` project,
   **When** any project member (including `PROJECT_ADMIN`) attempts a mutating `PATCH`/`POST`,
   **Then** PDP rejects with `409 Conflict` (`error_code: PROJECT_ARCHIVED`); only `ORG_ADMIN` calling `POST /unarchive` restores `ACTIVE`.
2. **Given** `POST /labels` with a `color_token` outside the approved design-system semantic palette,
   **When** submitted,
   **Then** server rejects with `422 Unprocessable Entity`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_project_settings_and_archive.py`
- `uv run --directory apps/api mypy --strict src tests`
