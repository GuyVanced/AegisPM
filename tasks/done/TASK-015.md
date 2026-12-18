# TASK-015: Full M1 Seed (`CORE`, `DES`, `OPS`, `DEMO`) & M1 Exit Verification

- **Milestone:** M1 (Identity, RBAC PDP, Projects & Audit Spine)
- **Traces to:** REQ-003, REQ-019, REQ-029, NFR-010, NFR-014
- **Owner Role(s):** Setup/DevOps Agent, QA Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-005, TASK-010, TASK-012, TASK-013, TASK-014

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/cli.py`
  - `scripts/smoke.py`
  - `scripts/check_traceability.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `04_3_7_deterministic_scripted_seed_fixture_data_req`: `docs/blueprint/04-domain-and-data.md` (`L154-L162`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/cli.py` (expand `seed --profile dev|ci|uat|demo` to idempotently create `CORE`, `DES`, `OPS`, optional `DEMO` projects + memberships matching isolated personas)
- `scripts/smoke.py` (upgrade smoke assertions to login as `dev.arjun@office.local` and assert `GET /api/v1/projects/DES` -> `404` while `GET /api/v1/projects/CORE` -> `200`)
- `apps/api/tests/test_seed_idempotency.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** `aegis-cli seed --profile dev` executed twice,
   **When** counting seeded users and projects (`CORE`, `DES`, `OPS`),
   **Then** counts remain identical, `dev.arjun` is a member of `CORE` only, and `GET /api/v1/projects/DES` returns `404`.
2. **Given** all M1 slices complete,
   **When** running `scripts/ci.ps1` and `scripts/check_traceability.py --milestone M1`,
   **Then** both exit `0` with 300+ RBAC matrix cells green.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_seed_idempotency.py tests/security/test_rbac_matrix.py`
- `uv run --directory apps/api python ../../scripts/check_traceability.py --milestone M1`
- `pwsh -NoProfile -File .\scripts\ci.ps1`
