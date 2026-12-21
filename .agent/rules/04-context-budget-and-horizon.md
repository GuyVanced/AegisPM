# Rule 04 — 4-Tier Progressive Context Budget, Horizon Blinder & Read Discipline

To prevent context bloat (<25k pre-edit) and future-phase drift across multi-session autonomous execution, every agent MUST obey the 4-Tier Progressive Context Architecture and Hard Read-Discipline Rules:

## 1. 4-Tier Progressive Context Architecture

1. **L0 — Session Boot (~2k tokens max):**
   - Read ONLY: `AGENTS.md`, `docs/state/PROGRESS.md`, `docs/state/BLOCKERS.md`, latest `docs/state/handoffs/*.md`, the Index table of `docs/state/KNOWN_PITFALLS.md` (read individual `PITFALL-xxx` bodies only if relevant), and `docs/state/CODE_MAP.md` (<150 lines) instead of raw service/RBAC/router/config files.
   - **NEVER** bulk-read `docs/blueprint/*.md` at session start or during task execution.
2. **L1 — Active Milestone Horizon Blinder (~3k tokens max):**
   - `docs/state/PROGRESS.md` declares `ACTIVE_MILESTONE` and `FORBIDDEN_HORIZON`.
   - At the start of milestone `M<N>`, the Planner compiles ONE concise `docs/state/milestones/M<N>-brief.md` containing ONLY that milestone's `REQ-xxx`, tables, routes, ADRs, and exit criteria.
   - Agents MUST NOT design, migrate, or implement schemas/features belonging to `FORBIDDEN_HORIZON`.
3. **L2 — Self-Contained Task Packet (~2.5k tokens max):**
   - Every `tasks/backlog/TASK-xxx.md` MUST include a `Context Read Manifest` embedding exact `docs/blueprint/<file>.md:<start>-<end>` ranges directly (coding agents should never need to open `BLUEPRINT_MAP.yaml`), plus allowed code files, inline Given/When/Then acceptance criteria, and verification commands.
   - Coding agents execute strictly from L0 + L1 + L2 + `docs/state/CODE_MAP.md` without grepping `docs/blueprint/`.
4. **L3 — Compact Blueprint Index (`docs/state/BLUEPRINT_MAP.yaml`, <100 lines):**
   - Reserved for milestone planning and rare ad-hoc lookups. Always search it with targeted `Select-String` / `rg` (<=20 lines) to get `path:start-end`, then read ONLY that exact blueprint line range.

## 2. Hard Read-Discipline & Hygiene Mandates

- **No Full-File Reads on Large Reference/Config Files:** NEVER call full-file `Read()` on `docs/state/BLUEPRINT_MAP.yaml`, `docs/state/TRACEABILITY.csv`, `scripts/ci.*`, `apps/api/pyproject.toml`, or `contracts/openapi.json` — use targeted search (`Select-String` / `rg`) returning `<= 20` lines unless directly editing that file.
- **250-Line Targeted-Slice Rule:** Any source file `> 250` lines MUST be searched by symbol/line first and read with explicit line ranges (`start..end`), never dumped in full.
- **300-Line Module Ceiling:** Keep new and edited service and UI modules `<= 300` lines; split into focused cohesive submodules (with a thin facade re-export if needed) before exceeding `350` lines.
- **Pre-Edit Discovery Budget:** Finish pre-edit discovery in `<= 6` targeted reads (`< 25k` total context before first edit). Prefer `docs/state/CODE_MAP.md` over inspecting multiple raw `*/service.py`, `rbac/policy_matrix.py`, `main.py`, or `pyproject.toml` files.
- **End-of-Task Code Map & Clean Commit:** After every completed `TASK-xxx`, regenerate `docs/state/CODE_MAP.md` (`uv run --directory apps/api python ../../scripts/gen_code_map.py`), run `pwsh -NoProfile -File .\scripts\ci.ps1`, and commit the completed task immediately after CI passes so `git status` stays clean.
