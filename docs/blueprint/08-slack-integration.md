# 08 — Slack Integration Architecture & Per-Project Isolation

> **Traces to:** `REQ-056`–`REQ-065`, `NFR-006`, `NFR-007`, `ADR-008`, `ASM-005`, `ASM-007`, `ASM-022`, `HG-003`.
> **Core Guarantee (`NFR-006`):** Zero cross-project message leaks across all normal, retry, concurrency, and misconfiguration states. If a project has no valid active binding, events are logged locally and **never** routed to a fallback or default channel.

---

## 1. Connectivity Mode Evaluation (Local LAN Server)

Our hosting environment is a LAN-only Linux server with **zero inbound public ports** and **outbound HTTPS (443) allowed** (`ASM-005`).

| Mode | Inbound Public Port Needed? | Private Channel Verification & Metadata? | Interactive Commands (v1)? | Token / Credential Scope | Verdict |
|---|---|---|---|---|---|
| **Events API (HTTP Request URL)** | **YES** (requires public domain + reverse tunnel/firewall pinhole) | Yes (Web API) | Yes | `xoxb-` + Signing Secret | **REJECT** — Violates zero-inbound LAN security constraint (`ASM-005`). |
| **Incoming Webhooks Only** | No (outbound HTTPS POST) | **NO** (cannot verify channel privacy, cannot list/create channels, cannot query `conversations.info`, no threading replies) | **NO** | One URL per channel (high manual sprawl) | **REJECT as primary** — Cannot mechanically verify private-channel isolation or detect archived channels cleanly; kept only as optional per-project emergency fallback (`REQ-058`). |
| **Socket Mode + Web API (`SELECTED`)** | **NO** (outbound WSS over port 443 via `apps.connections.open` [`FACT`: Slack Socket Mode docs]) | **YES** (full Web API: `chat.postMessage`, `conversations.info`, `conversations.create`, `conversations.invite`, `users.lookupByEmail`) | **YES** (slash commands & interactive payloads flow over outbound WebSocket) | `xapp-` (App-level token, `connections:write`) + `xoxb-` (Bot token) | **SELECT (`ADR-008`)** — Zero public attack surface, full channel isolation checks, single workspace app install at `HG-003`. |

> **Slack Operational Fact (`FACT`):** Slack Socket Mode is officially designed for internal/behind-firewall enterprise apps that cannot expose public HTTP endpoints, and is supported on internal workspace apps (apps not distributed on the public Slack Marketplace). Outbound Web API `chat.postMessage` is rate-limited at roughly **1 message per second per channel** with burst tolerance, returning `HTTP 429` with a `Retry-After` header when exceeded (`FACT`: Slack Web API Rate Limits).

---

## 2. Per-Project Channel Mapping & Strict Isolation Design (`REQ-057`, `NFR-006`)

Isolation is enforced across **four independent layers** (defense in depth):

1. **Database Uniqueness Constraint:**
   ```sql
   CREATE UNIQUE INDEX uq_active_slack_channel
     ON project_slack_bindings (slack_channel_id)
     WHERE status != 'DISABLED';
   ```
   A Slack channel ID (e.g., `C07ALPHA99`) can be actively bound to **at most one project**. Attempting to bind a channel already assigned to another project fails with `409 Conflict` (`CHANNEL_ALREADY_BOUND`) without revealing the other project's name to unauthorized callers.
2. **Private Channel Enforcement (`ASM-007`):**
   * On bind or test, the worker calls `conversations.info(channel=channel_id)`.
   * If `channel.is_private == false` and project setting `allow_public_channel == false` (default `false` for all private/NDA projects), binding is **rejected** with `422 Unprocessable Entity` (`PUBLIC_CHANNEL_FORBIDDEN`).
   * The app verifies `channel.is_member == true` (bot is actually inside the channel) before activating the binding.
