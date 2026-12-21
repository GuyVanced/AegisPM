"""Daily overdue ticket digest sweep for active project Slack bindings (REQ-060)."""

from __future__ import annotations

import contextlib
import uuid
from datetime import UTC, datetime
from datetime import time as dt_time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.identity.models import Organization
from aegispm.notifications.channels import DomainNotificationEvent
from aegispm.notifications.models import ProjectSlackBinding
from aegispm.notifications.outbox_service import enqueue_event
from aegispm.projects.models import Project
from aegispm.tickets.models import Ticket
from aegispm.workflows.service import get_workflow_statuses

_TERMINAL_CATEGORIES = frozenset({"DONE", "CANCELLED"})


def _parse_hhmm(raw: str | None) -> dt_time:
    if raw and ":" in raw:
        parts = raw.strip().split(":")
        if len(parts) == 2:
            with contextlib.suppress(ValueError):
                return dt_time(hour=int(parts[0]), minute=int(parts[1]))
    return dt_time(hour=9, minute=15)


def _resolve_tz(tz_name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name or "UTC")
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


async def run_overdue_digest_sweep(
    session: AsyncSession,
    *,
    now: datetime | None = None,
    ignore_schedule_time: bool = False,
) -> int:
    """Enqueue at most one daily overdue digest per active project with >=1 overdue open ticket."""
    utc_now = (now or datetime.now(UTC)).astimezone(UTC)
    stmt = (
        select(ProjectSlackBinding, Project, Organization.default_timezone)
        .join(Project, Project.id == ProjectSlackBinding.project_id)
        .join(Organization, Organization.id == Project.org_id)
        .where(ProjectSlackBinding.status == "ACTIVE", Project.status == "ACTIVE")
    )
    enqueued = 0
    for binding, project, org_tz in (await session.execute(stmt)).all():
        local_now = utc_now.astimezone(_resolve_tz(org_tz))
        if not ignore_schedule_time and local_now.time() < _parse_hhmm(binding.digest_time_local):
            continue
        statuses = await get_workflow_statuses(session, project.id)
        terminal_keys = {s.status_key for s in statuses if s.category in _TERMINAL_CATEGORIES}
        t_stmt = select(Ticket).where(
            Ticket.project_id == project.id,
            Ticket.deleted_at.is_(None),
            Ticket.due_date.is_not(None),
            Ticket.due_date < local_now.date(),
        )
        if terminal_keys:
            t_stmt = t_stmt.where(Ticket.status_key.notin_(terminal_keys))
        ordered = t_stmt.order_by(Ticket.due_date.asc(), Ticket.ticket_number.asc())
        overdue = list((await session.scalars(ordered)).all())
        if not overdue:
            continue
        items = tuple(
            {
                "key": f"{project.key}-{t.ticket_number}",
                "title": t.title,
                "due_date": t.due_date.isoformat() if t.due_date is not None else "",
            }
            for t in overdue
        )
        event = DomainNotificationEvent(
            org_id=project.org_id,
            project_id=project.id,
            project_key=project.key,
            event_type="ticket.overdue_digest",
            actor_id=binding.created_by or uuid.UUID(int=0),
            actor_name="AegisPM Digest",
            overdue_tickets=items,
            occurred_at=utc_now,
        )
        if await enqueue_event(session, event) is not None:
            enqueued += 1
    return enqueued
