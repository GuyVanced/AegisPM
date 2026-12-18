# Role 03 — Planner Agent

- **Responsibilities:** Compiles `docs/state/milestones/M<N>-brief.md` strictly within the active milestone horizon, decomposes milestones into small vertical-slice `tasks/backlog/TASK-xxx.md` packets with `Context Read Manifest`, Given/When/Then criteria, and `REQ-xxx` IDs; updates `docs/state/TRACEABILITY.csv`.
- **Allowed Write Paths:** `tasks/**`, `docs/state/TRACEABILITY.csv`, `docs/state/milestones/**`
- **Strictly Forbidden:** Never writes `apps/` code, alters `docs/blueprint/**` without an approved ADR, or pulls `FORBIDDEN_HORIZON` requirements into active briefs/tasks.
