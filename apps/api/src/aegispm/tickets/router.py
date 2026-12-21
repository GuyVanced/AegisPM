"""Tickets API routes (CRUD, atomic keys, optimistic concurrency, subtasks, labels, LexoRank)."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.projects.models import Project
from aegispm.projects.service import get_membership_role, get_project_by_key, to_project_context
from aegispm.rbac.dependencies import require_project_policy
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session
from aegispm.shared.idempotency import execute_idempotent, format_weak_etag
from aegispm.tickets.schemas import (
    AllowedTransitionsResponse,
    SortOrder,
    SubtaskCreateRequest,
    TicketBulkMutateRequest,
    TicketBulkMutateResponse,
    TicketCreateRequest,
    TicketDetailResponse,
    TicketListResponse,
    TicketSortField,
    TicketTransitionRequest,
    TicketTransitionResponse,
    TicketUpdateRequest,
)
from aegispm.tickets.service import (
    bulk_mutate_tickets,
    create_ticket,
    get_ticket_allowed_transitions,
    hydrate_ticket_detail,
    list_project_tickets,
    load_and_authorize_ticket,
    soft_delete_ticket,
    transition_ticket,
    update_ticket,
)

router = APIRouter(prefix="/api/v1", tags=["tickets"])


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


@router.get("/projects/{key}/tickets", response_model=TicketListResponse)
async def list_tickets_route(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    status: Annotated[list[str] | None, Query()] = None,
    priority: Annotated[list[str] | None, Query()] = None,
    type: Annotated[list[str] | None, Query()] = None,
    assignee_id: Annotated[uuid.UUID | None, Query()] = None,
    unassigned: Annotated[bool, Query()] = False,
    label_id: Annotated[uuid.UUID | None, Query()] = None,
    epic_id: Annotated[uuid.UUID | None, Query()] = None,
    parent_ticket_id: Annotated[uuid.UUID | None, Query()] = None,
    sprint_id: Annotated[uuid.UUID | None, Query()] = None,
    backlog_only: Annotated[bool, Query()] = False,
    top_level_only: Annotated[bool, Query()] = False,
    q: Annotated[str | None, Query(max_length=200)] = None,
    sort: Annotated[TicketSortField, Query()] = "rank",
    order: Annotated[SortOrder, Query()] = "asc",
    cursor: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> TicketListResponse:
    project, _role = await _load_and_authorize_project(session, actor, key, "ticket:read")
    return await list_project_tickets(
        session,
        project=project,
        actor_id=actor.user_id,
        statuses=status,
        priorities=priority,
        types=type,
        assignee_id=assignee_id,
        unassigned=unassigned,
        label_id=label_id,
        epic_id=epic_id,
        parent_ticket_id=parent_ticket_id,
        sprint_id=sprint_id,
        backlog_only=backlog_only,
        top_level_only=top_level_only,
        q=q,
        sort=sort,
        order=order,
        cursor=cursor,
        limit=limit,
    )


@router.post("/projects/{key}/tickets", response_model=TicketDetailResponse, status_code=201)
async def create_ticket_route(
    key: str,
    payload: TicketCreateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:create"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    project, role = await _load_and_authorize_project(session, actor, key, "ticket:create")
    actor_ip = request.client.host if request.client else None
    request_id = getattr(request.state, "request_id", None)

    async def _action() -> tuple[int, dict[str, Any]]:
        detail = await create_ticket(
            session,
            project=project,
            role=role,
            actor=actor,
            payload=payload,
            actor_ip=actor_ip,
            request_id=request_id,
        )
        return 201, detail.model_dump(mode="json")

    result = await execute_idempotent(
        session,
        key=idempotency_key,
        actor_id=actor.user_id,
        endpoint=f"POST /api/v1/projects/{project.key}/tickets",
        payload=payload,
        action=_action,
    )
    await session.commit()

    headers: dict[str, str] = {}
    if result.body is not None and "version" in result.body:
        headers["ETag"] = format_weak_etag(int(result.body["version"]))
    return JSONResponse(status_code=result.status_code, content=result.body, headers=headers)


@router.get("/tickets/{ticket_key}", response_model=TicketDetailResponse)
async def get_ticket_route(
    ticket_key: str,
    response: Response,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TicketDetailResponse:
    ticket, project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:read",
    )
    detail = await hydrate_ticket_detail(
        session,
        ticket=ticket,
        project_key=project.key,
        actor_id=actor.user_id,
    )
    response.headers["ETag"] = format_weak_etag(detail.version)
    return detail


@router.patch("/tickets/{ticket_key}", response_model=TicketDetailResponse)
async def update_ticket_route(
    ticket_key: str,
    payload: TicketUpdateRequest,
    request: Request,
    response: Response,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:edit_core"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> TicketDetailResponse:
    ticket, project, role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:edit_core",
    )
    detail = await update_ticket(
        session,
        ticket=ticket,
        project=project,
        role=role,
        actor=actor,
        payload=payload,
        if_match=if_match,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )
    response.headers["ETag"] = format_weak_etag(detail.version)
    return detail


@router.delete("/tickets/{ticket_key}", status_code=204)
async def soft_delete_ticket_route(
    ticket_key: str,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:edit_core"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> None:
    ticket, project, role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:edit_core",
    )
    await soft_delete_ticket(
        session,
        ticket=ticket,
        project=project,
        role=role,
        actor=actor,
        if_match=if_match,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )


@router.get("/tickets/{ticket_key}/subtasks", response_model=TicketListResponse)
async def list_subtasks_route(
    ticket_key: str,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    cursor: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> TicketListResponse:
    ticket, project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:read",
    )
    return await list_project_tickets(
        session,
        project=project,
        actor_id=actor.user_id,
        parent_ticket_id=ticket.id,
        cursor=cursor,
        limit=limit,
    )


@router.post("/tickets/{ticket_key}/subtasks", response_model=TicketDetailResponse, status_code=201)
async def create_subtask_route(
    ticket_key: str,
    payload: SubtaskCreateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:create"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    parent, project, role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:create",
    )
    actor_ip = request.client.host if request.client else None
    request_id = getattr(request.state, "request_id", None)

    create_data = payload.model_dump(exclude_unset=True)
    create_data["parent_ticket_id"] = parent.id
    full_payload = TicketCreateRequest.model_validate(create_data)

    async def _action() -> tuple[int, dict[str, Any]]:
        detail = await create_ticket(
            session,
            project=project,
            role=role,
            actor=actor,
            payload=full_payload,
            actor_ip=actor_ip,
            request_id=request_id,
        )
        return 201, detail.model_dump(mode="json")

    result = await execute_idempotent(
        session,
        key=idempotency_key,
        actor_id=actor.user_id,
        endpoint=f"POST /api/v1/tickets/{parent.key}/subtasks",
        payload=payload,
        action=_action,
    )
    await session.commit()

    headers: dict[str, str] = {}
    if result.body is not None and "version" in result.body:
        headers["ETag"] = format_weak_etag(int(result.body["version"]))
    return JSONResponse(status_code=result.status_code, content=result.body, headers=headers)


@router.get("/tickets/{ticket_key}/transitions", response_model=AllowedTransitionsResponse)
async def list_ticket_transitions_route(
    ticket_key: str,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AllowedTransitionsResponse:
    ticket, project, role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:read",
    )
    return await get_ticket_allowed_transitions(
        session,
        ticket=ticket,
        project=project,
        role=role,
        actor=actor,
    )


@router.post("/tickets/{ticket_key}/transition", response_model=TicketTransitionResponse)
async def transition_ticket_route(
    ticket_key: str,
    payload: TicketTransitionRequest,
    request: Request,
    response: Response,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:transition_work"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> TicketTransitionResponse:
    ticket, project, role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:transition_work",
    )
    detail = await transition_ticket(
        session,
        ticket=ticket,
        project=project,
        role=role,
        actor=actor,
        payload=payload,
        if_match=if_match,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )
    response.headers["ETag"] = format_weak_etag(detail.version)
    return detail


@router.post("/projects/{key}/tickets/bulk", response_model=TicketBulkMutateResponse)
async def bulk_mutate_tickets_route(
    key: str,
    payload: TicketBulkMutateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:bulk_mutate"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TicketBulkMutateResponse:
    project, role = await _load_and_authorize_project(session, actor, key, "ticket:bulk_mutate")
    return await bulk_mutate_tickets(
        session,
        project=project,
        role=role,
        actor=actor,
        payload=payload,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )
