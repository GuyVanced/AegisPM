"""Sprint ticket membership, mid-sprint scope tracking, and snapshot reads."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.projects.events import emit_project_event
from aegispm.projects.models import Project
from aegispm.rbac.schemas import Actor
from aegispm.reports.models import SprintReportSnapshot
from aegispm.shared.errors import AegisError
from aegispm.sprints._metrics import (
    build_sprint_read,
    get_terminal_status_keys,
    record_scope_change_if_active,
)
from aegispm.sprints.models import Sprint, SprintScopeEvent
from aegispm.sprints.schemas import (
    SprintRead,
    SprintScopeEventListResponse,
    SprintScopeEventRead,
    SprintSnapshotRead,
)
from aegispm.tickets.models import Ticket


async def load_project_sprint(
    session: AsyncSession,
    *,
    project: Project,
    sprint_id: uuid.UUID,
) -> Sprint:
    sprint = await session.scalar(
        select(Sprint).where(Sprint.id == sprint_id, Sprint.project_id == project.id)
    )
    if sprint is None:
        raise AegisError(
            status=404,
            title="Sprint not found",
            detail="The requested sprint does not exist in this project.",
            error_code="SPRINT_NOT_FOUND",
        )
    return sprint


async def assign_tickets_to_sprint(
    session: AsyncSession,
    *,
    project: Project,
    sprint_id: uuid.UUID,
    ticket_ids: list[uuid.UUID],
    actor: Actor,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> SprintRead:
    sprint = await load_project_sprint(session, project=project, sprint_id=sprint_id)
    if sprint.status not in {"PLANNED", "ACTIVE"}:
        raise AegisError(
            status=409,
            title="Invalid sprint state",
            detail="Tickets can only be assigned to PLANNED or ACTIVE sprints.",
            error_code="INVALID_SPRINT_TRANSITION",
        )

    unique_ids = list(dict.fromkeys(ticket_ids))
    tickets = list(
        (
            await session.scalars(
                select(Ticket).where(
                    Ticket.project_id == project.id,
                    Ticket.id.in_(unique_ids),
                    Ticket.deleted_at.is_(None),
                )
            )
        ).all()
    )
    if len(tickets) != len(unique_ids):
        raise AegisError(
            status=404,
            title="Ticket not found",
            detail="One or more tickets do not exist in this project.",
            error_code="TICKET_NOT_FOUND",
        )

    old_sprint_ids = {t.sprint_id for t in tickets if t.sprint_id is not None and t.sprint_id != sprint.id}
    old_sprints: dict[uuid.UUID, Sprint] = {}
    if old_sprint_ids:
        rows = (
            await session.scalars(
                select(Sprint).where(Sprint.project_id == project.id, Sprint.id.in_(old_sprint_ids))
            )
        ).all()
        old_sprints = {s.id: s for s in rows}

    now = datetime.now(UTC)
    moved_keys: list[str] = []
    for ticket in tickets:
        if ticket.sprint_id == sprint.id:
            continue
        if ticket.sprint_id is not None:
            record_scope_change_if_active(
                session,
                sprint=old_sprints.get(ticket.sprint_id),
                ticket=ticket,
                change_type="REMOVED",
                actor_id=actor.user_id,
            )
        ticket.sprint_id = sprint.id
        ticket.version += 1
        ticket.updated_at = now
        moved_keys.append(ticket.key)
        record_scope_change_if_active(
            session,
            sprint=sprint,
            ticket=ticket,
            change_type="ADDED",
            actor_id=actor.user_id,
        )

    if moved_keys:
        await record_audit_event(
            session,
            org_id=project.org_id,
            project_id=project.id,
            actor_id=actor.user_id,
            actor_ip=actor_ip,
            request_id=request_id,
            action="sprint.tickets_assigned",
            resource_type="sprint",
            resource_id=str(sprint.id),
            after_json={"sprint_id": str(sprint.id), "ticket_keys": moved_keys},
        )
        await emit_project_event(
            session,
            project_id=project.id,
            event="sprint.changed",
            action="tickets_assigned",
            project_key=project.key,
            sprint_id=sprint.id,
            ticket_keys=moved_keys,
            actor_id=actor.user_id,
        )
        await session.commit()

    terminal_keys = await get_terminal_status_keys(session, project.id)
    return await build_sprint_read(session, sprint, terminal_keys)


async def remove_ticket_from_sprint(
    session: AsyncSession,
    *,
    project: Project,
    sprint_id: uuid.UUID,
    ticket_id: uuid.UUID,
    actor: Actor,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> SprintRead:
    sprint = await load_project_sprint(session, project=project, sprint_id=sprint_id)
    if sprint.status not in {"PLANNED", "ACTIVE"}:
        raise AegisError(
            status=409,
            title="Invalid sprint state",
            detail="Tickets can only be removed from PLANNED or ACTIVE sprints.",
            error_code="INVALID_SPRINT_TRANSITION",
        )

    ticket = await session.scalar(
        select(Ticket).where(
            Ticket.id == ticket_id,
            Ticket.project_id == project.id,
            Ticket.sprint_id == sprint.id,
            Ticket.deleted_at.is_(None),
        )
    )
    if ticket is None:
        raise AegisError(
            status=404,
            title="Ticket not in sprint",
            detail="The specified ticket is not assigned to this sprint.",
            error_code="TICKET_NOT_FOUND",
        )

    ticket.sprint_id = None
    ticket.version += 1
    ticket.updated_at = datetime.now(UTC)
    record_scope_change_if_active(
        session,
        sprint=sprint,
        ticket=ticket,
        change_type="REMOVED",
        actor_id=actor.user_id,
    )
    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="sprint.ticket_removed",
        resource_type="sprint",
        resource_id=str(sprint.id),
        after_json={"sprint_id": str(sprint.id), "ticket_key": ticket.key},
    )
    await emit_project_event(
        session,
        project_id=project.id,
        event="sprint.changed",
        action="ticket_removed",
        project_key=project.key,
        sprint_id=sprint.id,
        ticket_key=ticket.key,
        actor_id=actor.user_id,
    )
    await session.commit()

    terminal_keys = await get_terminal_status_keys(session, project.id)
    return await build_sprint_read(session, sprint, terminal_keys)


async def list_sprint_scope_events(
    session: AsyncSession,
    *,
    project: Project,
    sprint_id: uuid.UUID,
) -> SprintScopeEventListResponse:
    sprint = await load_project_sprint(session, project=project, sprint_id=sprint_id)
    rows = (
        await session.execute(
            select(SprintScopeEvent, Ticket.key)
            .outerjoin(Ticket, Ticket.id == SprintScopeEvent.ticket_id)
            .where(SprintScopeEvent.sprint_id == sprint.id)
            .order_by(SprintScopeEvent.created_at.asc(), SprintScopeEvent.id.asc())
        )
    ).all()
    items = [
        SprintScopeEventRead(
            id=ev.id,
            sprint_id=ev.sprint_id,
            project_id=ev.project_id,
            ticket_id=ev.ticket_id,
            ticket_key=t_key,
            change_type=ev.change_type,
            story_points_at_change=ev.story_points_at_change,
            actor_id=ev.actor_id,
            created_at=ev.created_at,
        )
        for ev, t_key in rows
    ]
    return SprintScopeEventListResponse(items=items)


async def get_sprint_snapshot(
    session: AsyncSession,
    *,
    project: Project,
    sprint_id: uuid.UUID,
) -> SprintSnapshotRead:
    sprint = await load_project_sprint(session, project=project, sprint_id=sprint_id)
    snapshot = await session.scalar(
        select(SprintReportSnapshot).where(
            SprintReportSnapshot.sprint_id == sprint.id,
            SprintReportSnapshot.project_id == project.id,
        )
    )
    if snapshot is None:
        raise AegisError(
            status=404,
            title="Sprint snapshot not found",
            detail="No frozen report snapshot exists for this sprint.",
            error_code="SPRINT_SNAPSHOT_NOT_FOUND",
        )
    return SprintSnapshotRead.model_validate(snapshot)
