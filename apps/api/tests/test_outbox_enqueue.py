"""Tests for NotificationChannel protocol, Slack secret crypto, Block Kit & transactional outbox."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.identity.models import Organization, User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.notifications.block_kit import render_block_kit_payload
from aegispm.notifications.channels import (
    ChannelConfig,
    DeliveryOutcome,
    DomainNotificationEvent,
    NotificationChannel,
    OutboxEnvelope,
    ValidationResult,
)
from aegispm.notifications.crypto import (
    decrypt_slack_token,
    encrypt_slack_token,
    redact_slack_tokens,
    scrub_slack_tokens,
    token_fingerprint,
)
from aegispm.notifications.models import NotificationOutbox, NotificationRule, ProjectSlackBinding
from aegispm.notifications.outbox_service import compute_next_attempt_at, enqueue_event
from aegispm.projects.models import Project
from aegispm.projects.service import create_project, to_project_context
from aegispm.rbac.membership_service import add_or_update_member
from aegispm.rbac.schemas import Actor
from aegispm.shared.config import get_settings
from aegispm.shared.db import get_session_factory, reset_db_engine
from aegispm.shared.logging import scrub_secrets
from aegispm.sprints.schemas import SprintCompleteRequest, SprintCreateRequest, SprintStartRequest
from aegispm.sprints.service import complete_sprint, create_sprint, start_sprint
from aegispm.tickets.collaboration_service import CommentCreateRequest, create_ticket_comment
from aegispm.tickets.schemas import TicketCreateRequest, TicketTransitionRequest, TicketUpdateRequest
from aegispm.tickets.service import create_ticket, transition_ticket, update_ticket
from tests.conftest import run_async


class _DummySlackChannel:
    channel_type = "slack"

    async def validate_config(self, config: ChannelConfig) -> ValidationResult:
        return ValidationResult(ok=True, channel_id=config.target_channel_id, is_private=True, is_member=True)

    async def deliver(self, envelope: OutboxEnvelope) -> DeliveryOutcome:
        return DeliveryOutcome(status="SENT", http_status=200, latency_ms=12, provider_message_ts="1700.1")


def test_notification_channel_protocol_and_secret_envelope() -> None:
    dummy = _DummySlackChannel()
    assert isinstance(dummy, NotificationChannel)

    key_a = Fernet.generate_key().decode("ascii")
    key_b = Fernet.generate_key().decode("ascii")
    raw_bot = "-".join(("xoxb", "1234567890", "9876543210", "SecretToken7f2a"))
    raw_app = "-".join(("xapp", "1", "A0123456", "9876543210", "AppSecret9b4c"))

    enc = encrypt_slack_token(raw_bot, key=key_a)
    assert enc.startswith("v1:")
    assert raw_bot not in enc
    assert decrypt_slack_token(enc, key=key_a) == raw_bot

    with pytest.raises(InvalidToken):
        decrypt_slack_token(enc, key=key_b)
    with pytest.raises(ValueError, match="must not be empty"):
        encrypt_slack_token("   ", key=key_a)
    with pytest.raises(ValueError, match="APP_ENCRYPTION_KEY"):
        encrypt_slack_token(raw_bot, key="")

    fp_bot = token_fingerprint(raw_bot)
    fp_app = token_fingerprint(raw_app)
    assert fp_bot == "xoxb-...7f2a"
    assert fp_app == "xapp-...9b4c"
    assert raw_bot not in fp_bot

    scrubbed_text = redact_slack_tokens(f"bot={raw_bot} app={raw_app}")
    assert raw_bot not in scrubbed_text
    assert raw_app not in scrubbed_text
    assert scrubbed_text.count("[REDACTED_SLACK_TOKEN]") == 2

    event_dict: dict[str, Any] = {
        "event": f"failed with {raw_bot}",
        "nested": {"err": raw_app, "items": [raw_bot, (raw_app, 123)]},
    }
    cleaned = scrub_slack_tokens(None, "error", dict(event_dict))
    assert raw_bot not in str(cleaned)
    assert raw_app not in str(cleaned)

    cleaned_global = scrub_secrets(None, "error", dict(event_dict))
    assert raw_bot not in str(cleaned_global)
    assert raw_app not in str(cleaned_global)


def test_block_kit_escaping_and_structure() -> None:
    event = DomainNotificationEvent(
        org_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        project_key="CORE",
        event_type="ticket.blocked",
        actor_id=uuid.uuid4(),
        actor_name="Alice <!channel>",
        ticket_id=uuid.uuid4(),
        ticket_key="CORE-42",
        ticket_title="Fix <@U999> & webhook 502",
        priority="HIGH",
        blocker_reason="Waiting on <https://evil.test|click> key",
    )
    payload = render_block_kit_payload(
        channel_id="C07COREPRIV",
        event=event,
        base_url="https://pm.office.local",
        assignee_ref="<@U04ARJUN>",
    )
    assert payload["channel"] == "C07COREPRIV"
    assert payload["blocks"][0]["text"]["emoji"] is False
    section_text = payload["blocks"][1]["text"]["text"]
    assert "<!channel>" not in section_text
    assert "<@U999>" not in section_text
    assert "&lt;@U999&gt; &amp; webhook 502" in section_text
    assert "&lt;https://evil.test|click&gt;" in section_text
    context_text = payload["blocks"][2]["elements"][0]["text"]
    assert "<@U04ARJUN>" in context_text
    assert "&lt;!channel&gt;" in context_text


def test_quiet_hours_deferral_and_urgent_bypass() -> None:
    qh = {
        "enabled": True,
        "start": "20:00",
        "end": "08:00",
        "timezone": "Asia/Kathmandu",
        "weekends": True,
        "urgent_bypass": True,
    }
    ktm = ZoneInfo("Asia/Kathmandu")
    # Wednesday 21:30 Asia/Kathmandu -> should defer to Thursday 08:00 Asia/Kathmandu
    wed_night = datetime(2026, 12, 23, 21, 30, tzinfo=ktm).astimezone(UTC)
    deferred = compute_next_attempt_at(
        now=wed_night,
        quiet_hours_json=qh,
        default_timezone="Asia/Kathmandu",
        priority="HIGH",
        event_type="ticket.blocked",
        coalesce_sec=0,
    )
    assert deferred.astimezone(ktm) == datetime(2026, 12, 24, 8, 0, tzinfo=ktm)

    # URGENT bypasses quiet hours
    urgent_at = compute_next_attempt_at(
        now=wed_night,
        quiet_hours_json=qh,
        default_timezone="Asia/Kathmandu",
        priority="URGENT",
        event_type="ticket.blocked",
        coalesce_sec=0,
    )
    assert urgent_at == wed_night

    # Saturday 11:00 Asia/Kathmandu -> Monday 08:00 Asia/Kathmandu
    sat_noon = datetime(2026, 12, 26, 11, 0, tzinfo=ktm).astimezone(UTC)
    mon_morning = compute_next_attempt_at(
        now=sat_noon,
        quiet_hours_json=qh,
        default_timezone="Asia/Kathmandu",
        priority="MEDIUM",
        event_type="ticket.status_changed",
        coalesce_sec=60,
    )
    assert mon_morning.astimezone(ktm) == datetime(2026, 12, 28, 8, 0, tzinfo=ktm)


async def _setup_project_fixture(
    session: AsyncSession,
    *,
    key_prefix: str,
    quiet_hours_json: dict[str, Any] | None = None,
    with_binding: bool = True,
) -> tuple[Organization, Project, User, User, User, ProjectSlackBinding | None]:
    suffix = uuid.uuid4().hex[:6].upper()
    boot = await ensure_org_and_admin(
        session,
        org_name="Outbox Test Org",
        org_slug="outbox-test-org",
        timezone="Asia/Kathmandu",
        admin_email="admin-outbox@office.local",
        admin_name="Admin Lead",
        admin_password="Password123!",
    )
    org = await session.get(Organization, boot.org_id)
    assert org is not None
    admin = await session.get(User, boot.admin_user_id)
    assert admin is not None

    dev_email = f"dev-{suffix.lower()}@office.local"
    muted_email = f"muted-{suffix.lower()}@office.local"
    await ensure_user(
        session,
        org_id=org.id,
        email=dev_email,
        display_name="Dev Member",
        global_role="ORG_MEMBER",
        status="ACTIVE",
        password="Password123!",
        slack_user_id=f"U{suffix}1",
    )
    await ensure_user(
        session,
        org_id=org.id,
        email=muted_email,
        display_name="Muted Member",
        global_role="ORG_MEMBER",
        status="ACTIVE",
        password="Password123!",
        slack_user_id=f"U{suffix}2",
    )
    dev = await session.scalar(select(User).where(User.email == dev_email))
    muted = await session.scalar(select(User).where(User.email == muted_email))
    assert dev is not None and muted is not None
    muted.preferences_json = {"slack_mentions_enabled": False}
    await session.flush()

    proj_key = f"{key_prefix}{suffix[:3]}"
    project = await create_project(
        session,
        org_id=org.id,
        creator_id=admin.id,
        key=proj_key,
        name=f"Project {proj_key}",
        description=None,
        template_type="SOFTWARE_SCRUM",
    )
    ctx = to_project_context(project)
    await add_or_update_member(
        session,
        project=ctx,
        target_user_id=dev.id,
        role="CONTRIBUTOR",
        actor_id=admin.id,
        override_flag=False,
        actor_ip=None,
        request_id=None,
    )
    await add_or_update_member(
        session,
        project=ctx,
        target_user_id=muted.id,
        role="CONTRIBUTOR",
        actor_id=admin.id,
        override_flag=False,
        actor_ip=None,
        request_id=None,
    )

    binding: ProjectSlackBinding | None = None
    if with_binding:
        binding = ProjectSlackBinding(
            project_id=project.id,
            slack_channel_id=f"C{suffix}PRIV",
            slack_channel_name=f"proj-{proj_key.lower()}",
            is_private=True,
            status="ACTIVE",
            quiet_hours_json=quiet_hours_json or {},
            created_by=admin.id,
        )
        session.add(binding)
        await session.flush()

    await session.commit()
    return org, project, admin, dev, muted, binding


def _actor(user: User) -> Actor:
    return Actor(
        user_id=user.id,
        org_id=user.org_id,
        email=user.email,
        display_name=user.display_name,
        global_role=user.global_role,
        auth_method="session",
    )


def test_outbox_catalogue_coalesce_mute_quiet_and_rollback(
    test_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", test_database_url)
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()
    reset_db_engine()

    async def _run() -> None:
        factory = get_session_factory()
        async with factory() as session:
            org, project, admin, dev, muted, binding = await _setup_project_fixture(session, key_prefix="OUT")
            assert binding is not None
            assert dev.slack_user_id is not None and muted.slack_user_id is not None
            _, unbound_project, _, _, _, _ = await _setup_project_fixture(
                session, key_prefix="UNB", with_binding=False
            )

            fixed_now = datetime(2026, 12, 23, 6, 0, 10, tzinfo=UTC)  # 11:45 Asia/Kathmandu
            t_id = uuid.uuid4()

            # 1. Zero fallback when project has no active binding
            assert (
                await enqueue_event(
                    session,
                    DomainNotificationEvent(
                        org_id=org.id,
                        project_id=unbound_project.id,
                        project_key=unbound_project.key,
                        event_type="ticket.blocked",
                        actor_id=admin.id,
                        actor_name=admin.display_name,
                        ticket_id=t_id,
                        ticket_key=f"{unbound_project.key}-1",
                        ticket_title="Blocked without binding",
                        priority="HIGH",
                        blocker_reason="Missing config",
                        occurred_at=fixed_now,
                    ),
                )
                is None
            )

            # 2. ticket.metadata_edited ALWAYS OFF even if a rule row enables it
            session.add(
                NotificationRule(
                    binding_id=binding.id,
                    event_type="ticket.metadata_edited",
                    enabled=True,
                    delivery_mode="REALTIME",
                )
            )
            await session.flush()
            assert (
                await enqueue_event(
                    session,
                    DomainNotificationEvent(
                        org_id=org.id,
                        project_id=project.id,
                        project_key=project.key,
                        event_type="ticket.metadata_edited",
                        actor_id=admin.id,
                        actor_name=admin.display_name,
                        ticket_id=t_id,
                        ticket_key=f"{project.key}-1",
                        ticket_title="Renamed title",
                        occurred_at=fixed_now,
                    ),
                )
                is None
            )

            # 3. ticket.assigned default filters: MEDIUM skipped, self-assign skipped, HIGH enqueued (30s)
            assert (
                await enqueue_event(
                    session,
                    DomainNotificationEvent(
                        org_id=org.id,
                        project_id=project.id,
                        project_key=project.key,
                        event_type="ticket.assigned",
                        actor_id=admin.id,
                        actor_name=admin.display_name,
                        ticket_id=t_id,
                        ticket_key=f"{project.key}-1",
                        ticket_title="Medium task",
                        priority="MEDIUM",
                        assignee_id=dev.id,
                        occurred_at=fixed_now,
                    ),
                )
                is None
            )
            assert (
                await enqueue_event(
                    session,
                    DomainNotificationEvent(
                        org_id=org.id,
                        project_id=project.id,
                        project_key=project.key,
                        event_type="ticket.assigned",
                        actor_id=admin.id,
                        actor_name=admin.display_name,
                        ticket_id=t_id,
                        ticket_key=f"{project.key}-1",
                        ticket_title="Self assign",
                        priority="URGENT",
                        assignee_id=admin.id,
                        occurred_at=fixed_now,
                    ),
                )
                is None
            )
            assigned_row = await enqueue_event(
                session,
                DomainNotificationEvent(
                    org_id=org.id,
                    project_id=project.id,
                    project_key=project.key,
                    event_type="ticket.assigned",
                    actor_id=admin.id,
                    actor_name=admin.display_name,
                    ticket_id=t_id,
                    ticket_key=f"{project.key}-1",
                    ticket_title="High task",
                    priority="HIGH",
                    assignee_id=dev.id,
                    occurred_at=fixed_now,
                ),
            )
            assert assigned_row is not None
            assert assigned_row.next_attempt_at == fixed_now + timedelta(seconds=30)
            assert f"<@{dev.slack_user_id}>" in str(assigned_row.payload_json)

            # Muted assignee renders display name, never <@U...> ping
            muted_assign = await enqueue_event(
                session,
                DomainNotificationEvent(
                    org_id=org.id,
                    project_id=project.id,
                    project_key=project.key,
                    event_type="ticket.assigned",
                    actor_id=admin.id,
                    actor_name=admin.display_name,
                    ticket_id=uuid.uuid4(),
                    ticket_key=f"{project.key}-2",
                    ticket_title="Muted assign",
                    priority="URGENT",
                    assignee_id=muted.id,
                    occurred_at=fixed_now,
                ),
            )
            assert muted_assign is not None
            assert muted.slack_user_id not in str(muted_assign.payload_json)
            assert "Muted Member" in str(muted_assign.payload_json)

            # 4. ticket.mentioned: self-mention & muted-only suppressed; unmuted pinged
            assert (
                await enqueue_event(
                    session,
                    DomainNotificationEvent(
                        org_id=org.id,
                        project_id=project.id,
                        project_key=project.key,
                        event_type="ticket.mentioned",
                        actor_id=admin.id,
                        actor_name=admin.display_name,
                        ticket_id=t_id,
                        ticket_key=f"{project.key}-1",
                        ticket_title="Mention test",
                        mentioned_user_ids=(admin.id, muted.id),
                        occurred_at=fixed_now,
                    ),
                )
                is None
            )
            mention_row = await enqueue_event(
                session,
                DomainNotificationEvent(
                    org_id=org.id,
                    project_id=project.id,
                    project_key=project.key,
                    event_type="ticket.mentioned",
                    actor_id=admin.id,
                    actor_name=admin.display_name,
                    ticket_id=t_id,
                    ticket_key=f"{project.key}-1",
                    ticket_title="Mention test",
                    mentioned_user_ids=(dev.id, muted.id),
                    comment_excerpt="Please review",
                    occurred_at=fixed_now,
                ),
            )
            assert mention_row is not None
            assert f"<@{dev.slack_user_id}>" in str(mention_row.payload_json)
            assert muted.slack_user_id not in str(mention_row.payload_json)

            # 5. ticket.status_changed: TODO ignored; IN_REVIEW -> QA_READY within 60s coalesced
            assert (
                await enqueue_event(
                    session,
                    DomainNotificationEvent(
                        org_id=org.id,
                        project_id=project.id,
                        project_key=project.key,
                        event_type="ticket.status_changed",
                        actor_id=admin.id,
                        actor_name=admin.display_name,
                        ticket_id=t_id,
                        ticket_key=f"{project.key}-1",
                        ticket_title="Grooming move",
                        from_status_key="BACKLOG",
                        status_key="TODO",
                        occurred_at=fixed_now,
                    ),
                )
                is None
            )
            sc1 = await enqueue_event(
                session,
                DomainNotificationEvent(
                    org_id=org.id,
                    project_id=project.id,
                    project_key=project.key,
                    event_type="ticket.status_changed",
                    actor_id=admin.id,
                    actor_name=admin.display_name,
                    ticket_id=t_id,
                    ticket_key=f"{project.key}-1",
                    ticket_title="Coalesced task",
                    from_status_key="IN_PROGRESS",
                    status_key="IN_REVIEW",
                    occurred_at=fixed_now,
                ),
            )
            sc2 = await enqueue_event(
                session,
                DomainNotificationEvent(
                    org_id=org.id,
                    project_id=project.id,
                    project_key=project.key,
                    event_type="ticket.status_changed",
                    actor_id=admin.id,
                    actor_name=admin.display_name,
                    ticket_id=t_id,
                    ticket_key=f"{project.key}-1",
                    ticket_title="Coalesced task",
                    from_status_key="IN_REVIEW",
                    status_key="QA_READY",
                    occurred_at=fixed_now + timedelta(seconds=10),
                ),
            )
            assert sc1 is not None and sc2 is not None
            assert sc1.id == sc2.id
            assert "QA_READY" in str(sc2.payload_json)

            # 6. ticket.overdue_digest: empty skipped, non-empty deduped once per day
            assert (
                await enqueue_event(
                    session,
                    DomainNotificationEvent(
                        org_id=org.id,
                        project_id=project.id,
                        project_key=project.key,
                        event_type="ticket.overdue_digest",
                        actor_id=admin.id,
                        actor_name=admin.display_name,
                        overdue_tickets=(),
                        occurred_at=fixed_now,
                    ),
                )
                is None
            )
            d1 = await enqueue_event(
                session,
                DomainNotificationEvent(
                    org_id=org.id,
                    project_id=project.id,
                    project_key=project.key,
                    event_type="ticket.overdue_digest",
                    actor_id=admin.id,
                    actor_name=admin.display_name,
                    overdue_tickets=({"key": f"{project.key}-1", "title": "Late", "due_date": "2026-12-20"},),
                    occurred_at=fixed_now,
                ),
            )
            d2 = await enqueue_event(
                session,
                DomainNotificationEvent(
                    org_id=org.id,
                    project_id=project.id,
                    project_key=project.key,
                    event_type="ticket.overdue_digest",
                    actor_id=admin.id,
                    actor_name=admin.display_name,
                    overdue_tickets=({"key": f"{project.key}-1", "title": "Late", "due_date": "2026-12-20"},),
                    occurred_at=fixed_now + timedelta(hours=1),
                ),
            )
            assert d1 is not None and d2 is None

            await session.commit()

            # 7. Transactional atomicity: rollback leaves zero new rows
            rollback_ticket = uuid.uuid4()
            rb_row = await enqueue_event(
                session,
                DomainNotificationEvent(
                    org_id=org.id,
                    project_id=project.id,
                    project_key=project.key,
                    event_type="ticket.blocked",
                    actor_id=admin.id,
                    actor_name=admin.display_name,
                    ticket_id=rollback_ticket,
                    ticket_key=f"{project.key}-99",
                    ticket_title="Will rollback",
                    priority="HIGH",
                    blocker_reason="Temp failure",
                    occurred_at=fixed_now,
                ),
            )
            assert rb_row is not None
            rb_id = rb_row.id
            await session.rollback()
            assert await session.get(NotificationOutbox, rb_id) is None

    run_async(_run())
    reset_db_engine()
    get_settings.cache_clear()


def test_domain_hooks_enqueue_outbox_atomically(
    test_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", test_database_url)
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()
    reset_db_engine()

    async def _run() -> None:
        factory = get_session_factory()
        async with factory() as session:
            _, project, admin, dev, _, _ = await _setup_project_fixture(session, key_prefix="HOK")
            admin_actor = _actor(admin)

            # Create HIGH ticket assigned to dev -> ticket.assigned enqueued
            created = await create_ticket(
                session,
                project=project,
                role="PROJECT_ADMIN",
                actor=admin_actor,
                payload=TicketCreateRequest(
                    type="TASK",
                    title="Webhook outage",
                    priority="HIGH",
                    assignee_id=dev.id,
                    story_points=5,
                ),
            )
            await session.commit()

            # Metadata-only update (title change) -> zero new outbox rows
            from aegispm.tickets.models import Ticket

            ticket = await session.scalar(select(Ticket).where(Ticket.id == created.id))
            assert ticket is not None
            count_before_meta = len(
                (
                    await session.scalars(
                        select(NotificationOutbox).where(NotificationOutbox.project_id == project.id)
                    )
                ).all()
            )
            await update_ticket(
                session,
                ticket=ticket,
                project=project,
                role="PROJECT_ADMIN",
                actor=admin_actor,
                payload=TicketUpdateRequest(title="Webhook outage updated"),
                if_match=f'"{ticket.version}"',
            )
            count_after_meta = len(
                (
                    await session.scalars(
                        select(NotificationOutbox).where(NotificationOutbox.project_id == project.id)
                    )
                ).all()
            )
            assert count_after_meta == count_before_meta

            # Transition to IN_PROGRESS (filtered out) then BLOCKED (enqueues ticket.blocked)
            ticket = await session.scalar(
                select(Ticket).where(Ticket.id == created.id).execution_options(populate_existing=True)
            )
            assert ticket is not None
            await transition_ticket(
                session,
                ticket=ticket,
                project=project,
                role="PROJECT_ADMIN",
                actor=admin_actor,
                payload=TicketTransitionRequest(to_status="IN_PROGRESS"),
                if_match=f'"{ticket.version}"',
            )
            ticket = await session.scalar(
                select(Ticket).where(Ticket.id == created.id).execution_options(populate_existing=True)
            )
            assert ticket is not None
            await transition_ticket(
                session,
                ticket=ticket,
                project=project,
                role="PROJECT_ADMIN",
                actor=admin_actor,
                payload=TicketTransitionRequest(
                    to_status="BLOCKED",
                    blocker_reason="Partner API key pending",
                ),
                if_match=f'"{ticket.version}"',
            )

            # Comment with @mention -> ticket.mentioned enqueued
            ticket = await session.scalar(
                select(Ticket).where(Ticket.id == created.id).execution_options(populate_existing=True)
            )
            assert ticket is not None
            await create_ticket_comment(
                session,
                ticket=ticket,
                project=project,
                actor=admin_actor,
                payload=CommentCreateRequest(body_md=f"Need help @{dev.email}"),
            )

            # Sprint start + complete -> sprint.started & sprint.completed enqueued
            sprint = await create_sprint(
                session,
                project=project,
                actor=admin_actor,
                payload=SprintCreateRequest(
                    name="Sprint 1",
                    goal="Ship Slack outbox",
                    start_date=date(2026, 12, 21),
                    end_date=date(2026, 12, 31),
                ),
            )
            ticket = await session.scalar(
                select(Ticket).where(Ticket.id == created.id).execution_options(populate_existing=True)
            )
            assert ticket is not None
            await update_ticket(
                session,
                ticket=ticket,
                project=project,
                role="PROJECT_ADMIN",
                actor=admin_actor,
                payload=TicketUpdateRequest(sprint_id=sprint.id),
                if_match=f'"{ticket.version}"',
            )
            await start_sprint(
                session,
                project=project,
                sprint_id=sprint.id,
                actor=admin_actor,
                payload=SprintStartRequest(),
            )
            await complete_sprint(
                session,
                project=project,
                sprint_id=sprint.id,
                actor=admin_actor,
                payload=SprintCompleteRequest(rollover_destination="BACKLOG"),
            )

            rows = list(
                (
                    await session.scalars(
                        select(NotificationOutbox)
                        .where(NotificationOutbox.project_id == project.id)
                        .order_by(NotificationOutbox.created_at.asc())
                    )
                ).all()
            )
            event_types = [r.event_type for r in rows]
            assert "ticket.assigned" in event_types
            assert "ticket.blocked" in event_types
            assert "ticket.mentioned" in event_types
            assert "sprint.started" in event_types
            assert "sprint.completed" in event_types
            assert "ticket.metadata_edited" not in event_types

    run_async(_run())
    reset_db_engine()
    get_settings.cache_clear()
