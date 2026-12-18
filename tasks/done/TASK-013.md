# TASK-013: Audit Log Query API, Export & `/admin/audit` Viewer

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-016, REQ-017, REQ-075
- **Owner Role(s):** Backend Agent, Frontend Agent
- **Protected Paths Touched:** No (read-only audit queries gated by PDP)
- **Dependencies:** TASK-004, TASK-011

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/audit/models.py`
  - `apps/api/src/aegispm/audit/service.py`
  - `apps/api/src/aegispm/rbac/dependencies.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `09_3_complete_screen_inventory_16_key_screens_flows`: `docs/blueprint/09-ux-ia-and-design-system.md` (`L75-L77`)
  - `04_3_8_import_export_formats_req_075_req_076_req_07`: `docs/blueprint/04-domain-and-data.md` (`L163-L166`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/audit/router.py` (`GET /api/v1/admin/audit-events`, `GET /api/v1/admin/audit-events/export?format=csv|json`)
- `apps/api/src/aegispm/shared/csv_sanitize.py` (prefix `=`, `+`, `-`, `@`, `\t`, `\r` with `'`)
- `apps/web/src/features/admin/AuditLogPage.tsx` (`/admin/audit` with actor/action/date filters, override badge, JSON diff drawer)
- `apps/api/tests/test_audit_api.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** an `ORG_AUDITOR` or `ORG_ADMIN` filtering `/admin/audit`,
   **When** clicking Export CSV on records containing `=1+1` in payload,
   **Then** exported CSV cells neutralize leading formula characters (`'=1+1`) and `ORG_MEMBER` receives `403 Forbidden`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_audit_api.py`
- `pnpm --dir apps/web test`
- `uv run --directory apps/api python ../../scripts/check_design_system.py`
