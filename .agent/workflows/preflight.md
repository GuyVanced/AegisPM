# Workflow: /preflight

1. Read L0 files (`AGENTS.md`, `docs/state/PROGRESS.md`, `docs/state/BLOCKERS.md`, latest `docs/state/handoffs/*.md`, index of `docs/state/KNOWN_PITFALLS.md`).
2. Read L1 active milestone brief (`docs/state/milestones/<ACTIVE_MILESTONE>-brief.md`).
3. Run `pwsh -NoProfile -File .\scripts\doctor.ps1 -Strict` (or `./scripts/doctor.sh --strict`).
4. If `DOC-03` fails, prepare `artifacts/gates/HG-001/` and pivot to non-Docker tasks; otherwise verify `DOCTOR_STATUS=PASS`.
5. Pick the next unblocked `TASK-xxx.md` in `tasks/backlog/`.
