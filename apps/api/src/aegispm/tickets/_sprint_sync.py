"""Shared sprint assignment validation and active-sprint scope-change helpers for tickets."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.shared.errors import AegisError
from aegispm.sprints._metrics import record_scope_change_if_active
from aegispm.sprints.models import Sprint
from aegispm.tickets.models import Ticket

_MUTABLE_SPRINT_STATUSES = frozenset({"PLANNED", "ACTIVE"})


async def validate_target_sprint(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    sprint_id: uuid.UUID,
) -> Sprint:
    """Validate that a target sprint belongs to the project and accepts ticket assignment."""
    sprint = await session.scalar(
        select(Sprint).where(Sprint.id == sprint_id, Sprint.project_id == project_id)
    )
    if sprint is None:
        raise AegisError(
            status=422,
            title="Invalid sprint",
            detail="Target sprint does not exist in this project.",
            error_code="INVALID_SPRINT",
        )
    if sprint.status not in _MUTABLE_SPRINT_STATUSES:
        raise AegisError(
            status=409,
            title="Invalid sprint state",
            detail="Tickets can only be assigned to PLANNED or ACTIVE sprints.",
            error_code="INVALID_SPRINT_TRANSITION",
        )
    return sprint


async def load_and_check_removable_sprint(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    sprint_id: uuid.UUID,
) -> Sprint | None:
    """Load a ticket's current sprint and ensure tickets may be removed from it."""
    sprint = await session.scalar(
        select(Sprint).where(Sprint.id == sprint_id, Sprint.project_id == project_id)
    )
    if sprint is not None and sprint.status not in _MUTABLE_SPRINT_STATUSES:
        raise AegisError(
            status=409,
            title="Invalid sprint state",
            detail="Tickets cannot be moved out of COMPLETED or ARCHIVED sprints.",
            error_code="INVALID_SPRINT_TRANSITION",
        )
    return sprint


def record_ticket_sprint_scope_change(
    session: AsyncSession,
    *,
    ticket: Ticket,
    old_sprint: Sprint | None,
    new_sprint: Sprint | None,
    actor_id: uuid.UUID,
) -> None:
    """Record mid-sprint scope change events when a ticket leaves or enters an ACTIVE sprint."""
    if old_sprint is not None:
        record_scope_change_if_active(
            session,
            sprint=old_sprint,
            ticket=ticket,
            change_type="REMOVED",
            actor_id=actor_id,
        )
    if new_sprint is not None:
        record_scope_change_if_active(
            session,
            sprint=new_sprint,
            ticket=ticket,
            change_type="ADDED",
            actor_id=actor_id,
        )
