"""Curated Slack event catalogue, noise/quiet-hours filtering, and transactional outbox enqueue."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.identity.models import Organization, User
from aegispm.notifications.block_kit import format_user_ref, render_block_kit_payload
from aegispm.notifications.channels import DomainNotificationEvent
from aegispm.notifications.models import NotificationOutbox, NotificationRule, ProjectSlackBinding
from aegispm.shared.config import get_settings
from aegispm.shared.ids import new_uuid7


@dataclass(frozen=True, slots=True)
class EventCatalogueSpec:
    """Default noise-control specification for a curated notification event."""

    event_type: str
    default_enabled: bool
    default_mode: str
    coalesce_sec: int
    default_filter: dict[str, Any] = field(default_factory=dict)


EVENT_CATALOGUE: dict[str, EventCatalogueSpec] = {
    "ticket.blocked": EventCatalogueSpec("ticket.blocked", True, "REALTIME", 0),
    "ticket.unblocked": EventCatalogueSpec("ticket.unblocked", False, "REALTIME", 0),
    "ticket.assigned": EventCatalogueSpec(
        "ticket.assigned", True, "REALTIME", 30, {"priorities": ["URGENT", "HIGH"]}
    ),
    "ticket.mentioned": EventCatalogueSpec("ticket.mentioned", True, "REALTIME", 0),
    "ticket.status_changed": EventCatalogueSpec(
        "ticket.status_changed", True, "REALTIME", 60, {"to_statuses": ["IN_REVIEW", "QA_READY", "DONE"]}
    ),
    "sprint.started": EventCatalogueSpec("sprint.started", True, "REALTIME", 0),
    "sprint.completed": EventCatalogueSpec("sprint.completed", True, "REALTIME", 0),
    "ticket.overdue_digest": EventCatalogueSpec("ticket.overdue_digest", True, "DIGEST", 0),
    "ticket.comment_added": EventCatalogueSpec("ticket.comment_added", False, "REALTIME", 60),
}

ALWAYS_DISABLED_EVENTS: frozenset[str] = frozenset({"ticket.metadata_edited"})


def _parse_hhmm(raw: Any) -> time | None:
    if not isinstance(raw, str) or ":" not in raw:
        return None
    parts = raw.strip().split(":")
    if len(parts) != 2:
        return None
    try:
        hour, minute = int(parts[0]), int(parts[1])
        return time(hour=hour, minute=minute)
    except ValueError:
        return None


def _resolve_tz(tz_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def compute_next_attempt_at(
    *,
    now: datetime,
    quiet_hours_json: dict[str, Any],
    default_timezone: str,
    priority: str | None,
    event_type: str,
    coalesce_sec: int,
) -> datetime:
    """Compute next_attempt_at applying quiet-hours deferral and coalescing window."""
    utc_now = now.astimezone(UTC) if now.tzinfo is not None else now.replace(tzinfo=UTC)
    coalesced = utc_now + timedelta(seconds=max(0, coalesce_sec))

    if not quiet_hours_json or quiet_hours_json.get("enabled") is False:
        return coalesced

    start_t = _parse_hhmm(quiet_hours_json.get("start"))
    end_t = _parse_hhmm(quiet_hours_json.get("end"))
    if start_t is None or end_t is None or start_t == end_t:
        return coalesced

    if (priority or "").upper() == "URGENT" and bool(quiet_hours_json.get("urgent_bypass", True)):
        return coalesced

    tz_name = str(quiet_hours_json.get("timezone") or default_timezone or "UTC")
    tz = _resolve_tz(tz_name)
    local_now = utc_now.astimezone(tz)
    weekends = bool(quiet_hours_json.get("weekends", False))

    deferred_local: datetime | None = None
    if weekends and local_now.weekday() in (5, 6):
        days_to_monday = 7 - local_now.weekday()
        deferred_local = datetime.combine(local_now.date() + timedelta(days=days_to_monday), end_t, tzinfo=tz)
    elif start_t > end_t:
        if local_now.time() >= start_t:
            deferred_local = datetime.combine(local_now.date() + timedelta(days=1), end_t, tzinfo=tz)
        elif local_now.time() < end_t:
            deferred_local = datetime.combine(local_now.date(), end_t, tzinfo=tz)
    elif start_t <= local_now.time() < end_t:
        deferred_local = datetime.combine(local_now.date(), end_t, tzinfo=tz)

    if deferred_local is None:
        return coalesced

    if weekends and deferred_local.weekday() in (5, 6):
        days_to_monday = 7 - deferred_local.weekday()
        deferred_local = datetime.combine(
            deferred_local.date() + timedelta(days=days_to_monday), end_t, tzinfo=tz
        )

    deferred_utc = deferred_local.astimezone(UTC)
    return max(deferred_utc, coalesced)


def _user_slack_mentions_enabled(user: User) -> bool:
    prefs = user.preferences_json or {}
    return bool(prefs.get("slack_mentions_enabled", True))


async def _load_users(session: AsyncSession, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, User]:
    unique_ids = list(dict.fromkeys(user_ids))
    if not unique_ids:
        return {}
    rows = (await session.scalars(select(User).where(User.id.in_(unique_ids)))).all()
    return {u.id: u for u in rows}


def _passes_event_filter(event: DomainNotificationEvent, filter_json: dict[str, Any]) -> bool:
    if event.event_type == "ticket.assigned":
        if event.assignee_id is None or event.assignee_id == event.actor_id:
            return False
        allowed_priorities = filter_json.get("priorities")
        if isinstance(allowed_priorities, list) and allowed_priorities:
            normalized = {str(p).upper() for p in allowed_priorities}
            if (event.priority or "").upper() not in normalized:
                return False
    elif event.event_type == "ticket.status_changed":
        allowed_statuses = filter_json.get("to_statuses")
        if isinstance(allowed_statuses, list) and allowed_statuses:
            normalized = {str(s).upper() for s in allowed_statuses}
            if (event.status_key or "").upper() not in normalized:
                return False
    elif event.event_type == "ticket.overdue_digest" and not event.overdue_tickets:
        return False
    return True


async def enqueue_event(
    session: AsyncSession,
    event: DomainNotificationEvent,
) -> NotificationOutbox | None:
    """Evaluate binding, noise rules, mutes & quiet hours and atomically enqueue into outbox."""
    if event.event_type in ALWAYS_DISABLED_EVENTS:
        return None
    spec = EVENT_CATALOGUE.get(event.event_type)
    if spec is None:
        return None

    binding = await session.scalar(
        select(ProjectSlackBinding).where(
            ProjectSlackBinding.project_id == event.project_id,
            ProjectSlackBinding.status == "ACTIVE",
        )
    )
    if binding is None:
        return None

    rule = await session.scalar(
        select(NotificationRule).where(
            NotificationRule.binding_id == binding.id,
            NotificationRule.event_type == event.event_type,
        )
    )
    enabled = rule.enabled if rule is not None else spec.default_enabled
    if not enabled:
        return None
    filter_json = rule.filter_json if rule is not None else spec.default_filter
    if not _passes_event_filter(event, filter_json):
        return None

    lookup_ids: list[uuid.UUID] = []
    if event.assignee_id is not None:
        lookup_ids.append(event.assignee_id)
    non_self_mentions = [uid for uid in dict.fromkeys(event.mentioned_user_ids) if uid != event.actor_id]
    if event.event_type == "ticket.mentioned":
        if not non_self_mentions:
            return None
        lookup_ids.extend(non_self_mentions)

    users_by_id = await _load_users(session, lookup_ids)

    assignee_ref: str | None = None
    if event.assignee_id is not None and event.assignee_id in users_by_id:
        assignee = users_by_id[event.assignee_id]
        assignee_ref = format_user_ref(
            assignee.display_name,
            assignee.slack_user_id,
            _user_slack_mentions_enabled(assignee),
        )

    mentioned_refs: list[str] = []
    if event.event_type == "ticket.mentioned":
        for uid in non_self_mentions:
            user = users_by_id.get(uid)
            if user is None or not _user_slack_mentions_enabled(user):
                continue
            mentioned_refs.append(format_user_ref(user.display_name, user.slack_user_id, True))
        if not mentioned_refs:
            return None

    org_tz = (
        await session.scalar(select(Organization.default_timezone).where(Organization.id == event.org_id))
        or "Asia/Kathmandu"
    )
    now = (event.occurred_at or datetime.now(UTC)).astimezone(UTC)
    next_attempt_at = compute_next_attempt_at(
        now=now,
        quiet_hours_json=binding.quiet_hours_json or {},
        default_timezone=org_tz,
        priority=event.priority,
        event_type=event.event_type,
        coalesce_sec=spec.coalesce_sec,
    )

    payload = render_block_kit_payload(
        channel_id=binding.slack_channel_id,
        event=event,
        base_url=get_settings().app_base_url,
        assignee_ref=assignee_ref,
        mentioned_refs=mentioned_refs,
    )

    entity_id = str(event.ticket_id or event.sprint_id or event.project_id)
    base_values: dict[str, Any] = {
        "id": new_uuid7(),
        "org_id": event.org_id,
        "project_id": event.project_id,
        "binding_id": binding.id,
        "channel_type": "slack",
        "event_type": event.event_type,
        "payload_json": payload,
        "status": "PENDING",
        "attempts": 0,
        "next_attempt_at": next_attempt_at,
        "created_at": now,
        "updated_at": now,
    }
    outbox_id: uuid.UUID | None
    if spec.coalesce_sec > 0:
        bucket = int(now.timestamp()) // spec.coalesce_sec
        base_values["dedupe_key"] = f"{event.project_id}:{entity_id}:{event.event_type}:{bucket}"
        stmt = (
            pg_insert(NotificationOutbox)
            .values(**base_values)
            .on_conflict_do_update(
                index_elements=[NotificationOutbox.dedupe_key],
                set_={"payload_json": payload, "next_attempt_at": next_attempt_at, "updated_at": now},
                where=NotificationOutbox.status.in_(["PENDING", "RETRYING"]),
            )
            .returning(NotificationOutbox.id)
        )
        outbox_id = await session.scalar(stmt)
    elif event.event_type == "ticket.overdue_digest":
        local_date = now.astimezone(_resolve_tz(org_tz)).date().isoformat()
        base_values["dedupe_key"] = f"{event.project_id}:digest:{event.event_type}:{local_date}"
        stmt = (
            pg_insert(NotificationOutbox)
            .values(**base_values)
            .on_conflict_do_nothing(index_elements=[NotificationOutbox.dedupe_key])
            .returning(NotificationOutbox.id)
        )
        outbox_id = await session.scalar(stmt)
    else:
        base_values["dedupe_key"] = f"{event.project_id}:{entity_id}:{event.event_type}:{new_uuid7()}"
        row = NotificationOutbox(**base_values)
        session.add(row)
        await session.flush()
        outbox_id = row.id

    if outbox_id is None:
        return None

    await session.execute(
        text("SELECT pg_notify('outbox_ready', :payload)"),
        {"payload": str(outbox_id)},
    )
    return await session.scalar(
        select(NotificationOutbox)
        .where(NotificationOutbox.id == outbox_id)
        .execution_options(populate_existing=True)
    )
