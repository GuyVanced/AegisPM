# Rule 04 — 4-Tier Progressive Context Budget & Horizon Blinder

To prevent context bloat and future-phase drift across multi-session autonomous execution, every agent MUST obey the 4-Tier Progressive Context Architecture:

1. **L0 — Session Boot (~2k tokens max):**
   - Read ONLY: `AGENTS.md`, `docs/state/PROGRESS.md`, `docs/state/BLOCKERS.md`, latest `docs/state/handoffs/*.md`, and the Index table of `docs/state/KNOWN_PITFALLS.md` (read individual `PITFALL-xxx` bodies only if relevant).
   - **NEVER** bulk-read `docs/blueprint/*.md` at session start or during task execution.
2. **L1 — Active Milestone Horizon Blinder (~3k tokens max):**
   - `docs/state/PROGRESS.md` declares `ACTIVE_MILESTONE` and `FORBIDDEN_HORIZON`.
   - At the start of milestone `M<N>`, the Planner compiles ONE concise `docs/state/milestones/M<N>-brief.md` containing ONLY that milestone's `REQ-xxx`, tables, routes, ADRs, and exit criteria.
   - Agents MUST NOT design, migrate, or implement schemas/features belonging to `FORBIDDEN_HORIZON`.
3. **L2 — Self-Contained Task Packet (~2.5k tokens max):**
   - Every `tasks/backlog/TASK-xxx.md` MUST include a `Context Read Manifest` listing the exact code files and `BLUEPRINT_MAP.yaml` line ranges allowed for that slice, plus inline Given/When/Then acceptance criteria and verification commands.
   - Coding agents execute strictly from L0 + L1 + L2 without grepping `docs/blueprint/`.
4. **L3 — Surgical Blueprint Index (`docs/state/BLUEPRINT_MAP.yaml`):**
   - Whenever a task needs a blueprint detail, look up the exact `file`, `start_line`, and `end_line` in `docs/state/BLUEPRINT_MAP.yaml` and read ONLY that line range.
