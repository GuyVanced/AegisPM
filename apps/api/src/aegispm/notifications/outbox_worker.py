"""Transactional outbox worker, per-channel pacing, and 429/DLQ retries (REQ-061)."""

from __future__ import annotations

import asyncio
import contextlib
import random
import socket
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Literal

import psycopg
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aegispm.audit.service import record_audit_event
from aegispm.notifications.channels import ChannelType, DeliveryOutcome, OutboxEnvelope
from aegispm.notifications.crypto import redact_slack_tokens
from aegispm.notifications.isolation_guard import resolve_slack_bot_token, verify_outbox_isolation
from aegispm.notifications.models import NotificationDelivery, NotificationOutbox, ProjectSlackBinding
from aegispm.notifications.outbox_digest import run_overdue_digest_sweep as run_overdue_digest_sweep
from aegispm.notifications.service import create_in_app_notification
from aegispm.notifications.slack_client import SlackChannel
from aegispm.projects.models import Project
from aegispm.shared.config import get_settings
from aegispm.shared.db import get_session_factory
from aegispm.shared.errors import AegisError

log = structlog.get_logger(__name__)

MAX_OUTBOX_ATTEMPTS = 5
BACKOFF_SCHEDULE_SECONDS: tuple[int, ...] = (10, 30, 120, 600, 1800)
MIN_CHANNEL_SPACING_SECONDS = 1.05
POLL_FALLBACK_SECONDS = 0.5
BATCH_LIMIT = 20


def _psycopg_dsn() -> str:
    raw = get_settings().database_url
    prefix = "postgresql+psycopg://"
    return "postgresql://" + raw.removeprefix(prefix) if raw.startswith(prefix) else raw


def _as_channel_type(raw: str) -> ChannelType:
    if raw in ("slack", "in_app", "email", "webhook"):
        return raw  # type: ignore[return-value]
    return "slack"


def compute_retry_delay_seconds(
    *, attempt: int, retry_after_sec: float | None, rng: random.Random | None = None
) -> float:
    """Honor Retry-After + jitter on 429, else apply 10s/30s/2m/10m/30m exponential backoff."""
    if retry_after_sec is not None:
        return max(0.0, retry_after_sec) + (rng or random).uniform(0.05, 0.25)
    idx = min(max(attempt - 1, 0), len(BACKOFF_SCHEDULE_SECONDS) - 1)
    return float(BACKOFF_SCHEDULE_SECONDS[idx])


