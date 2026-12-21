"""Project-scoped Slack rules, connectivity test, delivery log, and outbox retry service."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Literal, cast

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.notifications import isolation_guard
from aegispm.notifications.channels import ValidationResult
from aegispm.notifications.models import (
    NotificationDelivery,
    NotificationOutbox,
    NotificationRule,
    ProjectSlackBinding,
)
from aegispm.notifications.outbox_service import ALWAYS_DISABLED_EVENTS, EVENT_CATALOGUE
from aegispm.notifications.slack_binding_service import get_project_binding
from aegispm.notifications.slack_schemas import (
    NotificationRuleListResponse,
    NotificationRuleRead,
    NotificationRulesUpdateRequest,
    OutboxRetryResponse,
    SlackDeliveryListResponse,
    SlackDeliveryRead,
    SlackTestRequest,
    SlackTestResponse,
)
from aegispm.projects.models import Project
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError

ChannelVerifier = Callable[..., Awaitable[ValidationResult]]
TestMessagePoster = Callable[..., Awaitable[str]]


async def list_notification_rules(
    session: AsyncSession, *, project: Project, binding_id: uuid.UUID | None = None
) -> NotificationRuleListResponse:
    binding = await get_project_binding(session, project.id, binding_id)
    rows = (
        await session.scalars(select(NotificationRule).where(NotificationRule.binding_id == binding.id))
    ).all()
    by_event = {r.event_type: r for r in rows}
    items: list[NotificationRuleRead] = []
    for event_type, spec in EVENT_CATALOGUE.items():
        row = by_event.get(event_type)
        mode = cast(Literal["REALTIME", "DIGEST"], row.delivery_mode if row else spec.default_mode)
        items.append(
            NotificationRuleRead(
                id=row.id if row else None,
                binding_id=binding.id,
                event_type=event_type,
                enabled=row.enabled if row else spec.default_enabled,
                delivery_mode=mode,
                filter_json=dict(row.filter_json if row else spec.default_filter),
                coalesce_sec=spec.coalesce_sec,
            )
        )
    return NotificationRuleListResponse(items=items)


async def upsert_notification_rules(
    session: AsyncSession,
    *,
    project: Project,
    actor: Actor,
    payload: NotificationRulesUpdateRequest,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> NotificationRuleListResponse:
    binding = await get_project_binding(session, project.id, payload.binding_id)
    for item in payload.rules:
        if item.event_type in ALWAYS_DISABLED_EVENTS or item.event_type not in EVENT_CATALOGUE:
            raise AegisError(
                status=422,
                title="Invalid notification event type",
                detail=f"Event type '{item.event_type}' is not configurable for Slack rules.",
                error_code="INVALID_EVENT_TYPE",
            )
    existing = {
        r.event_type: r
        for r in (
            await session.scalars(select(NotificationRule).where(NotificationRule.binding_id == binding.id))
        ).all()
    }
    now = datetime.now(UTC)
    for item in payload.rules:
        row = existing.get(item.event_type)
        if row is None:
            session.add(
                NotificationRule(
                    binding_id=binding.id,
                    event_type=item.event_type,
                    enabled=item.enabled,
                    delivery_mode=item.delivery_mode,
                    filter_json=dict(item.filter_json),
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            row.enabled = item.enabled
            row.delivery_mode = item.delivery_mode
            row.filter_json = dict(item.filter_json)
            row.updated_at = now

    await record_audit_event(
        session,
        org_id=project.org_id,
        action="slack_rules.updated",
        resource_type="project_slack_binding",
        resource_id=str(binding.id),
        actor_id=actor.user_id,
        project_id=project.id,
        actor_ip=actor_ip,
        request_id=request_id,
        after_json={"updated_events": [r.event_type for r in payload.rules]},
    )
    await session.commit()
    return await list_notification_rules(session, project=project, binding_id=binding.id)


async def test_project_slack_binding(
    session: AsyncSession,
    *,
    project: Project,
    actor: Actor,
    payload: SlackTestRequest,
    verifier: ChannelVerifier | None = None,
    poster: TestMessagePoster | None = None,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> SlackTestResponse:
    verify_fn = verifier or isolation_guard.verify_slack_channel
    post_fn = poster or isolation_guard.post_slack_test_message
    binding: ProjectSlackBinding | None = None
    if payload.binding_id is not None or not payload.slack_channel_id:
        binding = await get_project_binding(session, project.id, payload.binding_id)
        channel_id, allow_public = binding.slack_channel_id, binding.allow_public_channel
    else:
        channel_id, allow_public = payload.slack_channel_id.strip(), payload.allow_public_channel
        await isolation_guard.assert_channel_not_bound_elsewhere(
            session, project_id=project.id, slack_channel_id=channel_id
        )

    raw_override = (payload.override_bot_token or "").strip() or None
    bot_token = isolation_guard.resolve_slack_bot_token(binding, explicit_token=raw_override)
    validation = await verify_fn(channel_id, bot_token=bot_token)
    isolation_guard.assert_channel_validation_ok(validation, allow_public_channel=allow_public)
    msg_ts = await post_fn(validation.channel_id or channel_id, project_key=project.key, bot_token=bot_token)

    now = datetime.now(UTC)
    if binding is not None:
        binding.slack_channel_name = validation.channel_name or binding.slack_channel_name
        binding.is_private = bool(validation.is_private)
        binding.last_verified_at = now
        if binding.status == "DEGRADED":
            binding.status = "ACTIVE"
        binding.updated_at = now

    await record_audit_event(
        session,
        org_id=project.org_id,
        action="slack_binding.tested",
        resource_type="project_slack_binding",
        resource_id=str(binding.id) if binding is not None else channel_id,
        actor_id=actor.user_id,
        project_id=project.id,
        actor_ip=actor_ip,
        request_id=request_id,
        after_json={"channel_id": validation.channel_id or channel_id, "ok": True},
    )
    await session.commit()
    return SlackTestResponse(
        ok=True,
        channel_id=validation.channel_id or channel_id,
        channel_name=validation.channel_name,
        is_private=validation.is_private,
        is_member=validation.is_member,
        verified_at=now,
        message_ts=msg_ts,
    )


async def list_project_deliveries(
    session: AsyncSession,
    *,
    project: Project,
    status: str | None = None,
    event_type: str | None = None,
    limit: int = 50,
) -> SlackDeliveryListResponse:
    stmt = (
        select(NotificationDelivery, NotificationOutbox.event_type, NotificationOutbox.status)
        .join(NotificationOutbox, NotificationDelivery.outbox_id == NotificationOutbox.id)
        .where(NotificationDelivery.project_id == project.id)
    )
    count_stmt = (
        select(func.count(NotificationDelivery.id))
        .join(NotificationOutbox, NotificationDelivery.outbox_id == NotificationOutbox.id)
        .where(NotificationDelivery.project_id == project.id)
    )
    if status:
        stmt = stmt.where(NotificationDelivery.status == status)
        count_stmt = count_stmt.where(NotificationDelivery.status == status)
    if event_type:
        stmt = stmt.where(NotificationOutbox.event_type == event_type)
        count_stmt = count_stmt.where(NotificationOutbox.event_type == event_type)

    total = int((await session.scalar(count_stmt)) or 0)
    rows = (await session.execute(stmt.order_by(NotificationDelivery.created_at.desc()).limit(limit))).all()
    items = [
        SlackDeliveryRead(
            id=d.id,
            outbox_id=d.outbox_id,
            project_id=d.project_id,
            binding_id=d.binding_id,
            event_type=ev_type,
            outbox_status=ob_status,
            attempt_number=d.attempt_number,
            status=d.status,
            http_status=d.http_status,
            latency_ms=d.latency_ms,
            error_code=d.error_code,
            error_message=d.error_message,
            provider_message_ts=d.provider_message_ts,
            created_at=d.created_at,
        )
        for d, ev_type, ob_status in rows
    ]
    return SlackDeliveryListResponse(items=items, total_count=total)


async def retry_outbox_item(
    session: AsyncSession,
    *,
    project: Project,
    outbox_id: uuid.UUID,
    actor: Actor,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> OutboxRetryResponse:
    outbox = await session.scalar(
        select(NotificationOutbox).where(
            NotificationOutbox.id == outbox_id, NotificationOutbox.project_id == project.id
        )
    )
    if outbox is None:
        raise AegisError(
            status=404,
            title="Outbox item not found",
            detail="No matching notification outbox item exists for this project.",
            error_code="OUTBOX_ITEM_NOT_FOUND",
        )
    if outbox.status not in {"DLQ", "CONFIG_ERROR"}:
        raise AegisError(
            status=409,
            title="Outbox item not retryable",
            detail=f"Only DLQ or CONFIG_ERROR outbox rows can be retried (current: {outbox.status}).",
            error_code="OUTBOX_NOT_RETRYABLE",
        )

    now = datetime.now(UTC)
    prev_status = outbox.status
    outbox.status = "PENDING"
    outbox.attempts = 0
    outbox.next_attempt_at = now
    outbox.last_error = None
    outbox.locked_by = None
    outbox.locked_at = None
    outbox.updated_at = now
    await session.flush()

    await session.execute(text("SELECT pg_notify('outbox_ready', :payload)"), {"payload": str(outbox.id)})
    await record_audit_event(
        session,
        org_id=project.org_id,
        action="slack_outbox.retried",
        resource_type="notification_outbox",
        resource_id=str(outbox.id),
        actor_id=actor.user_id,
        project_id=project.id,
        actor_ip=actor_ip,
        request_id=request_id,
        before_json={"status": prev_status},
        after_json={"status": "PENDING", "attempts": 0},
    )
    await session.commit()
    return OutboxRetryResponse(
        outbox_id=outbox.id,
        status=outbox.status,
        attempts=outbox.attempts,
        next_attempt_at=outbox.next_attempt_at,
    )
