# TASK-005: Automated 300+ Cell RBAC Matrix Integration Suite

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-012, REQ-019, NFR-010
- **Owner Role(s):** Security Reviewer Agent, QA Agent, Backend Agent
- **Protected Paths Touched:** Yes (`apps/api/tests/security/**`) -> Security Reviewer REQUIRED
- **Dependencies:** TASK-004, TASK-008, TASK-009

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/rbac/policy_matrix.py`
  - `apps/api/src/aegispm/rbac/pdp.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `05_5_automated_rbac_matrix_testing_req_019`: `docs/blueprint/05-rbac-and-auth.md` (`L113-L124`)
  - `11_5_role_specific_abuse_cases_defenses`: `docs/blueprint/11-security.md` (`L64-L76`)

## Scope (Exact Files Expected)
- `apps/api/tests/security/test_rbac_matrix.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** two isolated PostgreSQL-backed projects (`PROJ_A`, `PROJ_B`) and all role personas (`ORG_ADMIN`, `ORG_AUDITOR`, `ORG_MEMBER`, `PROJECT_ADMIN`, `PROJECT_LEAD`, `QA_REVIEWER`, `CONTRIBUTOR`, `VIEWER`, `Non-Member`, `Anonymous`),
   **When** `test_rbac_matrix.py` runs across >= 300 parameterized `(Role x Action)` cells,
   **Then** every Allow cell succeeds, every Member-Deny returns `403`, every Non-Member cell returns `404` with zero `PROJ_B` title/key/member substring leakage, and Anonymous returns `401`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/security/test_rbac_matrix.py`