class ChannelPacer:
    """Per-channel monotonic pacing enforcing >= 1.05s between consecutive posts."""

    def __init__(
        self,
        *,
        min_spacing_sec: float = MIN_CHANNEL_SPACING_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._min_spacing_sec = min_spacing_sec
        self._clock = clock
        self._sleeper = sleeper
        self._last_sent: dict[str, float] = {}

    async def wait_turn(self, channel_id: str) -> float:
        """Sleep if needed so consecutive sends to channel_id stay >= min_spacing_sec apart."""
        waited = 0.0
        last = self._last_sent.get(channel_id)
        if last is not None:
            elapsed = self._clock() - last
            if elapsed < self._min_spacing_sec:
                waited = self._min_spacing_sec - elapsed
                await self._sleeper(waited)
        self._last_sent[channel_id] = self._clock()
        return waited


async def _mark_binding_degraded(
    session: AsyncSession,
    *,
    outbox: NotificationOutbox,
    binding: ProjectSlackBinding,
    project: Project,
    error_code: str,
    error_message: str,
    now: datetime,
) -> None:
    binding.status = "DEGRADED"
    binding.updated_at = now
    await record_audit_event(
        session,
        org_id=outbox.org_id,
        action="slack.binding_degraded",
        resource_type="project_slack_binding",
        resource_id=str(binding.id),
        project_id=outbox.project_id,
        after_json={
            "binding_id": str(binding.id),
            "outbox_id": str(outbox.id),
            "error_code": error_code,
            "error_message": error_message,
        },
    )
    if binding.created_by is not None:
        await create_in_app_notification(
            session,
            recipient_user_id=binding.created_by,
            project_id=project.id,
            ticket_id=None,
            event_type="slack.binding_degraded",
            title=f"[{project.key}] Slack channel binding degraded",
            body=f"Delivery failed ({error_code}): {error_message}",
        )


class OutboxWorker:
    """PostgreSQL FOR UPDATE SKIP LOCKED outbox processor with LISTEN wakeup & 500ms fallback."""

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        channel: SlackChannel | None = None,
        worker_id: str | None = None,
        pacer: ChannelPacer | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._channel = channel or SlackChannel()
        self._worker_id = worker_id or f"worker-{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
        self._pacer = pacer or ChannelPacer()
        self._rng = rng

    def _sf(self) -> async_sessionmaker[AsyncSession]:
        return self._session_factory or get_session_factory()

    async def _claim_due_ids(self, *, now: datetime, limit: int) -> list[uuid.UUID]:
        async with self._sf()() as session:
            stmt = (
                select(NotificationOutbox)
                .where(
                    NotificationOutbox.status.in_(["PENDING", "RETRYING"]),
                    NotificationOutbox.next_attempt_at <= now,
                )
                .order_by(NotificationOutbox.next_attempt_at.asc(), NotificationOutbox.created_at.asc())
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
            ids: list[uuid.UUID] = []
            for row in (await session.scalars(stmt)).all():
                row.status = "PROCESSING"
                row.locked_by, row.locked_at, row.updated_at = self._worker_id, now, now
                ids.append(row.id)
            await session.commit()
            return ids

    async def _deliver_one(self, outbox_id: uuid.UUID, *, now: datetime) -> None:
        async with self._sf()() as session:
            outbox = await session.get(NotificationOutbox, outbox_id)
            if outbox is None:
                return
            iso = await verify_outbox_isolation(session, outbox)
            if not iso.ok or iso.binding is None or iso.project is None:
                await session.commit()
                return
            binding, project = iso.binding, iso.project
            try:
                bot_token = resolve_slack_bot_token(binding)
            except AegisError as exc:
                safe_detail = redact_slack_tokens(exc.detail)
                outcome = DeliveryOutcome(
                    status="CONFIG_ERROR", error_code=exc.error_code, error_message=safe_detail
                )
            else:
                target_ch = str(outbox.payload_json.get("channel") or binding.slack_channel_id)
                await self._pacer.wait_turn(target_ch)
                envelope = OutboxEnvelope(
                    outbox_id=outbox.id,
                    org_id=outbox.org_id,
                    project_id=outbox.project_id,
                    binding_id=outbox.binding_id,
                    channel_type=_as_channel_type(outbox.channel_type),
                    event_type=outbox.event_type,
                    dedupe_key=outbox.dedupe_key,
                    payload_json=dict(outbox.payload_json),
                    attempts=outbox.attempts,
                )
                outcome = await self._channel.deliver(envelope, bot_token=bot_token)
            await self._apply_outcome(
                session, outbox=outbox, binding=binding, project=project, outcome=outcome, now=now
            )
            await session.commit()

    async def _apply_outcome(
        self,
        session: AsyncSession,
        *,
        outbox: NotificationOutbox,
        binding: ProjectSlackBinding,
        project: Project,
        outcome: DeliveryOutcome,
        now: datetime,
    ) -> None:
        attempt = outbox.attempts + 1
        outbox.attempts, outbox.locked_by, outbox.locked_at, outbox.updated_at = attempt, None, None, now
        safe_err = redact_slack_tokens(outcome.error_message) if outcome.error_message else None
        delivery_status: Literal["SENT", "RETRYING", "DLQ", "CONFIG_ERROR"] = outcome.status
        if outcome.status == "SENT":
            outbox.status, outbox.last_error = "SENT", None
        elif outcome.status == "CONFIG_ERROR":
            outbox.status = "CONFIG_ERROR"
            outbox.last_error = safe_err or outcome.error_code or "config_error"
            await _mark_binding_degraded(
                session,
                outbox=outbox,
                binding=binding,
                project=project,
                error_code=outcome.error_code or "CONFIG_ERROR",
                error_message=outbox.last_error,
                now=now,
            )
        elif attempt >= MAX_OUTBOX_ATTEMPTS:
            delivery_status = outbox.status = "DLQ"
            outbox.last_error = safe_err or outcome.error_code or "max_attempts_exceeded"
        else:
            delay = compute_retry_delay_seconds(
                attempt=attempt, retry_after_sec=outcome.retry_after_sec, rng=self._rng
            )
            delivery_status = outbox.status = "RETRYING"
            outbox.next_attempt_at = now + timedelta(seconds=delay)
            outbox.last_error = safe_err or outcome.error_code or "transient_error"
        session.add(
            NotificationDelivery(
                outbox_id=outbox.id,
                project_id=outbox.project_id,
                binding_id=binding.id,
                attempt_number=attempt,
                status=delivery_status,
                http_status=outcome.http_status,
                latency_ms=outcome.latency_ms,
                error_code=outcome.error_code,
                error_message=safe_err,
                provider_message_ts=outcome.provider_message_ts,
            )
        )

    async def process_batch(self, *, now: datetime | None = None, limit: int = BATCH_LIMIT) -> int:
        """Claim and process up to `limit` due outbox rows. Returns number of rows processed."""
        current_now = (now or datetime.now(UTC)).astimezone(UTC)
        claimed_ids = await self._claim_due_ids(now=current_now, limit=limit)
        for outbox_id in claimed_ids:
            await self._deliver_one(outbox_id, now=current_now)
        return len(claimed_ids)

    async def run_forever(self, stop_event: asyncio.Event, *, digest_interval_sec: float = 60.0) -> None:
        """Listen on PostgreSQL NOTIFY outbox_ready with 500ms fallback poll and digest sweep."""
        last_digest = 0.0
        while not stop_event.is_set():
            conn: psycopg.AsyncConnection[tuple[object, ...]] | None = None
            try:
                conn = await psycopg.AsyncConnection.connect(_psycopg_dsn(), autocommit=True)
                async with conn.cursor() as cur:
                    await cur.execute("LISTEN outbox_ready")
                while not stop_event.is_set():
                    while not stop_event.is_set() and await self.process_batch() > 0:
                        continue
                    now_mono = time.monotonic()
                    if now_mono - last_digest >= digest_interval_sec:
                        last_digest = now_mono
                        async with self._sf()() as session:
                            await run_overdue_digest_sweep(session)
                            await session.commit()
                    async for _notify in conn.notifies(timeout=POLL_FALLBACK_SECONDS):
                        break
            except Exception as exc:
                log.warning("outbox_worker_loop_error", error=redact_slack_tokens(str(exc)))
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop_event.wait(), timeout=POLL_FALLBACK_SECONDS)
            finally:
                if conn is not None:
                    with contextlib.suppress(Exception):
                        await conn.close()
