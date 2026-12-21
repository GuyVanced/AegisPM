"""My Work personal dashboard domain service (strictly membership-scoped)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.notifications.models import InAppNotification
from aegispm.projects.models import Project
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.schemas import Actor
from aegispm.tickets._helpers import _PRIORITY_ORDER
from aegispm.tickets.models import Ticket, TicketWatcher
from aegispm.tickets.search_schemas import MyWorkResponse, MyWorkSummary, MyWorkTicketItem

_TERMINAL_STATUSES = ("DONE", "CANCELLED")


def _to_my_work_item(
    ticket: Ticket,
    *,
    project_key: str,
    project_name: str,
    today_utc: date,
    is_watching: bool,
) -> MyWorkTicketItem:
    return MyWorkTicketItem(
        id=ticket.id,
        key=ticket.key,
        project_id=ticket.project_id,
        project_key=project_key,
        project_name=project_name,
        type=ticket.type,
        title=ticket.title,
        status_key=ticket.status_key,
        priority=ticket.priority,
        assignee_id=ticket.assignee_id,
        due_date=ticket.due_date,
        is_overdue=ticket.due_date is not None and ticket.due_date < today_utc,
        blocker_reason=ticket.blocker_reason,
        updated_at=ticket.updated_at,
        is_watching=is_watching,
    )


async def get_my_work(session: AsyncSession, *, actor: Actor) -> MyWorkResponse:
    """Return membership-scoped urgent/blocked, assigned active, and watched tickets."""
    today_utc = datetime.now(UTC).date()
    membership_join = and_(
        ProjectMembership.project_id == Ticket.project_id,
        ProjectMembership.user_id == actor.user_id,
    )
    project_join = and_(Project.id == Ticket.project_id, Project.org_id == actor.org_id)
    base_where = [
        Ticket.org_id == actor.org_id,
        Ticket.deleted_at.is_(None),
        Ticket.status_key.notin_(_TERMINAL_STATUSES),
    ]

    assigned_rows = (
        await session.execute(
            select(Ticket, Project.key, Project.name)
            .join(ProjectMembership, membership_join)
            .join(Project, project_join)
            .where(*base_where, Ticket.assignee_id == actor.user_id)
            .order_by(
                _PRIORITY_ORDER.asc(),
                Ticket.due_date.asc().nulls_last(),
                Ticket.updated_at.desc(),
                Ticket.id.asc(),
            )
        )
    ).all()

    watched_rows = (
        await session.execute(
            select(Ticket, Project.key, Project.name)
            .join(
                TicketWatcher,
                and_(TicketWatcher.ticket_id == Ticket.id, TicketWatcher.user_id == actor.user_id),
            )
            .join(ProjectMembership, membership_join)
            .join(Project, project_join)
            .where(*base_where)
            .order_by(
                case((Ticket.status_key == "BLOCKED", 0), else_=1),
                _PRIORITY_ORDER.asc(),
                Ticket.due_date.asc().nulls_last(),
                Ticket.updated_at.desc(),
                Ticket.id.asc(),
            )
        )
    ).all()

    watched_ids = {t.id for t, _, _ in watched_rows}
    assigned_active = [
        _to_my_work_item(
            t,
            project_key=p_key,
            project_name=p_name,
            today_utc=today_utc,
            is_watching=t.id in watched_ids,
        )
        for t, p_key, p_name in assigned_rows
    ]
    watched = [
        _to_my_work_item(
            t,
            project_key=p_key,
            project_name=p_name,
            today_utc=today_utc,
            is_watching=True,
        )
        for t, p_key, p_name in watched_rows
    ]

    urgent_map: dict[uuid.UUID, MyWorkTicketItem] = {}
    for item in (*assigned_active, *watched):
        if item.status_key == "BLOCKED" or item.priority == "URGENT" or item.is_overdue:
            urgent_map.setdefault(item.id, item)
    urgent_or_blocked = sorted(
        urgent_map.values(),
        key=lambda i: (
            i.status_key != "BLOCKED",
            i.priority != "URGENT",
            i.due_date is None,
            i.due_date or date.max,
            -i.updated_at.timestamp(),
        ),
    )

    unread_rows = (
        await session.execute(
            select(InAppNotification.event_type, func.count(InAppNotification.id))
            .join(
                ProjectMembership,
                and_(
                    ProjectMembership.project_id == InAppNotification.project_id,
                    ProjectMembership.user_id == actor.user_id,
                ),
            )
            .where(InAppNotification.user_id == actor.user_id, InAppNotification.read_at.is_(None))
            .group_by(InAppNotification.event_type)
        )
    ).all()
    unread_notifications_count = sum(int(cnt) for _, cnt in unread_rows)
    unread_mentions_count = sum(int(cnt) for ev, cnt in unread_rows if ev == "mention")
    overdue_ids = {i.id for i in (*assigned_active, *watched) if i.is_overdue}

    return MyWorkResponse(
        urgent_or_blocked=urgent_or_blocked,
        assigned_active=assigned_active,
        watched=watched,
        summary=MyWorkSummary(
            urgent_or_blocked_count=len(urgent_or_blocked),
            assigned_active_count=len(assigned_active),
            watched_count=len(watched),
            overdue_count=len(overdue_ids),
            unread_mentions_count=unread_mentions_count,
            unread_notifications_count=unread_notifications_count,
        ),
    )
