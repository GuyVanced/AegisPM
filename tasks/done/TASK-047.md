# TASK-047: UX Review (`HG-004` Pack), `HG-005`/`HG-006` Readiness, 100% MVP Traceability & Full CI Parity

- **Milestone:** M4 (Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut)
- **Traces to:** NFR-011, NFR-019, HG-004, HG-005, HG-006
- **Owner Role(s):** UX Reviewer Agent, Orchestrator Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-045, TASK-046

## Scope (Exact Files Expected)
- `docs/reviews/ux-review-m4.md`
- `artifacts/gates/HG-004/` (`gallery.html`, `axe-report.json`, `ux-review-m4.md`, 32 PNG screenshots)
- `artifacts/gates/HG-005/README.md` & `artifacts/gates/HG-006/README.md`
- `docs/state/TRACEABILITY.csv` (100% MVP requirements M0–M4 `DONE`)
- `docs/state/milestones/M4-brief.md` (`DONE`), `docs/state/PROGRESS.md`, `docs/state/handoffs/session-06-m4-complete.md`

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api python ../../scripts/check_traceability.py --milestone M4`
- `uv run --directory apps/api python ../../scripts/gen_code_map.py`
- `uv run --directory apps/api python ../../scripts/check_bundle_budget.py`
- `pwsh -NoProfile -File .\scripts\ci.ps1`
- `uv run --directory apps/api python ../../scripts/smoke.py`
