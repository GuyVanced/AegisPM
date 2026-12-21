# TASK-033: Slack 4-Layer Isolation Guard, Project Slack Bindings, Rules & Delivery Log API

- **Milestone:** M3 (Sprints, Real-Time Board, Bulk Actions & Isolated Slack)
- **Traces to:** REQ-057, REQ-058, REQ-062, NFR-006
- **Owner Role(s):** Backend Agent, Security Reviewer
- **Protected Paths Touched:** Yes (`apps/api/src/aegispm/notifications/isolation*`) -> Security Reviewer REQUIRED
- **Dependencies:** TASK-032

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/notifications/models.py`
  - `apps/api/src/aegispm/notifications/crypto.py`
  - `apps/api/src/aegispm/notifications/outbox_service.py`
- **Blueprint Line Ranges:**
  - `slack_connectivity_isolation`: `docs/blueprint/08-slack-integration.md:22-56`
  - `slack_outbox_dlq_abstraction`: `docs/blueprint/08-slack-integration.md:139-143`

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/notifications/isolation_guard.py` (4-layer verification: DB unique conflict -> `409 CHANNEL_ALREADY_BOUND` without leaking other project name, `conversations.info` private/member check -> `422 PUBLIC_CHANNEL_FORBIDDEN`, pre-send router guard with `ISOLATION_GUARD_ABORT` audit event, zero default fallback)
- `apps/api/src/aegispm/notifications/slack_binding_service.py` & `slack_router.py` (`/api/v1/projects/{key}/slack/bindings`, `/rules`, `/test`, `/deliveries`, `/outbox/{id}/retry`)
- `apps/api/tests/test_slack_isolation.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** Project A actively bound to private channel `C_ALPHA`,
   **When** Project B attempts to bind `C_ALPHA`,
   **Then** the API rejects with `409 CHANNEL_ALREADY_BOUND` and never discloses Project A's key or name.
2. **Given** a public Slack channel when `allow_public_channel=false`,
   **When** binding or testing the channel,
   **Then** the API rejects with `422 PUBLIC_CHANNEL_FORBIDDEN`.
3. **Given** a tampered or mismatched outbox row (`outbox.project_id != binding.project_id`, payload mismatch, or archived project),
   **When** the pre-send isolation guard evaluates it,
   **Then** delivery aborts immediately, marks `CONFIG_ERROR`, and writes `ISOLATION_GUARD_ABORT` to `audit_events`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_slack_isolation.py tests/test_rbac_matrix.py`
- `uv run --directory apps/api python ../../scripts/gen_code_map.py`
- `pwsh -NoProfile -File .\scripts\ci.ps1`
