# Workflow: /slice

1. Move `tasks/backlog/TASK-xxx.md` to `tasks/active/TASK-xxx.md`.
2. Read ONLY files in `TASK-xxx.md`'s `Context Read Manifest` (plus L3 line ranges in `docs/state/BLUEPRINT_MAP.yaml`).
3. Update Alembic + FastAPI schema -> export `contracts/openapi.json` -> run `generate:api-types` (if API changed).
4. Write failing RBAC/FSM/unit test first -> implement Backend + Frontend slice.
5. Run `./scripts/ci.sh` (or `.\scripts\ci.ps1`); all stages must exit `0`.
6. Run `/review` if Protected Paths or UI changed.
7. Move `TASK-xxx.md` to `tasks/done/`, update `docs/state/PROGRESS.md`, `docs/state/TRACEABILITY.csv`, and commit to `main`.