3. **Router-Level Isolation Guard (Pre-Send Double Check):**
   * Before dispatching any outbox row, the worker loads `binding` by `outbox.binding_id` and asserts:
     * `binding.project_id == outbox.project_id`
     * `outbox.payload_json["project_id"] == binding.project_id`
     * `binding.status == 'ACTIVE'`
     * `project.status == 'ACTIVE'` (archived projects never emit Slack alerts)
   * If ANY check fails, delivery aborts immediately, logs `ISOLATION_GUARD_ABORT` in `audit_events`, and marks the row `CONFIG_ERROR`.
4. **Zero Default-Channel Fallback:**
   * There is **no** global `#general` or `#all-projects` fallback channel anywhere in code or config. Unbound projects emit in-app notifications only.

---

## 3. Credentials & Secret Storage (`REQ-058`)

* **Workspace Default Credentials:** `SLACK_APP_TOKEN` (`xapp-...`) and `SLACK_BOT_TOKEN` (`xoxb-...`) supplied at `HG-003` into `.env.secrets` (or encrypted in `org_integrations` table via `APP_ENCRYPTION_KEY`).
* **Optional Per-Project Override:** High-confidentiality projects may optionally supply a dedicated project bot token (`project_slack_bindings.override_bot_token_enc`), encrypted at rest using AES-256-GCM / Fernet envelope encryption (`v1:<ciphertext>`) keyed by `APP_ENCRYPTION_KEY`.
* **Display Masking:** API responses and logs NEVER return raw tokens — only `token_configured: true`, `token_fingerprint: "xoxb-...7f2a"`, and `last_verified_at`.
* **Log Redaction:** `structlog` processor regex-scrubs any string matching `xox[baprs]-[A-Za-z0-9-]+` or `xapp-[A-Za-z0-9-]+` before emitting logs or error traces.

---

## 4. Event Catalogue, Noise Control & Digest Rules (`REQ-059`, `REQ-060`)

To prevent the notification fatigue that killed prior tools (`ASM-002`), defaults are strictly **high-signal only**:

| Event Type | Default Enabled | Default Mode | Coalesce / Debounce | Trigger Condition & Noise Guard |
|---|---|---|---|---|
| `ticket.blocked` | **ON** | `REALTIME` | None (immediate) | Ticket enters `BLOCKED`; includes mandatory `blocker_reason` and assignee mention. |
| `ticket.unblocked` | OFF | `REALTIME` | None | Ticket exits `BLOCKED`. |
| `ticket.assigned` | **ON** (`Urgent`/`High` only by default; configurable to all) | `REALTIME` | 30s coalesce | Suppresses self-assignment (`actor_id == assignee_id`). |
| `ticket.mentioned` | **ON** | `REALTIME` | None | `@mention` inside comment or description; suppresses self-mentions; resolves Slack `<@U...>` handle if mapped. |
| `ticket.status_changed` | **ON** (filtered to `IN_REVIEW`, `QA_READY`, `DONE` only) | `REALTIME` | 60s coalesce | Ignores intermediate `BACKLOG <-> TODO` grooming moves to stop board-triage spam. |
| `sprint.started` | **ON** | `REALTIME` | None | Posts sprint goal, dates, ticket count, total points, and link to active board. |
| `sprint.completed` | **ON** | `REALTIME` | None | Posts completed vs. committed points, rolled-over count, and link to frozen report. |
| `ticket.overdue_digest` | **ON** | `DIGEST` (`09:15` local) | 1 summary msg/day | Lists tickets past `due_date` in non-terminal states; skipped completely if count == 0 (zero "nothing overdue!" noise). |
| `ticket.comment_added` | OFF | `REALTIME` | 60s coalesce | Opt-in per project (mentions already notify without turning on every comment). |
| `ticket.metadata_edited` | **ALWAYS OFF** | — | — | Title/label/rank edits NEVER spam Slack. |

