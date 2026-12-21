"""Tickets collaboration API routes (typed links, watchers, comments & activity timeline)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.rbac.dependencies import require_project_policy
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session
from aegispm.tickets.collaboration_service import (
    CommentCreateRequest,
    CommentListResponse,
    CommentRead,
    CommentUpdateRequest,
    TicketActivityListResponse,
    TicketLinkCreateRequest,
    TicketLinkListResponse,
    TicketLinkRead,
    TicketWatcherListResponse,
    WatchToggleResponse,
    create_ticket_comment,
    create_ticket_link,
    delete_ticket_link,
    list_ticket_activity,
    list_ticket_comments,
    list_ticket_links,
    list_ticket_watchers,
    set_ticket_watch,
    soft_delete_ticket_comment,
    update_ticket_comment,
)
from aegispm.tickets.service import load_and_authorize_ticket

router = APIRouter(prefix="/api/v1", tags=["tickets"])


@router.get("/tickets/{ticket_key}/links", response_model=TicketLinkListResponse)
async def list_ticket_links_route(
    ticket_key: str,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TicketLinkListResponse:
    ticket, _project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:read",
    )
    return await list_ticket_links(session, ticket=ticket, actor=actor)


@router.post("/tickets/{ticket_key}/links", response_model=TicketLinkRead, status_code=201)
async def create_ticket_link_route(
    ticket_key: str,
    payload: TicketLinkCreateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:edit_core"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TicketLinkRead:
    ticket, project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:edit_core",
    )
    return await create_ticket_link(
        session,
        ticket=ticket,
        project=project,
        actor=actor,
        payload=payload,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )


@router.delete("/tickets/{ticket_key}/links/{link_id}", status_code=204)
async def delete_ticket_link_route(
    ticket_key: str,
    link_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:edit_core"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    ticket, project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:edit_core",
    )
    await delete_ticket_link(
        session,
        ticket=ticket,
        project=project,
        actor=actor,
        link_id=link_id,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )


@router.get("/tickets/{ticket_key}/watchers", response_model=TicketWatcherListResponse)
async def list_ticket_watchers_route(
    ticket_key: str,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TicketWatcherListResponse:
    ticket, _project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:read",
    )
    return await list_ticket_watchers(session, ticket=ticket, actor_id=actor.user_id)


@router.post("/tickets/{ticket_key}/watch", response_model=WatchToggleResponse)
async def watch_ticket_route(
    ticket_key: str,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WatchToggleResponse:
    ticket, project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:read",
    )
    return await set_ticket_watch(
        session,
        ticket=ticket,
        project=project,
        actor=actor,
        watching=True,
    )


@router.delete("/tickets/{ticket_key}/watch", response_model=WatchToggleResponse)
async def unwatch_ticket_route(
    ticket_key: str,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WatchToggleResponse:
    ticket, project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:read",
    )
    return await set_ticket_watch(
        session,
        ticket=ticket,
        project=project,
        actor=actor,
        watching=False,
    )


@router.get("/tickets/{ticket_key}/comments", response_model=CommentListResponse)
async def list_ticket_comments_route(
    ticket_key: str,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    include_deleted: Annotated[bool, Query()] = False,
) -> CommentListResponse:
    ticket, _project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:read",
    )
    return await list_ticket_comments(
        session,
        ticket=ticket,
        include_deleted=include_deleted,
    )


@router.post("/tickets/{ticket_key}/comments", response_model=CommentRead, status_code=201)
async def create_ticket_comment_route(
    ticket_key: str,
    payload: CommentCreateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("comment:create"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CommentRead:
    ticket, project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="comment:create",
    )
    return await create_ticket_comment(
        session,
        ticket=ticket,
        project=project,
        actor=actor,
        payload=payload,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )


@router.patch("/tickets/{ticket_key}/comments/{comment_id}", response_model=CommentRead)
async def update_ticket_comment_route(
    ticket_key: str,
    comment_id: uuid.UUID,
    payload: CommentUpdateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("comment:create"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CommentRead:
    ticket, project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="comment:create",
    )
    return await update_ticket_comment(
        session,
        ticket=ticket,
        project=project,
        actor=actor,
        comment_id=comment_id,
        payload=payload,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )


@router.delete("/tickets/{ticket_key}/comments/{comment_id}", status_code=204)
async def soft_delete_ticket_comment_route(
    ticket_key: str,
    comment_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("comment:create"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    ticket, project, role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="comment:create",
    )
    await soft_delete_ticket_comment(
        session,
        ticket=ticket,
        project=project,
        role=role,
        actor=actor,
        comment_id=comment_id,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )


@router.get("/tickets/{ticket_key}/activity", response_model=TicketActivityListResponse)
async def list_ticket_activity_route(
    ticket_key: str,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> TicketActivityListResponse:
    ticket, project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:read",
    )
    return await list_ticket_activity(
        session,
        ticket=ticket,
        project=project,
        actor=actor,
        limit=limit,
    )
