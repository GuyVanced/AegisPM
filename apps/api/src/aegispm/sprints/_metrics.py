"""Sprint metrics aggregation and active-sprint scope-change helpers."""

from __future__ import annotations

import uuid
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.sprints.models import Sprint, SprintScopeEvent
from aegispm.sprints.schemas import SprintRead, SprintSummaryMetrics
from aegispm.tickets.models import Ticket
from aegispm.workflows.service import get_workflow_statuses

_TERMINAL_CATEGORIES = frozenset({"DONE", "CANCELLED"})


async def get_terminal_status_keys(session: AsyncSession, project_id: uuid.UUID) -> set[str]:
    statuses = await get_workflow_statuses(session, project_id)
    return {s.status_key for s in statuses if s.category in _TERMINAL_CATEGORIES}


async def build_sprint_read(
    session: AsyncSession,
    sprint: Sprint,
    terminal_keys: set[str],
) -> SprintRead:
    tickets = list(
        (
            await session.scalars(
                select(Ticket).where(
                    Ticket.project_id == sprint.project_id,
                    Ticket.sprint_id == sprint.id,
                    Ticket.deleted_at.is_(None),
                )
            )
        ).all()
    )
    scope_events = list(
        (await session.scalars(select(SprintScopeEvent).where(SprintScopeEvent.sprint_id == sprint.id))).all()
    )

    completed_tickets = 0
    completed_points = 0
    total_points = 0
    for ticket in tickets:
        pts = ticket.story_points or 0
        total_points += pts
        if ticket.status_key in terminal_keys:
            completed_tickets += 1
            completed_points += pts

    total_tickets = len(tickets)
    incomplete_tickets = total_tickets - completed_tickets
    incomplete_points = total_points - completed_points
    scope_added_count = sum(1 for ev in scope_events if ev.change_type == "ADDED")
    scope_removed_count = sum(1 for ev in scope_events if ev.change_type == "REMOVED")

    return SprintRead(
        id=sprint.id,
        project_id=sprint.project_id,
        name=sprint.name,
        goal=sprint.goal,
        status=sprint.status,
        start_date=sprint.start_date,
        end_date=sprint.end_date,
        capacity_points=sprint.capacity_points,
        committed_points=sprint.committed_points,
        started_at=sprint.started_at,
        completed_at=sprint.completed_at,
        version=sprint.version,
        created_at=sprint.created_at,
        updated_at=sprint.updated_at,
        metrics=SprintSummaryMetrics(
            total_tickets=total_tickets,
            completed_tickets=completed_tickets,
            incomplete_tickets=incomplete_tickets,
            total_points=total_points,
            completed_points=completed_points,
            incomplete_points=incomplete_points,
            scope_added_count=scope_added_count,
            scope_removed_count=scope_removed_count,
        ),
    )


def record_scope_change_if_active(
    session: AsyncSession,
    *,
    sprint: Sprint | None,
    ticket: Ticket,
    change_type: Literal["ADDED", "REMOVED"],
    actor_id: uuid.UUID,
) -> SprintScopeEvent | None:
    """Record mid-sprint scope change ONLY when the affected sprint is ACTIVE (REQ-050)."""
    if sprint is None or sprint.status != "ACTIVE":
        return None
    event = SprintScopeEvent(
        sprint_id=sprint.id,
        project_id=sprint.project_id,
        ticket_id=ticket.id,
        change_type=change_type,
        story_points_at_change=ticket.story_points,
        actor_id=actor_id,
    )
    session.add(event)
    return event
