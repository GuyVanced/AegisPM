"""Sprint lifecycle transitions: start, cancel planned, and archive completed."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.notifications.channels import DomainNotificationEvent
from aegispm.notifications.outbox_service import enqueue_event
from aegispm.projects.events import emit_project_event
from aegispm.projects.models import Project
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError
from aegispm.sprints._membership import load_project_sprint
from aegispm.sprints._metrics import build_sprint_read, get_terminal_status_keys
from aegispm.sprints.models import Sprint
from aegispm.sprints.schemas import SprintRead, SprintStartRequest
from aegispm.tickets.models import Ticket


def require_sprints_enabled(project: Project) -> None:
    if not project.sprints_enabled:
        raise AegisError(
            status=409,
            title="Sprints disabled",
            detail="Sprints are disabled for this project.",
            error_code="SPRINTS_DISABLED",
        )


async def start_sprint(
    session: AsyncSession,
    *,
    project: Project,
    sprint_id: uuid.UUID,
    actor: Actor,
    payload: SprintStartRequest,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> SprintRead:
    require_sprints_enabled(project)
    sprint = await load_project_sprint(session, project=project, sprint_id=sprint_id)
    if sprint.status != "PLANNED":
        raise AegisError(
            status=409,
            title="Invalid sprint transition",
            detail=f"Cannot start a sprint in status {sprint.status}.",
            error_code="INVALID_SPRINT_TRANSITION",
        )

    start_date = payload.start_date if payload.start_date is not None else sprint.start_date
    end_date = payload.end_date if payload.end_date is not None else sprint.end_date
    if start_date is None or end_date is None:
        raise AegisError(
            status=422,
            title="Sprint dates required",
            detail="Both start_date and end_date must be set before starting a sprint.",
            error_code="SPRINT_DATES_REQUIRED",
        )
    if end_date < start_date:
        raise AegisError(
            status=422,
            title="Invalid date range",
            detail="end_date must be on or after start_date.",
            error_code="INVALID_DATE_RANGE",
        )

    existing_active = await session.scalar(
        select(Sprint.id).where(Sprint.project_id == project.id, Sprint.status == "ACTIVE")
    )
    if existing_active is not None:
        raise AegisError(
            status=409,
            title="Active sprint exists",
            detail="Only one ACTIVE sprint is allowed per project.",
            error_code="ACTIVE_SPRINT_EXISTS",
        )

    tickets = list(
        (
            await session.scalars(
                select(Ticket).where(
                    Ticket.project_id == project.id,
                    Ticket.sprint_id == sprint.id,
                    Ticket.deleted_at.is_(None),
                )
            )
        ).all()
    )
    if not tickets:
        raise AegisError(
            status=422,
            title="Sprint has no tickets",
            detail="Add at least one ticket before starting a sprint.",
            error_code="SPRINT_EMPTY",
        )

    now = datetime.now(UTC)
    committed = sum(t.story_points or 0 for t in tickets)
    sprint.start_date = start_date
    sprint.end_date = end_date
    if payload.goal is not None:
        sprint.goal = payload.goal
    sprint.status = "ACTIVE"
    sprint.started_at = now
    sprint.committed_points = committed
    sprint.version += 1
    sprint.updated_at = now

    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="sprint.started",
        resource_type="sprint",
        resource_id=str(sprint.id),
        before_json={"status": "PLANNED"},
        after_json={
            "status": "ACTIVE",
            "committed_points": committed,
            "ticket_count": len(tickets),
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        },
    )
    await enqueue_event(
        session,
        DomainNotificationEvent(
            org_id=project.org_id,
            project_id=project.id,
            project_key=project.key,
            event_type="sprint.started",
            actor_id=actor.user_id,
            actor_name=actor.display_name,
            sprint_id=sprint.id,
            sprint_name=sprint.name,
            sprint_goal=sprint.goal,
            sprint_start_date=start_date.isoformat(),
            sprint_end_date=end_date.isoformat(),
            ticket_count=len(tickets),
            committed_points=committed,
        ),
    )
    await emit_project_event(
        session,
        project_id=project.id,
        event="sprint.changed",
        action="started",
        project_key=project.key,
        sprint_id=sprint.id,
        version=sprint.version,
        actor_id=actor.user_id,
    )
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AegisError(
            status=409,
            title="Active sprint exists",
            detail="Only one ACTIVE sprint is allowed per project.",
            error_code="ACTIVE_SPRINT_EXISTS",
        ) from exc

    terminal_keys = await get_terminal_status_keys(session, project.id)
    return await build_sprint_read(session, sprint, terminal_keys)


async def cancel_planned_sprint(
    session: AsyncSession,
    *,
    project: Project,
    sprint_id: uuid.UUID,
    actor: Actor,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> SprintRead:
    sprint = await load_project_sprint(session, project=project, sprint_id=sprint_id)
    if sprint.status != "PLANNED":
        raise AegisError(
            status=409,
            title="Invalid sprint transition",
            detail="Only PLANNED sprints can be cancelled.",
            error_code="INVALID_SPRINT_TRANSITION",
        )

    now = datetime.now(UTC)
    tickets = list(
        (
            await session.scalars(
                select(Ticket).where(
                    Ticket.project_id == project.id,
                    Ticket.sprint_id == sprint.id,
                    Ticket.deleted_at.is_(None),
                )
            )
        ).all()
    )
    for ticket in tickets:
        ticket.sprint_id = None
        ticket.version += 1
        ticket.updated_at = now

    sprint.status = "ARCHIVED"
    sprint.version += 1
    sprint.updated_at = now
    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="sprint.cancelled",
        resource_type="sprint",
        resource_id=str(sprint.id),
        before_json={"status": "PLANNED"},
        after_json={"status": "ARCHIVED", "returned_to_backlog": len(tickets)},
    )
    await emit_project_event(
        session,
        project_id=project.id,
        event="sprint.changed",
        action="cancelled",
        project_key=project.key,
        sprint_id=sprint.id,
        version=sprint.version,
        actor_id=actor.user_id,
    )
    await session.commit()
    terminal_keys = await get_terminal_status_keys(session, project.id)
    return await build_sprint_read(session, sprint, terminal_keys)


async def archive_sprint(
    session: AsyncSession,
    *,
    project: Project,
    sprint_id: uuid.UUID,
    actor: Actor,
    role: str | None,
    used_override: bool = False,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> SprintRead:
    if role != "PROJECT_ADMIN" and not used_override:
        raise AegisError(
            status=403,
            title="Forbidden",
            detail="Only PROJECT_ADMIN may archive a completed sprint.",
            error_code="FORBIDDEN",
        )
    sprint = await load_project_sprint(session, project=project, sprint_id=sprint_id)
    if sprint.status != "COMPLETED":
        raise AegisError(
            status=409,
            title="Invalid sprint transition",
            detail="Only COMPLETED sprints can be archived.",
            error_code="INVALID_SPRINT_TRANSITION",
        )

    sprint.status = "ARCHIVED"
    sprint.version += 1
    sprint.updated_at = datetime.now(UTC)
    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="sprint.archived",
        resource_type="sprint",
        resource_id=str(sprint.id),
        before_json={"status": "COMPLETED"},
        after_json={"status": "ARCHIVED"},
    )
    await emit_project_event(
        session,
        project_id=project.id,
        event="sprint.changed",
        action="archived",
        project_key=project.key,
        sprint_id=sprint.id,
        version=sprint.version,
        actor_id=actor.user_id,
    )
    await session.commit()
    terminal_keys = await get_terminal_status_keys(session, project.id)
    return await build_sprint_read(session, sprint, terminal_keys)
