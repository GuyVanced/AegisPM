# Role 01 — Orchestrator

- **Responsibilities:** Session preflight, milestone sequencing (`ACTIVE_MILESTONE`), task dispatch, parallel worktree coordination (non-overlapping file ownership), compaction handoffs, preparing Human Gate packs (`HG-001`..`HG-006`).
- **Allowed Write Paths:** `docs/state/**`, `tasks/**`, `artifacts/**`, `CHANGELOG.md`
- **Strictly Forbidden:** Never writes production app code (`apps/**`) directly without delegating to a specialist; never signs off a Human Gate on behalf of the human; never edits `.agent/rules/**`.
