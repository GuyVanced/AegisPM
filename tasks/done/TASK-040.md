# TASK-040: CSV / Jira CSV / Trello JSON Importer Engine, API & CLI

- **Milestone:** M4 (Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut)
- **Traces to:** REQ-076
- **Owner Role(s):** Backend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-038

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/tickets/models.py`
  - `apps/api/src/aegispm/tickets/service.py`
  - `apps/api/src/aegispm/workflows/service.py`
  - `apps/api/src/aegispm/cli.py`
- **Blueprint Line Ranges:**
  - `data_import_export`: `docs/blueprint/04-domain-and-data.md:163-166`
  - `ops_importer_docs`: `docs/blueprint/14-onboarding-and-ops.md:47-66`

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/imports/schemas.py`
- `apps/api/src/aegispm/imports/parsers.py`
- `apps/api/src/aegispm/imports/service.py`
- `apps/api/src/aegispm/imports/router.py`
- `apps/api/src/aegispm/imports/cli_commands.py`
- Register `imports_router` in `apps/api/src/aegispm/main.py` and CLI command in `apps/api/src/aegispm/cli.py`
- `apps/api/tests/test_importer.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** Aegis CSV, Jira CSV, or Trello JSON input with valid and malformed rows,
   **When** calling `/imports/dry-run`,
   **Then** zero rows are mutated, malformed rows report exact line/card numbers, unmapped assignees warn cleanly (`Unassigned`), and existing `external_ref` rows are marked `SKIP_DUPLICATE`.
2. **Given** valid import input executed twice via `/imports/execute` or `aegis-cli import --execute`,
   **Then** tickets are created on run 1 with 0 Slack outbox messages enqueued, and run 2 creates 0 duplicates.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_importer.py`
- `uv run --directory apps/api ruff check src/aegispm/imports tests/test_importer.py`
- `uv run --directory apps/api mypy --strict src/aegispm/imports`
