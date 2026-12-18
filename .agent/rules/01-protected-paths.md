# Rule 01 — Protected Paths & Governance

1. **Immutable Without Explicit Human Approval:**
   - `.agent/rules/**` MUST NEVER be modified by any agent without explicit human sign-off.
   - `docs/approvals/APPROVALS.md` records only genuine human decisions (except automated `HG-001: SKIPPED` when `doctor` passes `DOC-03`).
   - `docs/blueprint/**` is read-only architectural truth; changes require an approved ADR/override.
2. **Security-Review-Required Paths:** Any diff touching these paths MUST undergo Security Reviewer inspection and pass RBAC/route-auth/audit gates before merging to `main`:
   - `apps/api/src/aegispm/rbac/**`
   - `apps/api/src/aegispm/identity/**`
   - `apps/api/alembic/versions/**`
   - `apps/api/src/aegispm/notifications/isolation*` and `apps/api/src/aegispm/notifications/outbox*`
   - `infra/docker-compose.prod.yml`
   - `infra/caddy/**`
   - `scripts/deploy.sh`
3. **Zero Secrets in Git:** Never commit `.env.secrets`, `.env.deploy`, `.env.slack.incoming`, `*.key`, or `infra/certs/ca.key`.
