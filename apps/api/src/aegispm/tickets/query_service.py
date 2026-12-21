"""Project ticket listing, filtering, sorting, and cursor pagination."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.projects.models import Project
from aegispm.tickets._helpers import (
    _PRIORITY_ORDER,
    _decode_offset_cursor,
    _encode_offset_cursor,
    _expand_csv_values,
)
from aegispm.tickets.hydration_service import hydrate_tickets
from aegispm.tickets.models import Ticket, TicketLabel
from aegispm.tickets.schemas import SortOrder, TicketListResponse, TicketSortField


async def list_project_tickets(
    session: AsyncSession,
    *,
    project: Project,
    actor_id: uuid.UUID,
    statuses: list[str] | None = None,
    priorities: list[str] | None = None,
    types: list[str] | None = None,
    assignee_id: uuid.UUID | None = None,
    unassigned: bool = False,
    label_id: uuid.UUID | None = None,
    epic_id: uuid.UUID | None = None,
    parent_ticket_id: uuid.UUID | None = None,
    sprint_id: uuid.UUID | None = None,
    backlog_only: bool = False,
    top_level_only: bool = False,
    q: str | None = None,
    sort: TicketSortField = "rank",
    order: SortOrder = "asc",
    cursor: str | None = None,
    limit: int = 50,
) -> TicketListResponse:
    offset = _decode_offset_cursor(cursor)

    filters: list[Any] = [
        Ticket.project_id == project.id,
        Ticket.deleted_at.is_(None),
    ]
    norm_statuses = _expand_csv_values(statuses)
    if norm_statuses:
        filters.append(Ticket.status_key.in_(norm_statuses))
    norm_priorities = _expand_csv_values(priorities)
    if norm_priorities:
        filters.append(Ticket.priority.in_(norm_priorities))
    norm_types = _expand_csv_values(types)
    if norm_types:
        filters.append(Ticket.type.in_(norm_types))
    if unassigned:
        filters.append(Ticket.assignee_id.is_(None))
    elif assignee_id is not None:
        filters.append(Ticket.assignee_id == assignee_id)
    if epic_id is not None:
        filters.append(Ticket.epic_id == epic_id)
    if backlog_only:
        filters.append(Ticket.sprint_id.is_(None))
    elif sprint_id is not None:
        filters.append(Ticket.sprint_id == sprint_id)
    if parent_ticket_id is not None:
        filters.append(Ticket.parent_ticket_id == parent_ticket_id)
    elif top_level_only:
        filters.append(Ticket.parent_ticket_id.is_(None))
    if label_id is not None:
        label_subq = select(TicketLabel.ticket_id).where(TicketLabel.label_id == label_id)
        filters.append(Ticket.id.in_(label_subq))
    if q is not None and q.strip():
        escaped = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        needle = f"%{escaped}%"
        filters.append(or_(Ticket.key.ilike(needle, escape="\\"), Ticket.title.ilike(needle, escape="\\")))

    agg_row = (
        await session.execute(
            select(
                func.count(Ticket.id),
                func.coalesce(func.sum(Ticket.story_points), 0),
            ).where(*filters)
        )
    ).one()
    total_count = int(agg_row[0] or 0)
    total_estimate = int(agg_row[1] or 0)

    sort_col: Any
    if sort == "rank":
        sort_col = Ticket.rank
    elif sort == "created_at":
        sort_col = Ticket.created_at
    elif sort == "updated_at":
        sort_col = Ticket.updated_at
    elif sort == "priority":
        sort_col = _PRIORITY_ORDER
    elif sort == "due_date":
        sort_col = Ticket.due_date
    else:
        sort_col = Ticket.ticket_number

    primary_order = sort_col.desc().nulls_last() if order == "desc" else sort_col.asc().nulls_last()
    stmt = (
        select(Ticket)
        .where(*filters)
        .order_by(primary_order, Ticket.id.asc())
        .offset(offset)
        .limit(limit + 1)
    )
    rows = list((await session.scalars(stmt)).all())
    has_more = len(rows) > limit
    page_rows = rows[:limit]
    next_cursor = _encode_offset_cursor(offset + limit) if has_more else None

    items = await hydrate_tickets(
        session,
        tickets=page_rows,
        project_key=project.key,
        actor_id=actor_id,
    )
    return TicketListResponse(
        items=items,
        next_cursor=next_cursor,
        total_count=total_count,
        total_estimate=total_estimate,
    )
