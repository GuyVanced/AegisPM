# Workflow: /bugfix

1. Reproduce the bug with a **failing-first** automated test (`pytest`, `vitest`, or Playwright).
2. Diagnose root cause (max 3 distinct hypotheses before logging `BLK-xxx` if blocked).
3. Implement minimal fix respecting module boundaries and Protected Paths.
4. Re-run failing test + full `./scripts/ci.sh` (or `.\scripts\ci.ps1`) to confirm green.
5. Append a structured `PITFALL-xxx` entry to `docs/state/KNOWN_PITFALLS.md` and add a row to its top Index table.
