# TASK-034: Outbox Worker, Slack / `fake-slack` Client, Pacing, 429/DLQ & Overdue Digest

- **Milestone:** M3 (Sprints, Real-Time Board, Bulk Actions & Isolated Slack)
- **Traces to:** REQ-056, REQ-060, REQ-061, NFR-006, NFR-007
- **Owner Role(s):** Backend Agent, Security Reviewer
- **Protected Paths Touched:** Yes (`apps/api/src/aegispm/notifications/outbox*`, `apps/api/src/aegispm/notifications/isolation*`) -> Security Reviewer REQUIRED
- **Dependencies:** TASK-033

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/notifications/isolation_guard.py`
  - `apps/api/src/aegispm/notifications/channels.py`
  - `tools/fake-slack/` (inspect existing mock server endpoints)
- **Blueprint Line Ranges:**
  - `slack_outbox_dlq_abstraction`: `docs/blueprint/08-slack-integration.md:113-160`
  - `slack_manifest_fake_harness`: `docs/blueprint/08-slack-integration.md:161-205`

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/notifications/slack_client.py` (`SlackChannel` implementing `NotificationChannel`, Web API client supporting `SLACK_MODE=fake` and live Socket Mode)
- `apps/api/src/aegispm/notifications/outbox_worker.py` (`FOR UPDATE SKIP LOCKED`, `LISTEN outbox_ready` + 500ms poll, per-channel `>= 1.05s` pacing, `429 Retry-After` + jitter, 5-attempt exponential backoff -> `DLQ`, permanent Slack error -> `CONFIG_ERROR` + `DEGRADED`, daily overdue digest scheduler)
- `apps/api/tests/test_outbox_worker_chaos.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** `SLACK_MODE=fake` configured against `tools/fake-slack`,
   **When** outbox rows are processed under normal delivery, `HTTP 429 Retry-After`, `HTTP 500` x5, and permanent `not_in_channel` errors,
   **Then** normal deliveries record `SENT` + `notification_deliveries`, `429` honors `Retry-After`, 5x `500` moves to `DLQ`, permanent errors mark `CONFIG_ERROR` + `DEGRADED`, and per-channel spacing enforces `>= 1.05s`.
2. **Given** overdue non-terminal tickets on a project with `ticket.overdue_digest` enabled,
   **When** the digest job runs,
   **Then** one summary digest is enqueued (and zero messages are enqueued if 0 overdue tickets exist).

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_outbox_worker_chaos.py`
- `uv run --directory apps/api python ../../scripts/gen_code_map.py`
- `pwsh -NoProfile -File .\scripts\ci.ps1`
