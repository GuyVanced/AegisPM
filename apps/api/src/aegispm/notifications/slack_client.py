"""SlackChannel NotificationChannel implementation (Web API + Socket Mode, fake & live)."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx
import structlog
from websockets.asyncio.client import connect as ws_connect

from aegispm.notifications.channels import (
    ChannelConfig,
    ChannelType,
    DeliveryOutcome,
    OutboxEnvelope,
    ValidationResult,
)
from aegispm.notifications.crypto import redact_slack_tokens
from aegispm.notifications.isolation_guard import resolve_slack_bot_token, verify_slack_channel
from aegispm.shared.config import get_settings
from aegispm.shared.errors import AegisError

log = structlog.get_logger(__name__)

PERMANENT_SLACK_ERRORS: frozenset[str] = frozenset(
    {
        "channel_not_found",
        "not_in_channel",
        "is_archived",
        "invalid_auth",
        "not_authed",
        "account_inactive",
        "token_revoked",
        "missing_scope",
        "restricted_action",
        "ekm_access_denied",
    }
)


def _parse_retry_after(raw: str | None) -> float:
    if raw is None:
        return 1.0
    try:
        return max(0.0, float(raw.strip()))
    except ValueError:
        return 1.0


def _safe_json(resp: httpx.Response) -> dict[str, Any]:
    if not resp.content:
        return {}
    try:
        parsed = resp.json()
        return parsed if isinstance(parsed, dict) else {}
    except ValueError:
        return {}


class SlackChannel:
    """Outbound-only Slack Web API + Socket Mode channel adapter (REQ-056, REQ-063)."""

    channel_type: ChannelType = "slack"

    def __init__(
        self,
        *,
        api_base_url: str | None = None,
        bot_token: str | None = None,
        app_token: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_sec: float = 10.0,
    ) -> None:
        self._api_base_url = api_base_url
        self._bot_token = bot_token
        self._app_token = app_token
        self._transport = transport
        self._timeout_sec = timeout_sec

    def _base_url(self) -> str:
        return (self._api_base_url or get_settings().slack_api_base_url).rstrip("/")

    async def validate_config(self, config: ChannelConfig) -> ValidationResult:
        """Verify target channel existence, privacy, archive status, and bot membership."""
        if not config.target_channel_id or not config.target_channel_id.strip():
            return ValidationResult(
                ok=False,
                error_code="CHANNEL_ID_REQUIRED",
                error_message="Target Slack channel ID is required.",
            )
        try:
            token = resolve_slack_bot_token(explicit_token=config.token or self._bot_token)
        except AegisError as exc:
            return ValidationResult(
                ok=False,
                channel_id=config.target_channel_id,
                error_code=exc.error_code,
                error_message=exc.detail,
            )
        return await verify_slack_channel(
            config.target_channel_id.strip(),
            bot_token=token,
            api_base_url=self._base_url(),
            transport=self._transport,
        )

    async def deliver(
        self,
        envelope: OutboxEnvelope,
        *,
        bot_token: str | None = None,
    ) -> DeliveryOutcome:
        """Deliver a single outbox envelope via Slack chat.postMessage."""
        payload = envelope.payload_json if isinstance(envelope.payload_json, dict) else {}
        channel_id = str(payload.get("channel") or "").strip()
        if not channel_id:
            return DeliveryOutcome(
                status="CONFIG_ERROR",
                error_code="CHANNEL_MISSING",
                error_message="Outbox payload is missing target Slack channel.",
            )
        try:
            token = resolve_slack_bot_token(explicit_token=bot_token or self._bot_token)
        except AegisError as exc:
            return DeliveryOutcome(
                status="CONFIG_ERROR",
                error_code=exc.error_code,
                error_message=redact_slack_tokens(exc.detail),
            )

        body: dict[str, Any] = {
            "channel": channel_id,
            "text": str(payload.get("text") or ""),
            "blocks": payload.get("blocks") or [],
        }
        if payload.get("thread_ts"):
            body["thread_ts"] = str(payload["thread_ts"])

        headers = {"Authorization": f"Bearer {token}"}
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self._timeout_sec, transport=self._transport) as client:
                resp = await client.post(
                    f"{self._base_url()}/chat.postMessage",
                    json=body,
                    headers=headers,
                )
        except httpx.HTTPError as exc:
            latency_ms = max(0, int((time.perf_counter() - start) * 1000))
            return DeliveryOutcome(
                status="RETRYING",
                http_status=None,
                latency_ms=latency_ms,
                error_code="NETWORK_ERROR",
                error_message=redact_slack_tokens(f"Slack transport error: {exc}"),
            )

        latency_ms = max(0, int((time.perf_counter() - start) * 1000))
        if resp.status_code == 429:
            retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
            return DeliveryOutcome(
                status="RETRYING",
                http_status=429,
                latency_ms=latency_ms,
                retry_after_sec=retry_after,
                error_code="ratelimited",
                error_message=f"Slack API rate limited (HTTP 429; retry_after={retry_after}s).",
            )
        if resp.status_code >= 500:
            return DeliveryOutcome(
                status="RETRYING",
                http_status=resp.status_code,
                latency_ms=latency_ms,
                error_code=f"HTTP_{resp.status_code}",
                error_message=f"Slack API returned transient HTTP {resp.status_code}.",
            )
        if resp.status_code >= 400:
            return DeliveryOutcome(
                status="CONFIG_ERROR",
                http_status=resp.status_code,
                latency_ms=latency_ms,
                error_code=f"HTTP_{resp.status_code}",
                error_message=f"Slack API rejected request with HTTP {resp.status_code}.",
            )

        data = _safe_json(resp)
        if data.get("ok") is True:
            return DeliveryOutcome(
                status="SENT",
                http_status=resp.status_code,
                latency_ms=latency_ms,
                provider_message_ts=str(data.get("ts") or ""),
            )

        err = str(data.get("error") or "slack_error")
        if err in PERMANENT_SLACK_ERRORS:
            return DeliveryOutcome(
                status="CONFIG_ERROR",
                http_status=resp.status_code,
                latency_ms=latency_ms,
                error_code=err,
                error_message=f"Permanent Slack error: {err}.",
            )
        return DeliveryOutcome(
            status="RETRYING",
            http_status=resp.status_code,
            latency_ms=latency_ms,
            error_code=err,
            error_message=f"Transient Slack error: {err}.",
        )

    def _resolve_socket_token(self) -> str | None:
        settings = get_settings()
        token = (self._app_token or settings.slack_app_token).strip()
        if token:
            return token
        return "fake-app-token" if settings.slack_mode == "fake" else None

    async def open_socket_mode_url(self) -> str | None:
        """Request an outbound-only Socket Mode WebSocket URL via apps.connections.open."""
        token = self._resolve_socket_token()
        if not token:
            return None
        try:
            async with httpx.AsyncClient(timeout=self._timeout_sec, transport=self._transport) as client:
                resp = await client.post(
                    f"{self._base_url()}/apps.connections.open",
                    headers={"Authorization": f"Bearer {token}"},
                )
        except httpx.HTTPError as exc:
            log.warning("slack_socket_open_failed", error=redact_slack_tokens(str(exc)))
            return None
        if resp.status_code >= 400:
            return None
        data = _safe_json(resp)
        if data.get("ok") is not True:
            return None
        url = data.get("url")
        return str(url) if isinstance(url, str) and url.startswith(("ws://", "wss://")) else None

    async def run_socket_mode_session(self, stop_event: asyncio.Event) -> None:
        """Maintain an outbound-only Socket Mode WebSocket connection and ack envelopes."""
        url = await self.open_socket_mode_url()
        if not url:
            return
        try:
            async with ws_connect(url) as ws:
                while not stop_event.is_set():
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
                    except TimeoutError:
                        continue
                    if isinstance(raw, bytes):
                        raw = raw.decode("utf-8", errors="replace")
                    try:
                        frame = json.loads(raw)
                    except ValueError:
                        continue
                    if isinstance(frame, dict) and frame.get("envelope_id"):
                        await ws.send(json.dumps({"envelope_id": frame["envelope_id"]}))
        except Exception as exc:
            log.warning("slack_socket_session_ended", error=redact_slack_tokens(str(exc)))
