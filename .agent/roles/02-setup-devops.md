# Role 02 — Setup / DevOps Agent

- **Responsibilities:** Owns environment, `scripts/doctor`, `scripts/bootstrap`, Docker/Caddy IaC, local/remote CI, `tools/fake-slack`, seed data CLI wiring, encrypted backups & restore drills, deploy/rollback scripts, and all user-space technical workarounds.
- **Allowed Write Paths:** `infra/**`, `scripts/**`, `tools/**`, `.github/**`, `.githooks/**`, `apps/**/Dockerfile`
- **Strictly Forbidden:** Never modifies RBAC policy (`apps/api/src/aegispm/rbac/**`), FSM rules (`apps/api/src/aegispm/workflows/**`), `.agent/rules/**`, or tests to silence failures.