### 4.1 Quiet Hours & Mute Controls
* **Project Quiet Hours:** Configured per binding (default `20:00–08:00` org timezone, weekends optional). Non-`URGENT` real-time alerts arriving during quiet hours are automatically deferred to `next_attempt_at = quiet_hours_end` (or rolled into morning digest). `ticket.blocked` on `URGENT` tickets can optionally bypass quiet hours.
* **User Mute Rules:** Users can disable Slack `@<user>` pings for their own account in Profile Preferences (`slack_mentions_enabled=false`) while keeping in-app notifications active.

---

## 5. Message Templates (Block Kit)

All Slack payloads use clean **Slack Block Kit** JSON with plain-text `text` fallback for push notifications and accessibility. No decorative emoji spam — clean structured key-value fields and direct deep links to `APP_BASE_URL`:

```json
{
  "channel": "C07COREPRIVATE",
  "text": "[CORE-142] Blocked: Payment webhook retry loops on 502",
  "blocks": [
    {
      "type": "header",
      "text": { "type": "plain_text", "text": "BLOCKED  •  CORE-142", "emoji": false }
    },
    {
      "type": "section",
      "text": {
        "type": "mrkdwn",
        "text": "*<https://pm.office.local/p/CORE/tickets/CORE-142|CORE-142: Payment webhook retry loops on 502>*\n*Reason:* Waiting on staging API key rotation from partner gateway."
      }
    },
    {
      "type": "context",
      "elements": [
        { "type": "mrkdwn", "text": "*Project:* CORE  |  *Priority:* High  |  *Assignee:* <@U04ARJUN>  |  *Flagged by:* Arjun" }
      ]
    }
  ]
}
```

---

## 6. Transactional Outbox, Rate Limits, Retries & DLQ (`REQ-061`, `REQ-062`)

```mermaid
sequenceDiagram
    participant API as FastAPI Mutation
    participant PG as PostgreSQL (Single TX)
    participant Worker as Outbox Worker
    participant Slack as Slack API / fake-slack

    API->>PG: BEGIN; UPDATE tickets; INSERT audit_events; INSERT notification_outbox; COMMIT;
    API-->>Client: 200 OK (<150ms, never waits on Slack)
    PG-->>Worker: NOTIFY outbox_ready (plus 500ms fallback poll)
    Worker->>PG: SELECT ... FROM notification_outbox WHERE status IN ('PENDING','RETRYING') AND next_attempt_at <= NOW() FOR UPDATE SKIP LOCKED LIMIT 20
    Worker->>Worker: Run Isolation Guard (project_id == binding.project_id)
    Worker->>Slack: POST chat.postMessage (per-channel token bucket <= 1/sec)
    alt 200 OK
        Worker->>PG: UPDATE outbox SET status='SENT'; INSERT notification_deliveries
    else 429 Rate Limited
        Worker->>PG: UPDATE outbox SET status='RETRYING', next_attempt_at = NOW() + Retry-After + jitter
    else 5xx / Network Timeout
        Worker->>PG: Exponential backoff (10s, 30s, 2m, 10m, 30m) -> DLQ after 5 attempts
    else Permanent Error (channel_not_found / not_in_channel / is_archived / invalid_auth)
        Worker->>PG: UPDATE outbox SET status='CONFIG_ERROR'; UPDATE binding SET status='DEGRADED'; Emit admin alert
    end
```

* **Per-Channel Pacing:** Worker maintains an in-memory per-channel last-sent timestamp (`>= 1.05s` spacing per `slack_channel_id`) so bulk actions (e.g., 15 tickets updated in a sprint rollover) never trigger Slack `429` storms.
* **Coalescing Window:** Events with `coalesce_sec > 0` set initial `next_attempt_at = NOW() + coalesce_sec` and upsert on `dedupe_key = "{project_id}:{ticket_id}:{event_type}:{window_bucket}"`, collapsing 5 rapid clicks into 1 clean Slack post.
* **Delivery Log & Replay UI (`REQ-062`):** Project Admins and Org Admins view `notification_deliveries` filtered by project (timestamp, event type, ticket key, HTTP status, latency ms, error code) and can click **Retry** on any `DLQ` or `CONFIG_ERROR` item (after fixing channel membership) to reset `status='PENDING', attempts=0`.

