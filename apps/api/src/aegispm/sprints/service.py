"""Sprint public service facade: CRUD + lifecycle, membership, rollover, and scope tracking."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.projects.events import emit_project_event
from aegispm.projects.models import Project
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError
from aegispm.sprints._lifecycle import (
    archive_sprint,
    cancel_planned_sprint,
    require_sprints_enabled,
    start_sprint,
)
from aegispm.sprints._membership import (
    assign_tickets_to_sprint,
    get_sprint_snapshot,
    list_sprint_scope_events,
    load_project_sprint,
    remove_ticket_from_sprint,
)
from aegispm.sprints._metrics import build_sprint_read, get_terminal_status_keys
from aegispm.sprints._rollover import complete_sprint
from aegispm.sprints.models import Sprint
from aegispm.sprints.schemas import (
    SprintCreateRequest,
    SprintListResponse,
    SprintRead,
    SprintUpdateRequest,
)

__all__ = [
    "archive_sprint",
    "assign_tickets_to_sprint",
    "cancel_planned_sprint",
    "complete_sprint",
    "create_sprint",
    "get_sprint_detail",
    "get_sprint_snapshot",
    "list_project_sprints",
    "list_sprint_scope_events",
    "remove_ticket_from_sprint",
    "start_sprint",
    "update_sprint",
]


async def list_project_sprints(
    session: AsyncSession,
    *,
    project: Project,
    include_archived: bool = False,
) -> SprintListResponse:
    stmt = select(Sprint).where(Sprint.project_id == project.id)
    if not include_archived:
        stmt = stmt.where(Sprint.status != "ARCHIVED")
    stmt = stmt.order_by(Sprint.created_at.desc(), Sprint.id.desc())
    sprints = list((await session.scalars(stmt)).all())
    terminal_keys = await get_terminal_status_keys(session, project.id)
    items = [await build_sprint_read(session, s, terminal_keys) for s in sprints]
    return SprintListResponse(items=items, total=len(items))


async def get_sprint_detail(
    session: AsyncSession,
    *,
    project: Project,
    sprint_id: uuid.UUID,
) -> SprintRead:
    sprint = await load_project_sprint(session, project=project, sprint_id=sprint_id)
    terminal_keys = await get_terminal_status_keys(session, project.id)
    return await build_sprint_read(session, sprint, terminal_keys)


async def create_sprint(
    session: AsyncSession,
    *,
    project: Project,
    actor: Actor,
    payload: SprintCreateRequest,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> SprintRead:
    require_sprints_enabled(project)
    sprint = Sprint(
        project_id=project.id,
        name=payload.name,
        goal=payload.goal,
        status="PLANNED",
        start_date=payload.start_date,
        end_date=payload.end_date,
        capacity_points=payload.capacity_points,
    )
    session.add(sprint)
    await session.flush()
    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="sprint.created",
        resource_type="sprint",
        resource_id=str(sprint.id),
        after_json={
            "name": sprint.name,
            "status": sprint.status,
            "start_date": sprint.start_date.isoformat() if sprint.start_date else None,
            "end_date": sprint.end_date.isoformat() if sprint.end_date else None,
            "capacity_points": sprint.capacity_points,
        },
    )
    await emit_project_event(
        session,
        project_id=project.id,
        event="sprint.changed",
        action="created",
        project_key=project.key,
        sprint_id=sprint.id,
        version=sprint.version,
        actor_id=actor.user_id,
    )
    await session.commit()
    terminal_keys = await get_terminal_status_keys(session, project.id)
    return await build_sprint_read(session, sprint, terminal_keys)


async def update_sprint(
    session: AsyncSession,
    *,
    project: Project,
    sprint_id: uuid.UUID,
    actor: Actor,
    payload: SprintUpdateRequest,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> SprintRead:
    sprint = await load_project_sprint(session, project=project, sprint_id=sprint_id)
    if sprint.status not in {"PLANNED", "ACTIVE"}:
        raise AegisError(
            status=409,
            title="Sprint is immutable",
            detail="Completed or archived sprints cannot be edited.",
            error_code="INVALID_SPRINT_TRANSITION",
        )

    fields = payload.model_fields_set
    new_start = payload.start_date if "start_date" in fields else sprint.start_date
    new_end = payload.end_date if "end_date" in fields else sprint.end_date
    if new_start is not None and new_end is not None and new_end < new_start:
        raise AegisError(
            status=422,
            title="Invalid date range",
            detail="end_date must be on or after start_date.",
            error_code="INVALID_DATE_RANGE",
        )

    before = {"name": sprint.name, "goal": sprint.goal, "capacity_points": sprint.capacity_points}
    if "name" in fields and payload.name is not None:
        sprint.name = payload.name
    if "goal" in fields and payload.goal is not None:
        sprint.goal = payload.goal
    if "start_date" in fields:
        sprint.start_date = payload.start_date
    if "end_date" in fields:
        sprint.end_date = payload.end_date
    if "capacity_points" in fields:
        sprint.capacity_points = payload.capacity_points

    sprint.version += 1
    sprint.updated_at = datetime.now(UTC)
    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="sprint.updated",
        resource_type="sprint",
        resource_id=str(sprint.id),
        before_json=before,
        after_json={"name": sprint.name, "goal": sprint.goal, "capacity_points": sprint.capacity_points},
    )
    await emit_project_event(
        session,
        project_id=project.id,
        event="sprint.changed",
        action="updated",
        project_key=project.key,
        sprint_id=sprint.id,
        version=sprint.version,
        actor_id=actor.user_id,
    )
    await session.commit()
    terminal_keys = await get_terminal_status_keys(session, project.id)
    return await build_sprint_read(session, sprint, terminal_keys)
