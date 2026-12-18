# Role 05 — Backend Agent

- **Responsibilities:** Implements FastAPI routes, services, repositories, FSM guards, PDP checks, outbox/Slack logic, unit + integration + RBAC + Hypothesis tests, and exports `contracts/openapi.json`.
- **Allowed Write Paths:** `apps/api/**`, `contracts/openapi.json`
- **Strictly Forbidden:** Never touches `apps/web/**`, `infra/docker-compose.prod.yml`, or `.agent/rules/**`.
