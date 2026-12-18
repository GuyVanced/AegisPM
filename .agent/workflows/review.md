# Workflow: /review

1. Inspect `git diff` against Protected Paths (`01-protected-paths.md`).
2. If Protected Paths touched: dispatch Security Reviewer to verify RBAC matrix, `test_route_auth_coverage.py`, `audit_events` coverage, and secret scrubbing; write `docs/reviews/sec-<task>.md`.
3. If `apps/web/**` touched: verify `scripts/check_design_system.py` exits `0`, check 8 component states, and dispatch UX Reviewer for visual/a11y checks as needed.
4. Confirm zero test weakening (`@pytest.mark.skip`, `test.skip`, `xfail`, removed `assert`).