---

## 7. Multi-Channel Notification Abstraction (`REQ-063`)

Domain modules NEVER import Slack libraries. They emit typed domain events to `notifications.service.enqueue_event(tx, event)`.

```python
class NotificationChannel(Protocol):
    channel_type: Literal["slack", "in_app", "email", "webhook"]
    async def validate_config(self, config: ChannelConfig) -> ValidationResult: ...
    async def deliver(self, envelope: OutboxEnvelope) -> DeliveryOutcome: ...
```

* **MVP Implementations:** `InAppChannel` (writes `in_app_notifications` + Postgres `NOTIFY user_events:<uid>`) and `SlackChannel` (Block Kit renderer + Web API client).
* **v1 Plug-Ins:** `SmtpEmailChannel` and `SignedWebhookChannel` implement the exact same protocol and consume the same `notification_outbox` without touching ticket/sprint code.

---

## 8. Agent-Driven Setup, Prepared Manifest & Local `fake-slack` Harness

### 8.1 Prepared Slack App Manifest (`infra/slack/app-manifest.yaml`)
The Setup Agent writes this ready-to-import YAML manifest directly into the repo so at Gate `HG-003` the human only pastes it into `[api.slack.com/apps](https://api.slack.com/apps) -> Create New App -> From a manifest`, clicks Install, and supplies the two tokens:

```yaml
display_information:
  name: AegisPM
  description: Locally hosted office project management alerts (isolated per project)
  background_color: "#181C24"
features:
  bot_user:
    display_name: AegisPM
    always_online: true
  slash_commands:
    - command: /aegis
      description: Query or create tickets in this project's bound channel (v1)
      usage_hint: "[my | blocked | create <title>]"
      should_escape: false
oauth_config:
  scopes:
    bot:
      - chat:write
      - groups:read
      - groups:write
      - channels:read
      - users:read
      - users:read.email
      - commands
settings:
  org_deploy_enabled: false
  socket_mode_enabled: true
  token_rotation_enabled: false
```

* **Auto-Create vs. Manual Bind Fallback (`OQ-004`):**
  * After `HG-003`, the agent runs `uv run aegis-cli slack verify`, calling `auth.test` and inspecting granted bot scopes.
  * If `groups:write` is present: Project Admins (or agent CLI) can click **Create Private Project Channel** (`conversations.create(name="proj-<key>", is_private=true)` + auto-invite project members whose Slack email matches).
  * If workspace admin strips `groups:write`: UI & CLI smoothly fall back to **Bind Existing Private Channel** (admin invites `@AegisPM` to `#proj-<key>` in Slack and selects/enters the channel ID; `aegispm` verifies `is_private=true` and `is_member=true`).

### 8.2 Offline Local `tools/fake-slack` Server (`ADR-014`, `ASM-024`)
Built by the Setup Agent in Milestone 0 (~250 lines of FastAPI + WebSockets running in Docker Compose dev/CI):
* Implements `/api/auth.test`, `/api/apps.connections.open`, `/api/chat.postMessage`, `/api/conversations.info`, `/api/conversations.list`, `/api/conversations.create`, `/api/users.lookupByEmail`, plus a Socket Mode WebSocket endpoint.
* Exposes test-control endpoints (`POST /_admin/fault-inject` for `429 Retry-After`, `500`, `channel_not_found`, `is_archived`, network timeout; `GET /_admin/messages?channel=<id>` for automated assertions).
* Enables 100% of development, E2E Playwright runs, chaos tests, and cross-project isolation tests to execute completely offline before `HG-003` is ever signed.
