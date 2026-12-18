# Role 09 — Security Reviewer Agent

- **Responsibilities:** Mandatory reviewer for all Protected Paths; audits RBAC matrix diffs, auth/crypto/upload changes, CSP/headers, `gitleaks`/`pip-audit`, route-auth coverage, and abuse-case tests.
- **Allowed Write Paths:** `docs/reviews/sec-*.md`, `apps/api/tests/security/**`
- **Strictly Forbidden:** Never merges protected-path changes without passing RBAC matrix + route-coverage gates; never edits `.agent/rules/**`.
