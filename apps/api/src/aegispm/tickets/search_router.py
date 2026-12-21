"""API routes for Global Search, Project Saved Views, and My Work."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.projects.models import Project
from aegispm.projects.service import get_membership_role, get_project_by_key, to_project_context
from aegispm.rbac.dependencies import require_global_policy, require_project_policy
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session
from aegispm.tickets.search_schemas import (
    MyWorkResponse,
    SavedViewCreateRequest,
    SavedViewListResponse,
    SavedViewRead,
    SearchResponse,
)
from aegispm.tickets.search_service import (
    create_saved_view,
    delete_saved_view,
    get_my_work,
    list_saved_views,
    search_tickets,
)

router = APIRouter(prefix="/api/v1", tags=["search"])


async def _load_and_authorize_project(
    session: AsyncSession,
    actor: Actor,
    key: str,
    action: str,
) -> tuple[Project, str | None]:
    project = await get_project_by_key(session, actor.org_id, key)
    if project is None:
        authorize_project(actor, action, None, None)
        raise AssertionError("unreachable")
    role = await get_membership_role(session, project.id, actor.user_id)
    authorize_project(actor, action, to_project_context(project), role)
    return project, role


@router.get("/search", response_model=SearchResponse)
async def search_tickets_route(
    actor: Annotated[Actor, Depends(require_global_policy("projects:list_mine"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    q: Annotated[str, Query(min_length=1, max_length=200)],
    project_key: Annotated[str | None, Query(max_length=16)] = None,
    status: Annotated[list[str] | None, Query()] = None,
    priority: Annotated[list[str] | None, Query()] = None,
    type: Annotated[list[str] | None, Query()] = None,
    cursor: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> SearchResponse:
    return await search_tickets(
        session,
        actor=actor,
        q=q,
        project_key=project_key,
        statuses=status,
        priorities=priority,
        types=type,
        cursor=cursor,
        limit=limit,
    )


@router.get("/projects/{key}/saved-views", response_model=SavedViewListResponse)
async def list_saved_views_route(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SavedViewListResponse:
    project, _role = await _load_and_authorize_project(session, actor, key, "ticket:read")
    return await list_saved_views(session, project=project, actor=actor)


@router.post("/projects/{key}/saved-views", response_model=SavedViewRead, status_code=201)
async def create_saved_view_route(
    key: str,
    payload: SavedViewCreateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SavedViewRead:
    project, role = await _load_and_authorize_project(session, actor, key, "ticket:read")
    actor_ip = request.client.host if request.client else None
    request_id = getattr(request.state, "request_id", None)
    return await create_saved_view(
        session,
        project=project,
        role=role,
        actor=actor,
        payload=payload,
        actor_ip=actor_ip,
        request_id=request_id,
    )


@router.delete("/projects/{key}/saved-views/{view_id}", status_code=204)
async def delete_saved_view_route(
    key: str,
    view_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> Response:
    project, role = await _load_and_authorize_project(session, actor, key, "ticket:read")
    actor_ip = request.client.host if request.client else None
    request_id = getattr(request.state, "request_id", None)
    await delete_saved_view(
        session,
        project=project,
        role=role,
        actor=actor,
        view_id=view_id,
        actor_ip=actor_ip,
        request_id=request_id,
    )
    return Response(status_code=204)


@router.get("/my-work", response_model=MyWorkResponse)
async def my_work_route(
    actor: Annotated[Actor, Depends(require_global_policy("projects:list_mine"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MyWorkResponse:
    return await get_my_work(session, actor=actor)
