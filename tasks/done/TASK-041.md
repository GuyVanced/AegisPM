# TASK-041: Admin Diagnostics API, DB Worker Heartbeat, Error Capture & Prometheus `/metrics`

- **Milestone:** M4 (Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut)
- **Traces to:** REQ-079, NFR-004, NFR-017
- **Owner Role(s):** Backend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-038

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/main.py`
  - `apps/api/src/aegispm/worker.py`
  - `apps/api/src/aegispm/shared/models.py`
  - `apps/api/src/aegispm/shared/config.py`
- **Blueprint Line Ranges:**
  - `qa_diagnostics_slos_backups`: `docs/blueprint/10-quality-and-observability.md:68-87`

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/shared/metrics.py`
- `apps/api/src/aegispm/diagnostics/__init__.py`
- `apps/api/src/aegispm/diagnostics/schemas.py`
- `apps/api/src/aegispm/diagnostics/service.py`
- `apps/api/src/aegispm/diagnostics/router.py`
- `apps/api/src/aegispm/diagnostics/cli_commands.py`
- Update `apps/api/src/aegispm/main.py`, `apps/api/src/aegispm/worker.py`, `apps/api/src/aegispm/cli.py`, `apps/api/src/aegispm/shared/config.py`
- `apps/api/tests/test_diagnostics_and_metrics.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** an `ORG_ADMIN` or `ORG_AUDITOR` calling `GET /api/v1/admin/diagnostics`,
   **Then** `200 OK` returns live DB status, worker heartbeat freshness, Slack mode/degraded bindings, outbox queue/DLQ counts, storage telemetry, backup/restore status, and top 10 deduplicated redacted `app_errors`; `ORG_MEMBER` receives `403`.
2. **Given** `GET /metrics`,
   **Then** valid Prometheus exposition lines are returned with live `aegis_outbox_queue_depth` and `aegis_http_requests_total`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_diagnostics_and_metrics.py tests/security/`
- `uv run --directory apps/api ruff check src/aegispm/diagnostics src/aegispm/shared/metrics.py src/aegispm/worker.py src/aegispm/main.py tests/test_diagnostics_and_metrics.py`
- `uv run --directory apps/api mypy --strict src/aegispm/diagnostics src/aegispm/shared/metrics.py src/aegispm/worker.py src/aegispm/main.py`
