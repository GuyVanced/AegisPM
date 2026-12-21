"""PostgreSQL LISTEN/NOTIFY publisher and SSE stream generator for user notifications."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import psycopg
from psycopg import sql
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.identity.models import User
from aegispm.shared.config import get_settings
from aegispm.shared.db import get_session_factory

_ALLOWED_ENVELOPE_KEYS: frozenset[str] = frozenset(
    {"event", "notification_id", "event_type", "project_id", "ticket_id", "actor_id"}
)


def user_events_channel(user_id: uuid.UUID) -> str:
    """Return canonical Postgres LISTEN/NOTIFY channel for a user (48 chars <= 63 byte limit)."""
    return f"user_events:{user_id}"


def _sanitize_envelope(payload: dict[str, Any]) -> dict[str, Any]:
    """Strip any non-envelope keys so confidential body PII never crosses PG NOTIFY / SSE."""
    return {k: v for k, v in payload.items() if k in _ALLOWED_ENVELOPE_KEYS and v is not None}


def format_sse_frame(
    *,
    event: str,
    data: dict[str, Any],
    event_id: str | None = None,
) -> str:
    lines: list[str] = []
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    lines.append(f"data: {json.dumps(data, separators=(',', ':'))}")
    return "\n".join(lines) + "\n\n"


async def emit_user_notification_event(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    payload: dict[str, Any],
) -> None:
    """Publish a minimal invalidation envelope over transactional pg_notify."""
    safe_payload = _sanitize_envelope(payload)
    if "event" not in safe_payload:
        safe_payload["event"] = "notification.created"
    await session.execute(
        text("SELECT pg_notify(:channel, :payload)"),
        {
            "channel": user_events_channel(user_id),
            "payload": json.dumps(safe_payload, separators=(",", ":")),
        },
    )


def _psycopg_dsn() -> str:
    raw = get_settings().database_url
    if raw.startswith("postgresql+psycopg://"):
        return "postgresql://" + raw.removeprefix("postgresql+psycopg://")
    return raw


async def _is_user_active(user_id: uuid.UUID) -> bool:
    async with get_session_factory()() as session:
        status = await session.scalar(select(User.status).where(User.id == user_id))
        return status == "ACTIVE"


async def stream_user_notifications(
    *,
    user_id: uuid.UUID,
    is_disconnected: Callable[[], Awaitable[bool]] | None = None,
    heartbeat_seconds: float = 25.0,
    revalidate_seconds: float = 60.0,
    max_events: int | None = None,
) -> AsyncIterator[str]:
    """Stream minimal SSE invalidation envelopes backed by Postgres LISTEN/NOTIFY."""
    channel = user_events_channel(user_id)
    dsn = _psycopg_dsn()
    conn = await psycopg.AsyncConnection.connect(dsn, autocommit=True)
    seq = 0
    sent_events = 0
    last_revalidated = time.monotonic()

    try:
        async with conn.cursor() as cur:
            await cur.execute(sql.SQL("LISTEN {}").format(sql.Identifier(channel)))

        yield format_sse_frame(event="connected", data={"status": "connected"})
        if max_events is not None and max_events <= 0:
            return

        while True:
            if is_disconnected is not None and await is_disconnected():
                return

            received_any = False
            async for notify in conn.notifies(timeout=heartbeat_seconds):
                received_any = True
                try:
                    parsed = json.loads(notify.payload)
                    envelope = _sanitize_envelope(parsed) if isinstance(parsed, dict) else {}
                except json.JSONDecodeError:
                    envelope = {}
                event_name = str(envelope.get("event") or "notification.created")
                envelope["event"] = event_name
                seq += 1
                sent_events += 1
                yield format_sse_frame(event=event_name, data=envelope, event_id=str(seq))
                if event_name == "user.deactivated":
                    return
                if max_events is not None and sent_events >= max_events:
                    return
                if is_disconnected is not None and await is_disconnected():
                    return

            if not received_any:
                if is_disconnected is not None and await is_disconnected():
                    return
                now = time.monotonic()
                if now - last_revalidated >= revalidate_seconds:
                    last_revalidated = now
                    if not await _is_user_active(user_id):
                        return
                yield ": heartbeat\n\n"
    finally:
        await conn.close()
