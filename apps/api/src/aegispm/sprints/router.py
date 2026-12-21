"""Sprints API routes (CRUD, start, complete/rollover, cancel, archive, tickets, scope)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.projects.models import Project
from aegispm.projects.service import get_membership_role, get_project_by_key, to_project_context
from aegispm.rbac.dependencies import require_project_policy
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session
from aegispm.sprints.schemas import (
    SprintCompleteRequest,
    SprintCompleteResponse,
    SprintCreateRequest,
    SprintListResponse,
    SprintRead,
    SprintScopeEventListResponse,
    SprintSnapshotRead,
    SprintStartRequest,
    SprintTicketAssignRequest,
    SprintUpdateRequest,
)
from aegispm.sprints.service import (
    archive_sprint,
    assign_tickets_to_sprint,
    cancel_planned_sprint,
    complete_sprint,
    create_sprint,
    get_sprint_detail,
    get_sprint_snapshot,
    list_project_sprints,
    list_sprint_scope_events,
    remove_ticket_from_sprint,
    start_sprint,
    update_sprint,
)

router = APIRouter(prefix="/api/v1", tags=["sprints"])


async def _authorize_sprint_project(
    session: AsyncSession,
    actor: Actor,
    key: str,
    action: str,
) -> tuple[Project, str | None, bool]:
    project = await get_project_by_key(session, actor.org_id, key)
    if project is None:
        authorize_project(actor, action, None, None)
        raise AssertionError("unreachable")
    role = await get_membership_role(session, project.id, actor.user_id)
    used_override = authorize_project(actor, action, to_project_context(project), role)
    return project, role, used_override


def _req_meta(request: Request) -> tuple[str | None, str | None]:
    ip = request.client.host if request.client else None
    req_id = getattr(request.state, "request_id", None)
    return ip, req_id


@router.get("/projects/{key}/sprints", response_model=SprintListResponse)
async def list_sprints_endpoint(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("sprint:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    include_archived: bool = Query(default=False),
) -> SprintListResponse:
    project, _, _ = await _authorize_sprint_project(session, actor, key, "sprint:read")
    return await list_project_sprints(session, project=project, include_archived=include_archived)


@router.post("/projects/{key}/sprints", response_model=SprintRead, status_code=201)
async def create_sprint_endpoint(
    key: str,
    payload: SprintCreateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("sprint:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SprintRead:
    project, _, _ = await _authorize_sprint_project(session, actor, key, "sprint:manage")
    ip, req_id = _req_meta(request)
    return await create_sprint(
        session, project=project, actor=actor, payload=payload, actor_ip=ip, request_id=req_id
    )


@router.get("/projects/{key}/sprints/{sprint_id}", response_model=SprintRead)
async def get_sprint_endpoint(
    key: str,
    sprint_id: uuid.UUID,
    actor: Annotated[Actor, Depends(require_project_policy("sprint:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SprintRead:
    project, _, _ = await _authorize_sprint_project(session, actor, key, "sprint:read")
    return await get_sprint_detail(session, project=project, sprint_id=sprint_id)


@router.patch("/projects/{key}/sprints/{sprint_id}", response_model=SprintRead)
async def update_sprint_endpoint(
    key: str,
    sprint_id: uuid.UUID,
    payload: SprintUpdateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("sprint:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SprintRead:
    project, _, _ = await _authorize_sprint_project(session, actor, key, "sprint:manage")
    ip, req_id = _req_meta(request)
    return await update_sprint(
        session,
        project=project,
        sprint_id=sprint_id,
        actor=actor,
        payload=payload,
        actor_ip=ip,
        request_id=req_id,
    )


@router.post("/projects/{key}/sprints/{sprint_id}/start", response_model=SprintRead)
async def start_sprint_endpoint(
    key: str,
    sprint_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("sprint:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    payload: SprintStartRequest | None = None,
) -> SprintRead:
    project, _, _ = await _authorize_sprint_project(session, actor, key, "sprint:manage")
    ip, req_id = _req_meta(request)
    return await start_sprint(
        session,
        project=project,
        sprint_id=sprint_id,
        actor=actor,
        payload=payload or SprintStartRequest(),
        actor_ip=ip,
        request_id=req_id,
    )


@router.post("/projects/{key}/sprints/{sprint_id}/complete", response_model=SprintCompleteResponse)
async def complete_sprint_endpoint(
    key: str,
    sprint_id: uuid.UUID,
    payload: SprintCompleteRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("sprint:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SprintCompleteResponse:
    project, _, _ = await _authorize_sprint_project(session, actor, key, "sprint:manage")
    ip, req_id = _req_meta(request)
    return await complete_sprint(
        session,
        project=project,
        sprint_id=sprint_id,
        actor=actor,
        payload=payload,
        actor_ip=ip,
        request_id=req_id,
    )


@router.post("/projects/{key}/sprints/{sprint_id}/cancel", response_model=SprintRead)
async def cancel_sprint_endpoint(
    key: str,
    sprint_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("sprint:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SprintRead:
    project, _, _ = await _authorize_sprint_project(session, actor, key, "sprint:manage")
    ip, req_id = _req_meta(request)
    return await cancel_planned_sprint(
        session,
        project=project,
        sprint_id=sprint_id,
        actor=actor,
        actor_ip=ip,
        request_id=req_id,
    )


@router.post("/projects/{key}/sprints/{sprint_id}/archive", response_model=SprintRead)
async def archive_sprint_endpoint(
    key: str,
    sprint_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("sprint:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SprintRead:
    project, role, used_override = await _authorize_sprint_project(session, actor, key, "sprint:manage")
    ip, req_id = _req_meta(request)
    return await archive_sprint(
        session,
        project=project,
        sprint_id=sprint_id,
        actor=actor,
        role=role,
        used_override=used_override,
        actor_ip=ip,
        request_id=req_id,
    )


@router.post("/projects/{key}/sprints/{sprint_id}/tickets", response_model=SprintRead)
async def assign_sprint_tickets_endpoint(
    key: str,
    sprint_id: uuid.UUID,
    payload: SprintTicketAssignRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("sprint:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SprintRead:
    project, _, _ = await _authorize_sprint_project(session, actor, key, "sprint:manage")
    ip, req_id = _req_meta(request)
    return await assign_tickets_to_sprint(
        session,
        project=project,
        sprint_id=sprint_id,
        ticket_ids=payload.ticket_ids,
        actor=actor,
        actor_ip=ip,
        request_id=req_id,
    )


@router.delete("/projects/{key}/sprints/{sprint_id}/tickets/{ticket_id}", response_model=SprintRead)
async def remove_sprint_ticket_endpoint(
    key: str,
    sprint_id: uuid.UUID,
    ticket_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("sprint:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SprintRead:
    project, _, _ = await _authorize_sprint_project(session, actor, key, "sprint:manage")
    ip, req_id = _req_meta(request)
    return await remove_ticket_from_sprint(
        session,
        project=project,
        sprint_id=sprint_id,
        ticket_id=ticket_id,
        actor=actor,
        actor_ip=ip,
        request_id=req_id,
    )


@router.get("/projects/{key}/sprints/{sprint_id}/scope-events", response_model=SprintScopeEventListResponse)
async def list_sprint_scope_events_endpoint(
    key: str,
    sprint_id: uuid.UUID,
    actor: Annotated[Actor, Depends(require_project_policy("sprint:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SprintScopeEventListResponse:
    project, _, _ = await _authorize_sprint_project(session, actor, key, "sprint:read")
    return await list_sprint_scope_events(session, project=project, sprint_id=sprint_id)


@router.get("/projects/{key}/sprints/{sprint_id}/snapshot", response_model=SprintSnapshotRead)
async def get_sprint_snapshot_endpoint(
    key: str,
    sprint_id: uuid.UUID,
    actor: Annotated[Actor, Depends(require_project_policy("sprint:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SprintSnapshotRead:
    project, _, _ = await _authorize_sprint_project(session, actor, key, "sprint:read")
    return await get_sprint_snapshot(session, project=project, sprint_id=sprint_id)
