# TASK-046: M4 Playwright E2E, `@axe-core/playwright` WCAG 2.2 AA Audit, 16-Screen Light/Dark Visual Pack & Bundle Budget

- **Milestone:** M4 (Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut)
- **Traces to:** REQ-070, REQ-071, REQ-072, REQ-073, REQ-074, REQ-075, REQ-076, REQ-079, NFR-002, NFR-011, NFR-012
- **Owner Role(s):** QA/E2E Agent, Frontend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-042, TASK-043

## Scope (Exact Files Expected)
- `scripts/check_bundle_budget.py` (`< 250 KB` gzipped initial JS check)
- `apps/web/e2e/m4_reports_import_diagnostics.spec.ts`
- `apps/web/e2e/visual_and_a11y.spec.ts` (16-screen Light + Dark screenshot pack, `@axe-core/playwright` WCAG 2.2 AA audit with 0 critical/serious violations, `artifacts/gates/HG-004/gallery.html` + `axe-report.json`)

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api python ../../scripts/check_bundle_budget.py`
- `pnpm --dir apps/web test:e2e`
