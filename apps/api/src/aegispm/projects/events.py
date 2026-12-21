"""PostgreSQL LISTEN/NOTIFY publisher and SSE stream generator for project board events."""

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
from aegispm.projects.models import Project
from aegispm.projects.service import get_membership_role, to_project_context
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor
from aegispm.shared.config import get_settings
from aegispm.shared.db import get_session_factory
from aegispm.shared.errors import AegisError

_MAX_TICKET_KEYS = 50
_ALLOWED_ENVELOPE_KEYS: frozenset[str] = frozenset(
    {
        "event",
        "action",
        "project_id",
        "project_key",
        "ticket_key",
        "ticket_keys",
        "sprint_id",
        "version",
        "actor_id",
        "target_user_id",
    }
)


def project_events_channel(project_id: uuid.UUID) -> str:
    """Return canonical Postgres LISTEN/NOTIFY channel for a project (51 chars <= 63 byte limit)."""
    return f"project_events:{project_id}"


def _sanitize_envelope(payload: dict[str, Any]) -> dict[str, Any]:
    """Strip any non-envelope keys so confidential content never crosses PG NOTIFY / SSE."""
    clean: dict[str, Any] = {}
    for k, v in payload.items():
        if k not in _ALLOWED_ENVELOPE_KEYS or v is None:
            continue
        if k == "ticket_keys" and isinstance(v, list):
            clean[k] = [str(item) for item in v[:_MAX_TICKET_KEYS]]
        else:
            clean[k] = v
    return clean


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


async def emit_project_event(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    event: str,
    action: str | None = None,
    project_key: str | None = None,
    ticket_key: str | None = None,
    ticket_keys: list[str] | None = None,
    sprint_id: uuid.UUID | None = None,
    version: int | None = None,
    actor_id: uuid.UUID | None = None,
    target_user_id: uuid.UUID | None = None,
) -> None:
    """Publish a minimal invalidation envelope over transactional pg_notify."""
    raw_payload: dict[str, Any] = {
        "event": event,
        "action": action,
        "project_id": str(project_id),
        "project_key": project_key,
        "ticket_key": ticket_key,
        "ticket_keys": ticket_keys,
        "sprint_id": str(sprint_id) if sprint_id is not None else None,
        "version": version,
        "actor_id": str(actor_id) if actor_id is not None else None,
        "target_user_id": str(target_user_id) if target_user_id is not None else None,
    }
    safe_payload = _sanitize_envelope(raw_payload)
    await session.execute(
        text("SELECT pg_notify(:channel, :payload)"),
        {
            "channel": project_events_channel(project_id),
            "payload": json.dumps(safe_payload, separators=(",", ":")),
        },
    )


def _psycopg_dsn() -> str:
    raw = get_settings().database_url
    if raw.startswith("postgresql+psycopg://"):
        return "postgresql://" + raw.removeprefix("postgresql+psycopg://")
    return raw


async def _has_project_read_access(
    *,
    actor: Actor,
    project_id: uuid.UUID,
    override: bool,
) -> bool:
    async with get_session_factory()() as session:
        user_status = await session.scalar(select(User.status).where(User.id == actor.user_id))
        if user_status != "ACTIVE":
            return False
        project = await session.scalar(
            select(Project).where(Project.id == project_id, Project.org_id == actor.org_id)
        )
        if project is None:
            return False
        role = await get_membership_role(session, project.id, actor.user_id)
        try:
            authorize_project(
                actor,
                "project:read",
                to_project_context(project),
                role,
                override=override,
            )
        except AegisError:
            return False
        return True


async def stream_project_events(
    *,
    actor: Actor,
    project_id: uuid.UUID,
    project_key: str,
    override: bool = False,
    is_disconnected: Callable[[], Awaitable[bool]] | None = None,
    heartbeat_seconds: float = 25.0,
    revalidate_seconds: float = 60.0,
    max_events: int | None = None,
) -> AsyncIterator[str]:
    """Stream minimal project-scoped SSE envelopes backed by Postgres LISTEN/NOTIFY."""
    channel = project_events_channel(project_id)
    dsn = _psycopg_dsn()
    conn = await psycopg.AsyncConnection.connect(dsn, autocommit=True)
    seq = 0
    sent_events = 0
    last_revalidated = time.monotonic()

    try:
        async with conn.cursor() as cur:
            await cur.execute(sql.SQL("LISTEN {}").format(sql.Identifier(channel)))

        yield format_sse_frame(
            event="connected",
            data={"status": "connected", "project_id": str(project_id), "project_key": project_key},
        )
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
                event_name = str(envelope.get("event") or "ticket.changed")
                if event_name == "membership.revoked":
                    if envelope.get("target_user_id") == str(actor.user_id):
                        return
                    continue
                envelope.pop("target_user_id", None)
                envelope["event"] = event_name
                seq += 1
                sent_events += 1
                yield format_sse_frame(event=event_name, data=envelope, event_id=str(seq))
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
                    if not await _has_project_read_access(
                        actor=actor,
                        project_id=project_id,
                        override=override,
                    ):
                        return
                yield ": heartbeat\n\n"
    finally:
        await conn.close()
