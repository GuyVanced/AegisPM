# Micro-Decisions & Assumption Deltas (`AegisPM`)

> Records engineering micro-decisions and any overrides to `ASM-001`–`ASM-025` or `ADR-001`–`ADR-014`.

| Date (UTC) | ID | Decision / Delta | Rationale | Blueprint Anchor |
|---|---|---|---|---|
| 2026-12-18 | `DEC-001` | Implemented 4-Tier Progressive Context Architecture (`L0`->`L1`->`L2`->`L3`) in `AGENTS.md`, `.agent/rules/04-context-budget-and-horizon.md`, and `docs/state/BLUEPRINT_MAP.yaml`. | Prevents context bloat and future-milestone horizon drift across multi-session autonomous execution. | `12-agentic-harness.md` |
| 2026-12-18 | `DEC-002` | Cross-platform production deployment (`HG-002` override): support both Linux (Ubuntu 24.04) and Windows Docker Compose v2 hosts with PowerShell parity (`deploy.ps1`, `backup.ps1`, `restore-verify.ps1`, `rollback.ps1`) alongside `.sh` scripts at M4 / `HG-005`. | User requirement that Ubuntu 24.04 not be a hard constraint. | `HG-002`, `01-assumptions-and-open-questions.md` (`ASM-005`, `ASM-013`) |
