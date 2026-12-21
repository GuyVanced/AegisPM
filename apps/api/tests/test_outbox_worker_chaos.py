"""Offline chaos, pacing, 429/DLQ, isolation & overdue digest tests for OutboxWorker (TASK-034)."""

from __future__ import annotations

import importlib.util
import pathlib
import random
import sys
import uuid
from collections.abc import Generator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from aegispm.audit.models import AuditEvent
from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.notifications.channels import (
    ChannelConfig,
    DomainNotificationEvent,
    NotificationChannel,
)
from aegispm.notifications.models import (
    InAppNotification,
    NotificationDelivery,
    NotificationOutbox,
    NotificationRule,
    ProjectSlackBinding,
)
from aegispm.notifications.outbox_service import enqueue_event
from aegispm.notifications.outbox_worker import (
    BACKOFF_SCHEDULE_SECONDS,
    ChannelPacer,
    OutboxWorker,
    run_overdue_digest_sweep,
)
from aegispm.notifications.slack_client import SlackChannel
from aegispm.projects.service import create_project
from aegispm.shared.config import get_settings
from aegispm.shared.db import get_session_factory, reset_db_engine
from aegispm.tickets.models import Ticket
from tests.conftest import run_async


def _load_fake_slack_app() -> Any:
    root = pathlib.Path(__file__).resolve().parents[3]
    app_path = root / "tools" / "fake-slack" / "src" / "fake_slack" / "app.py"
    spec = importlib.util.spec_from_file_location("fake_slack_chaos_app", app_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["fake_slack_chaos_app"] = mod
    spec.loader.exec_module(mod)
    return mod.app


@pytest.fixture()
def chaos_env(
    test_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> Generator[tuple[Any, TestClient, httpx.ASGITransport], None, None]:
    monkeypatch.setenv("DATABASE_URL", test_database_url)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("SLACK_MODE", "fake")
    monkeypatch.setenv("SLACK_API_BASE_URL", "http://fake-slack.local/api")
    get_settings.cache_clear()
    reset_db_engine()

    fs_app = _load_fake_slack_app()
    fs_client = TestClient(fs_app)
    fs_client.post("/_admin/reset")
    transport = httpx.ASGITransport(app=fs_app)

    async def _drain_stale() -> None:
        async with get_session_factory()() as s:
            await s.execute(
                update(NotificationOutbox)
                .where(NotificationOutbox.status.in_(["PENDING", "RETRYING", "PROCESSING"]))
                .values(status="SENT")
            )
            await s.commit()

    run_async(_drain_stale())
    reset_db_engine()
    yield fs_app, fs_client, transport
    reset_db_engine()
    get_settings.cache_clear()


def _create_fake_channel(fs_client: TestClient, name: str) -> str:
    resp = fs_client.post("/api/conversations.create", json={"name": name, "is_private": True})
    assert resp.status_code == 200 and resp.json()["ok"] is True
    return str(resp.json()["channel"]["id"])


async def _seed_bound_project(
    channel_id: str,
    *,
    digest_time_local: str = "09:15",
    org_tz: str = "UTC",
) -> dict[str, Any]:
    suffix = uuid.uuid4().hex[:5].upper()
    pw = "OutboxChaos!2026"
    admin_email = f"ow.admin.{suffix.lower()}@office.local"
    async with get_session_factory()() as s:
        res = await ensure_org_and_admin(
            s,
            org_name="Test Org",
            org_slug="office-engineering",
            timezone=org_tz,
            admin_email="admin.auth@office.local",
            admin_name="Auth Admin",
            admin_password=pw,
        )
        await ensure_user(
            s,
            org_id=res.org_id,
            email=admin_email,
            display_name="Outbox Admin",
            global_role="ORG_MEMBER",
            status="ACTIVE",
            password=pw,
        )
        user = await s.scalar(select(User).where(User.email == admin_email))
        assert user is not None
        project = await create_project(
            s,
            org_id=res.org_id,
            creator_id=user.id,
            key=f"OW{suffix[:4]}",
            name=f"Outbox Project {suffix}",
            description=None,
            template_type="SOFTWARE_SCRUM",
        )
        binding = ProjectSlackBinding(
            project_id=project.id,
            slack_channel_id=channel_id,
            slack_channel_name=f"proj-{project.key.lower()}",
            is_private=True,
            allow_public_channel=False,
            status="ACTIVE",
            digest_time_local=digest_time_local,
            created_by=user.id,
        )
        s.add(binding)
        await s.commit()
        return {
            "org_id": res.org_id,
            "user_id": user.id,
            "project_id": project.id,
            "project_key": project.key,
            "binding_id": binding.id,
            "channel_id": channel_id,
        }


def _blocked_event(ctx: dict[str, Any], *, title: str, occurred_at: datetime) -> DomainNotificationEvent:
    return DomainNotificationEvent(
        org_id=ctx["org_id"],
        project_id=ctx["project_id"],
        project_key=ctx["project_key"],
        event_type="ticket.blocked",
        actor_id=ctx["user_id"],
        actor_name="Outbox Admin",
        ticket_id=uuid.uuid4(),
        ticket_key=f"{ctx['project_key']}-1",
        ticket_title=title,
        priority="HIGH",
        blocker_reason="Waiting on upstream",
        occurred_at=occurred_at,
    )


def test_outbox_normal_delivery_via_fake_slack(
    chaos_env: tuple[Any, TestClient, httpx.ASGITransport],
) -> None:
    _fs_app, fs_client, transport = chaos_env
    ch_a = _create_fake_channel(fs_client, f"proj-norm-a-{uuid.uuid4().hex[:6]}")
    ch_b = _create_fake_channel(fs_client, f"proj-norm-b-{uuid.uuid4().hex[:6]}")
    t0 = datetime(2026, 12, 21, 10, 0, 0, tzinfo=UTC)

    async def _run() -> None:
        ctx = await _seed_bound_project(ch_a)
        channel = SlackChannel(api_base_url="http://fake-slack.local/api", transport=transport)
        assert isinstance(channel, NotificationChannel)

        val = await channel.validate_config(
            ChannelConfig(channel_type="slack", project_id=ctx["project_id"], target_channel_id=ch_a)
        )
        assert val.ok is True and val.is_private is True and val.is_member is True
        ws_url = await channel.open_socket_mode_url()
        assert ws_url is not None and ws_url.startswith("ws://")

        async with get_session_factory()() as s:
            row = await enqueue_event(s, _blocked_event(ctx, title="DB locked", occurred_at=t0))
            assert row is not None
            outbox_id = row.id
            await s.commit()

        worker = OutboxWorker(channel=channel)
        processed = await worker.process_batch(now=t0 + timedelta(seconds=1))
        assert processed == 1

        async with get_session_factory()() as s:
            outbox = await s.get(NotificationOutbox, outbox_id)
            assert outbox is not None
            assert outbox.status == "SENT"
            assert outbox.attempts == 1
            assert outbox.last_error is None
            d_stmt = select(NotificationDelivery).where(NotificationDelivery.outbox_id == outbox_id)
            deliveries = list((await s.scalars(d_stmt)).all())
            assert len(deliveries) == 1
            assert deliveries[0].status == "SENT"
            assert deliveries[0].http_status == 200
            assert deliveries[0].latency_ms is not None and deliveries[0].latency_ms >= 0
            assert deliveries[0].provider_message_ts

    run_async(_run())
    msgs_a = fs_client.get("/_admin/messages", params={"channel": ch_a}).json()
    msgs_b = fs_client.get("/_admin/messages", params={"channel": ch_b}).json()
    assert msgs_a["count"] == 1
    assert "DB locked" in msgs_a["messages"][0]["text"]
    assert msgs_b["count"] == 0


def test_outbox_429_honors_retry_after_and_recovers(
    chaos_env: tuple[Any, TestClient, httpx.ASGITransport],
) -> None:
    _fs_app, fs_client, transport = chaos_env
    ch = _create_fake_channel(fs_client, f"proj-429-{uuid.uuid4().hex[:6]}")
    fs_client.post(
        "/_admin/fault-inject",
        json={
            "endpoint": "chat.postMessage",
            "status_code": 429,
            "error_code": "ratelimited",
            "retry_after": 5,
            "count": 1,
        },
    )
    t0 = datetime(2026, 12, 21, 10, 0, 0, tzinfo=UTC)

    async def _run() -> None:
        ctx = await _seed_bound_project(ch)
        async with get_session_factory()() as s:
            row = await enqueue_event(s, _blocked_event(ctx, title="Rate limited", occurred_at=t0))
            assert row is not None
            outbox_id = row.id
            await s.commit()

        channel = SlackChannel(api_base_url="http://fake-slack.local/api", transport=transport)
        worker = OutboxWorker(channel=channel, rng=random.Random(42))  # noqa: S311

        assert await worker.process_batch(now=t0) == 1
        async with get_session_factory()() as s:
            outbox = await s.get(NotificationOutbox, outbox_id)
            assert outbox is not None
            assert outbox.status == "RETRYING"
            assert outbox.attempts == 1
            assert outbox.next_attempt_at >= t0 + timedelta(seconds=5)
            assert outbox.next_attempt_at <= t0 + timedelta(seconds=6)

        # Not due yet at +3s
        assert await worker.process_batch(now=t0 + timedelta(seconds=3)) == 0
        # Due and succeeds at +6s
        assert await worker.process_batch(now=t0 + timedelta(seconds=6)) == 1

        async with get_session_factory()() as s:
            outbox = await s.get(NotificationOutbox, outbox_id)
            assert outbox is not None and outbox.status == "SENT" and outbox.attempts == 2
            deliveries = list(
                (
                    await s.scalars(
                        select(NotificationDelivery)
                        .where(NotificationDelivery.outbox_id == outbox_id)
                        .order_by(NotificationDelivery.attempt_number.asc())
                    )
                ).all()
            )
            assert [d.status for d in deliveries] == ["RETRYING", "SENT"]
            assert deliveries[0].http_status == 429
            assert deliveries[0].error_code == "ratelimited"

    run_async(_run())
    assert fs_client.get("/_admin/messages", params={"channel": ch}).json()["count"] == 1


def test_outbox_5x_500_exponential_backoff_to_dlq(
    chaos_env: tuple[Any, TestClient, httpx.ASGITransport],
) -> None:
    _fs_app, fs_client, transport = chaos_env
    ch = _create_fake_channel(fs_client, f"proj-500-{uuid.uuid4().hex[:6]}")
    fs_client.post(
        "/_admin/fault-inject",
        json={"endpoint": "chat.postMessage", "status_code": 500, "error_code": "internal_error", "count": 5},
    )
    t = datetime(2026, 12, 21, 10, 0, 0, tzinfo=UTC)

    async def _run() -> None:
        nonlocal t
        ctx = await _seed_bound_project(ch)
        async with get_session_factory()() as s:
            row = await enqueue_event(s, _blocked_event(ctx, title="Server 500", occurred_at=t))
            assert row is not None
            outbox_id = row.id
            await s.commit()

        channel = SlackChannel(api_base_url="http://fake-slack.local/api", transport=transport)
        worker = OutboxWorker(channel=channel)

        for attempt in range(1, 6):
            assert await worker.process_batch(now=t) == 1
            async with get_session_factory()() as s:
                outbox = await s.get(NotificationOutbox, outbox_id)
                assert outbox is not None
                assert outbox.attempts == attempt
                if attempt < 5:
                    assert outbox.status == "RETRYING"
                    expected_delay = BACKOFF_SCHEDULE_SECONDS[attempt - 1]
                    assert outbox.next_attempt_at == t + timedelta(seconds=expected_delay)
                    t = outbox.next_attempt_at + timedelta(seconds=1)
                else:
                    assert outbox.status == "DLQ"

        # No further retries once in DLQ
        assert await worker.process_batch(now=t + timedelta(hours=2)) == 0
        async with get_session_factory()() as s:
            deliveries = list(
                (
                    await s.scalars(
                        select(NotificationDelivery)
                        .where(NotificationDelivery.outbox_id == outbox_id)
                        .order_by(NotificationDelivery.attempt_number.asc())
                    )
                ).all()
            )
            assert [d.status for d in deliveries] == ["RETRYING", "RETRYING", "RETRYING", "RETRYING", "DLQ"]
            assert all(d.http_status == 500 for d in deliveries)

    run_async(_run())


def test_outbox_permanent_error_marks_config_error_and_degraded(
    chaos_env: tuple[Any, TestClient, httpx.ASGITransport],
) -> None:
    _fs_app, fs_client, transport = chaos_env
    ch = _create_fake_channel(fs_client, f"proj-perm-{uuid.uuid4().hex[:6]}")
    fs_client.post(f"/_admin/channels/{ch}/membership", params={"is_member": "false"})
    t0 = datetime(2026, 12, 21, 10, 0, 0, tzinfo=UTC)

    async def _run() -> None:
        ctx = await _seed_bound_project(ch)
        async with get_session_factory()() as s:
            row = await enqueue_event(s, _blocked_event(ctx, title="Bot kicked", occurred_at=t0))
            assert row is not None
            outbox_id = row.id
            await s.commit()

        channel = SlackChannel(api_base_url="http://fake-slack.local/api", transport=transport)
        worker = OutboxWorker(channel=channel)
        assert await worker.process_batch(now=t0) == 1

        async with get_session_factory()() as s:
            outbox = await s.get(NotificationOutbox, outbox_id)
            binding = await s.get(ProjectSlackBinding, ctx["binding_id"])
            assert outbox is not None and outbox.status == "CONFIG_ERROR" and outbox.attempts == 1
            assert binding is not None and binding.status == "DEGRADED"
            delivery = await s.scalar(
                select(NotificationDelivery).where(NotificationDelivery.outbox_id == outbox_id)
            )
            assert delivery is not None
            assert delivery.status == "CONFIG_ERROR"
            assert delivery.error_code == "not_in_channel"
            audit = await s.scalar(
                select(AuditEvent).where(
                    AuditEvent.action == "slack.binding_degraded",
                    AuditEvent.resource_id == str(ctx["binding_id"]),
                )
            )
            assert audit is not None
            alert = await s.scalar(
                select(InAppNotification).where(
                    InAppNotification.user_id == ctx["user_id"],
                    InAppNotification.event_type == "slack.binding_degraded",
                )
            )
            assert alert is not None

    run_async(_run())


def test_outbox_worker_layer3_isolation_guard_blocks_cross_channel(
    chaos_env: tuple[Any, TestClient, httpx.ASGITransport],
) -> None:
    _fs_app, fs_client, transport = chaos_env
    ch_a = _create_fake_channel(fs_client, f"proj-iso-a-{uuid.uuid4().hex[:6]}")
    ch_b = _create_fake_channel(fs_client, f"proj-iso-b-{uuid.uuid4().hex[:6]}")
    t0 = datetime(2026, 12, 21, 10, 0, 0, tzinfo=UTC)

    async def _run() -> None:
        ctx = await _seed_bound_project(ch_a)
        async with get_session_factory()() as s:
            row = await enqueue_event(s, _blocked_event(ctx, title="Tampered channel", occurred_at=t0))
            assert row is not None
            outbox_id = row.id
            tampered = dict(row.payload_json)
            tampered["channel"] = ch_b
            row.payload_json = tampered
            await s.commit()

        channel = SlackChannel(api_base_url="http://fake-slack.local/api", transport=transport)
        worker = OutboxWorker(channel=channel)
        assert await worker.process_batch(now=t0) == 1

        async with get_session_factory()() as s:
            outbox = await s.get(NotificationOutbox, outbox_id)
            assert outbox is not None and outbox.status == "CONFIG_ERROR"
            assert outbox.last_error and "ISOLATION_GUARD_ABORT" in outbox.last_error
            audit = await s.scalar(
                select(AuditEvent).where(
                    AuditEvent.action == "ISOLATION_GUARD_ABORT",
                    AuditEvent.resource_id == str(outbox_id),
                )
            )
            assert audit is not None

    run_async(_run())
    assert fs_client.get("/_admin/messages", params={"channel": ch_a}).json()["count"] == 0
    assert fs_client.get("/_admin/messages", params={"channel": ch_b}).json()["count"] == 0


def test_outbox_per_channel_pacing_enforces_1_05s(
    chaos_env: tuple[Any, TestClient, httpx.ASGITransport],
) -> None:
    _fs_app, fs_client, transport = chaos_env
    ch_a = _create_fake_channel(fs_client, f"proj-pace-a-{uuid.uuid4().hex[:6]}")
    ch_b = _create_fake_channel(fs_client, f"proj-pace-b-{uuid.uuid4().hex[:6]}")
    t0 = datetime(2026, 12, 21, 10, 0, 0, tzinfo=UTC)

    clock_val = 0.0
    send_times: dict[str, list[float]] = {ch_a: [], ch_b: []}

    def fake_clock() -> float:
        return clock_val

    async def fake_sleep(delay: float) -> None:
        nonlocal clock_val
        clock_val += delay

    class RecordingSlackChannel(SlackChannel):
        async def deliver(self, envelope: Any, *, bot_token: str | None = None) -> Any:
            cid = str(envelope.payload_json.get("channel", ""))
            send_times.setdefault(cid, []).append(clock_val)
            return await super().deliver(envelope, bot_token=bot_token)

    async def _run() -> None:
        ctx_a = await _seed_bound_project(ch_a)
        ctx_b = await _seed_bound_project(ch_b)
        async with get_session_factory()() as s:
            for idx in range(3):
                r = await enqueue_event(s, _blocked_event(ctx_a, title=f"Burst {idx}", occurred_at=t0))
                assert r is not None
            rb = await enqueue_event(s, _blocked_event(ctx_b, title="Other channel", occurred_at=t0))
            assert rb is not None
            await s.commit()

        pacer = ChannelPacer(clock=fake_clock, sleeper=fake_sleep)
        channel = RecordingSlackChannel(api_base_url="http://fake-slack.local/api", transport=transport)
        worker = OutboxWorker(channel=channel, pacer=pacer)
        assert await worker.process_batch(now=t0 + timedelta(seconds=1)) == 4

    run_async(_run())
    assert len(send_times[ch_a]) == 3
    assert send_times[ch_a][1] - send_times[ch_a][0] >= 1.05 - 1e-9
    assert send_times[ch_a][2] - send_times[ch_a][1] >= 1.05 - 1e-9
    assert len(send_times[ch_b]) == 1
    assert fs_client.get("/_admin/messages", params={"channel": ch_a}).json()["count"] == 3
    assert fs_client.get("/_admin/messages", params={"channel": ch_b}).json()["count"] == 1


def test_overdue_digest_enqueues_once_and_skips_when_zero_overdue(
    chaos_env: tuple[Any, TestClient, httpx.ASGITransport],
) -> None:
    _fs_app, fs_client, transport = chaos_env
    ch_open = _create_fake_channel(fs_client, f"proj-dig-open-{uuid.uuid4().hex[:6]}")
    ch_disabled = _create_fake_channel(fs_client, f"proj-dig-off-{uuid.uuid4().hex[:6]}")
    now = datetime(2026, 12, 21, 9, 30, 0, tzinfo=UTC)

    async def _run() -> None:
        ctx_open = await _seed_bound_project(ch_open, digest_time_local="09:15", org_tz="UTC")
        ctx_off = await _seed_bound_project(ch_disabled, digest_time_local="09:15", org_tz="UTC")

        async with get_session_factory()() as s:
            # Disable overdue digest rule on ctx_off
            s.add(
                NotificationRule(
                    binding_id=ctx_off["binding_id"],
                    event_type="ticket.overdue_digest",
                    enabled=False,
                    delivery_mode="DIGEST",
                )
            )
            # Only a future ticket and an overdue DONE ticket on ctx_open -> 0 overdue open tickets
            s.add_all(
                [
                    Ticket(
                        org_id=ctx_open["org_id"],
                        project_id=ctx_open["project_id"],
                        ticket_number=1,
                        key=f"{ctx_open['project_key']}-1",
                        type="TASK",
                        title="Future ticket",
                        status_key="TODO",
                        priority="MEDIUM",
                        rank="0|hzzzzz:",
                        reporter_id=ctx_open["user_id"],
                        due_date=date(2026, 12, 25),
                    ),
                    Ticket(
                        org_id=ctx_open["org_id"],
                        project_id=ctx_open["project_id"],
                        ticket_number=2,
                        key=f"{ctx_open['project_key']}-2",
                        type="TASK",
                        title="Already done overdue",
                        status_key="DONE",
                        priority="HIGH",
                        rank="0|i00000:",
                        reporter_id=ctx_open["user_id"],
                        due_date=date(2026, 12, 18),
                    ),
                    Ticket(
                        org_id=ctx_off["org_id"],
                        project_id=ctx_off["project_id"],
                        ticket_number=1,
                        key=f"{ctx_off['project_key']}-1",
                        type="BUG",
                        title="Overdue on disabled rule",
                        status_key="TODO",
                        priority="HIGH",
                        rank="0|hzzzzz:",
                        reporter_id=ctx_off["user_id"],
                        due_date=date(2026, 12, 18),
                    ),
                ]
            )
            await s.commit()

        # Zero overdue non-terminal tickets on ctx_open; disabled on ctx_off -> 0 enqueued
        async with get_session_factory()() as s:
            assert await run_overdue_digest_sweep(s, now=now) == 0
            await s.commit()

        # Add 2 genuinely overdue open tickets on ctx_open
        async with get_session_factory()() as s:
            s.add_all(
                [
                    Ticket(
                        org_id=ctx_open["org_id"],
                        project_id=ctx_open["project_id"],
                        ticket_number=3,
                        key=f"{ctx_open['project_key']}-3",
                        type="BUG",
                        title="Past due alpha",
                        status_key="TODO",
                        priority="HIGH",
                        rank="0|i00001:",
                        reporter_id=ctx_open["user_id"],
                        due_date=date(2026, 12, 19),
                    ),
                    Ticket(
                        org_id=ctx_open["org_id"],
                        project_id=ctx_open["project_id"],
                        ticket_number=4,
                        key=f"{ctx_open['project_key']}-4",
                        type="STORY",
                        title="Past due beta",
                        status_key="IN_PROGRESS",
                        priority="MEDIUM",
                        rank="0|i00002:",
                        reporter_id=ctx_open["user_id"],
                        due_date=date(2026, 12, 20),
                    ),
                ]
            )
            await s.commit()

        # Before scheduled time (08:00 < 09:15) -> 0 enqueued
        async with get_session_factory()() as s:
            assert await run_overdue_digest_sweep(s, now=datetime(2026, 12, 21, 8, 0, tzinfo=UTC)) == 0
            await s.commit()

        # At 09:30 >= 09:15 -> 1 digest enqueued
        async with get_session_factory()() as s:
            assert await run_overdue_digest_sweep(s, now=now) == 1
            await s.commit()

        # Second run same day is deduplicated -> 0 enqueued
        async with get_session_factory()() as s:
            assert await run_overdue_digest_sweep(s, now=now + timedelta(minutes=10)) == 0
            await s.commit()

        ch = SlackChannel(api_base_url="http://fake-slack.local/api", transport=transport)
        worker = OutboxWorker(channel=ch)
        assert await worker.process_batch(now=now + timedelta(seconds=5)) == 1

    run_async(_run())
    msgs = fs_client.get("/_admin/messages", params={"channel": ch_open}).json()
    assert msgs["count"] == 1
    body_text = str(msgs["messages"][0]["blocks"])
    assert "Past due alpha" in body_text
    assert "Past due beta" in body_text
    assert "Already done overdue" not in body_text
    assert "Future ticket" not in body_text
    assert fs_client.get("/_admin/messages", params={"channel": ch_disabled}).json()["count"] == 0


def test_outbox_network_error_redacts_tokens(
    chaos_env: tuple[Any, TestClient, httpx.ASGITransport],
) -> None:
    _fs_app, fs_client, _transport = chaos_env
    ch = _create_fake_channel(fs_client, f"proj-net-{uuid.uuid4().hex[:6]}")
    t0 = datetime(2026, 12, 21, 10, 0, 0, tzinfo=UTC)

    fake_tok = "-".join(["xoxb", "999999", "supersecret", "token"])

    class FailingTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError(f"connection failed using {fake_tok}")

    async def _run() -> None:
        ctx = await _seed_bound_project(ch)
        async with get_session_factory()() as s:
            row = await enqueue_event(s, _blocked_event(ctx, title="Net error", occurred_at=t0))
            assert row is not None
            outbox_id = row.id
            await s.commit()

        worker = OutboxWorker(
            channel=SlackChannel(api_base_url="http://fake-slack.local/api", transport=FailingTransport())
        )
        assert await worker.process_batch(now=t0) == 1

        async with get_session_factory()() as s:
            outbox = await s.get(NotificationOutbox, outbox_id)
            assert outbox is not None and outbox.status == "RETRYING"
            assert outbox.last_error is not None
            assert fake_tok not in outbox.last_error
            assert "[REDACTED_SLACK_TOKEN]" in outbox.last_error
            delivery = await s.scalar(
                select(NotificationDelivery).where(NotificationDelivery.outbox_id == outbox_id)
            )
            assert delivery is not None and delivery.error_message is not None
            assert fake_tok not in delivery.error_message

    run_async(_run())
