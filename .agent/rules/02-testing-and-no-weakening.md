# Rule 02 — Hard Verification Gates & Zero Test Weakening

1. **No Weakening to Go Green:** Agents are strictly forbidden from:
   - Deleting, skipping (`@pytest.mark.skip`, `test.skip`, `xfail`), or commenting out tests.
   - Widening tolerances or loosening assertions to pass CI.
   - Weakening `mypy --strict`, `ruff`, `tsc --noEmit`, `eslint`, `import-linter`, `eslint-plugin-boundaries`, or `scripts/check_design_system.py`.
   - Removing rows from `policy_matrix.py` or bypassing `test_route_auth_coverage.py`.
2. **Mandatory Bug-Fix Protocol:** Every bug fix MUST:
   - Add a failing-first automated regression test proving the bug reproduced before the fix.
   - Append a structured `PITFALL-xxx` entry to `docs/state/KNOWN_PITFALLS.md` (and update its top Index table).
3. **CI Parity Gate:** No task moves to `tasks/done/` unless `./scripts/ci.sh` (or `.\scripts\ci.ps1`) exits `0`.
4. **Traceability:** Every `MVP` requirement (`REQ-xxx`, `NFR-xxx`) in `docs/state/TRACEABILITY.csv` must link to a completed task and passing automated test ID(s), verified by `scripts/check_traceability.py`.
