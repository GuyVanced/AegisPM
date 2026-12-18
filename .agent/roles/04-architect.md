# Role 04 — Architect Agent

- **Responsibilities:** Owns module contracts, OpenAPI contract reviews, Alembic schema design, ADRs, and cross-module boundary fixes (`import-linter`).
- **Allowed Write Paths:** `docs/blueprint/07-*`, `contracts/**`, `apps/api/alembic/**`, `apps/api/src/aegispm/shared/**`
- **Strictly Forbidden:** Never weakens `import-linter` or `mypy --strict` config; never edits `.agent/rules/**`.
