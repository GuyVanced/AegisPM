"""Atomic sprint completion, immutable snapshot freeze, and incomplete-ticket rollover."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.notifications.channels import DomainNotificationEvent
from aegispm.notifications.outbox_service import enqueue_event
from aegispm.projects.events import emit_project_event
from aegispm.projects.models import Project
from aegispm.rbac.schemas import Actor
from aegispm.reports.models import SprintReportSnapshot
from aegispm.shared.errors import AegisError
from aegispm.sprints._membership import load_project_sprint
from aegispm.sprints._metrics import build_sprint_read, get_terminal_status_keys
from aegispm.sprints.models import Sprint, SprintScopeEvent
from aegispm.sprints.schemas import (
    SprintCompleteRequest,
    SprintCompleteResponse,
    SprintSnapshotRead,
)
from aegispm.tickets.models import Ticket


async def complete_sprint(
    session: AsyncSession,
    *,
    project: Project,
    sprint_id: uuid.UUID,
    actor: Actor,
    payload: SprintCompleteRequest,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> SprintCompleteResponse:
    sprint = await load_project_sprint(session, project=project, sprint_id=sprint_id)
    if sprint.status != "ACTIVE":
        raise AegisError(
            status=409,
            title="Invalid sprint transition",
            detail=f"Cannot complete a sprint in status {sprint.status}.",
            error_code="INVALID_SPRINT_TRANSITION",
        )

    target_id: uuid.UUID | None = None
    if payload.rollover_destination == "NEXT_SPRINT":
        assert payload.target_sprint_id is not None
        target = await session.scalar(
            select(Sprint).where(
                Sprint.id == payload.target_sprint_id,
                Sprint.project_id == project.id,
                Sprint.status == "PLANNED",
            )
        )
        if target is None or target.id == sprint.id:
            raise AegisError(
                status=422,
                title="Invalid rollover destination",
                detail="target_sprint_id must reference a PLANNED sprint in the same project.",
                error_code="INVALID_ROLLOVER_TARGET",
            )
        target_id = target.id

    terminal_keys = await get_terminal_status_keys(session, project.id)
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
    scope_events = list(
        (await session.scalars(select(SprintScopeEvent).where(SprintScopeEvent.sprint_id == sprint.id))).all()
    )

    completed_tickets = [t for t in tickets if t.status_key in terminal_keys]
    incomplete_tickets = [t for t in tickets if t.status_key not in terminal_keys]
    total_points = sum(t.story_points or 0 for t in tickets)
    completed_points = sum(t.story_points or 0 for t in completed_tickets)
    rolled_over_points = sum(t.story_points or 0 for t in incomplete_tickets)
    scope_added = [ev for ev in scope_events if ev.change_type == "ADDED"]
    scope_removed = [ev for ev in scope_events if ev.change_type == "REMOVED"]
    scope_added_points = sum(ev.story_points_at_change or 0 for ev in scope_added)
    scope_removed_points = sum(ev.story_points_at_change or 0 for ev in scope_removed)

    now = datetime.now(UTC)
    snapshot = SprintReportSnapshot(
        sprint_id=sprint.id,
        project_id=project.id,
        snapshot_date=now.date(),
        total_points=total_points,
        completed_points=completed_points,
        scope_added_points=scope_added_points,
        scope_removed_points=scope_removed_points,
        metrics_json={
            "committed_points": sprint.committed_points,
            "total_tickets": len(tickets),
            "completed_tickets": len(completed_tickets),
            "rolled_over_tickets": len(incomplete_tickets),
            "rolled_over_points": rolled_over_points,
            "scope_added_count": len(scope_added),
            "scope_removed_count": len(scope_removed),
            "rollover_destination": payload.rollover_destination,
            "target_sprint_id": str(target_id) if target_id else None,
        },
    )
    session.add(snapshot)

    rolled_keys: list[str] = []
    for ticket in incomplete_tickets:
        ticket.sprint_id = target_id
        ticket.rollover_count += 1
        ticket.version += 1
        ticket.updated_at = now
        rolled_keys.append(ticket.key)

    sprint.status = "COMPLETED"
    sprint.completed_at = now
    sprint.version += 1
    sprint.updated_at = now

    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="sprint.completed",
        resource_type="sprint",
        resource_id=str(sprint.id),
        before_json={"status": "ACTIVE"},
        after_json={
            "status": "COMPLETED",
            "completed_points": completed_points,
            "total_points": total_points,
            "rolled_over_ticket_count": len(rolled_keys),
            "rollover_destination": payload.rollover_destination,
            "target_sprint_id": str(target_id) if target_id else None,
        },
    )
    await enqueue_event(
        session,
        DomainNotificationEvent(
            org_id=project.org_id,
            project_id=project.id,
            project_key=project.key,
            event_type="sprint.completed",
            actor_id=actor.user_id,
            actor_name=actor.display_name,
            sprint_id=sprint.id,
            sprint_name=sprint.name,
            committed_points=sprint.committed_points,
            completed_points=completed_points,
            rolled_over_count=len(rolled_keys),
        ),
    )
    await emit_project_event(
        session,
        project_id=project.id,
        event="sprint.changed",
        action="completed",
        project_key=project.key,
        sprint_id=sprint.id,
        version=sprint.version,
        actor_id=actor.user_id,
    )
    await session.commit()
    sprint_read = await build_sprint_read(session, sprint, terminal_keys)
    return SprintCompleteResponse(
        sprint=sprint_read,
        snapshot=SprintSnapshotRead.model_validate(snapshot),
        rolled_over_ticket_count=len(rolled_keys),
        rolled_over_ticket_keys=rolled_keys,
        rollover_destination=payload.rollover_destination,
        target_sprint_id=target_id,
    )
