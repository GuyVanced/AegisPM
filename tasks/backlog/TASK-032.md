# TASK-032: NotificationChannel Protocol, Secret Envelope, Event Catalogue & Transactional Outbox Enqueue

- **Milestone:** M3 (Sprints, Real-Time Board, Bulk Actions & Isolated Slack)
- **Traces to:** REQ-058, REQ-059, REQ-060, REQ-061, REQ-063
- **Owner Role(s):** Backend Agent, Security Reviewer
- **Protected Paths Touched:** Yes (`apps/api/src/aegispm/notifications/outbox*`) -> Security Reviewer REQUIRED
- **Dependencies:** TASK-028, TASK-029

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/notifications/models.py`
  - `apps/api/src/aegispm/notifications/service.py`
  - `apps/api/src/aegispm/shared/config.py`
- **Blueprint Line Ranges:**
  - `slack_connectivity_isolation`: `docs/blueprint/08-slack-integration.md:49-56`
  - `slack_events_quiet_hours`: `docs/blueprint/08-slack-integration.md:58-80`
  - `slack_block_kit_templates`: `docs/blueprint/08-slack-integration.md:81-112`
  - `slack_outbox_dlq_abstraction`: `docs/blueprint/08-slack-integration.md:113-160`

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/notifications/channels.py` (`NotificationChannel` Protocol + `OutboxEnvelope` / `DeliveryOutcome` / `ValidationResult`)
- `apps/api/src/aegispm/notifications/crypto.py` (AES-256-GCM / Fernet envelope `v1:<ciphertext>`, token fingerprint, `structlog` token redactor)
- `apps/api/src/aegispm/notifications/outbox_service.py` (event catalogue defaults, rule filtering, quiet-hours deferral, user mute check, coalescing `dedupe_key` upsert, `NOTIFY outbox_ready`)
- `apps/api/src/aegispm/notifications/block_kit.py` (clean Block Kit payload renderers)
- Wire domain event enqueue hooks in ticket transitions/assignments/mentions and sprint start/complete
- `apps/api/tests/test_outbox_enqueue.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** an active project Slack binding and default rules,
   **When** curated events (`ticket.blocked`, `ticket.assigned`, `ticket.mentioned`, filtered `ticket.status_changed`, `sprint.started`, `sprint.completed`) occur inside a DB transaction,
   **Then** `notification_outbox` rows are inserted atomically in the same transaction, coalesced events upsert on `dedupe_key`, quiet-hours defer non-`URGENT` alerts, noisy `ticket.metadata_edited` never enqueues, and self-assignment/self-mention/muted users are respected.
2. **Given** a per-project bot token encrypted via `APP_ENCRYPTION_KEY`,
   **Then** round-trip decryption works, raw `xoxb-`/`xapp-` tokens are masked to fingerprints and scrubbed by `structlog`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_outbox_enqueue.py`
- `uv run --directory apps/api python ../../scripts/gen_code_map.py`
- `pwsh -NoProfile -File .\scripts\ci.ps1`
