"""Project membership HTTP routes (delegating invariant logic to rbac.membership_service)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.projects.events import emit_project_event
from aegispm.projects.service import get_membership_role, get_project_by_key, to_project_context
from aegispm.rbac.dependencies import require_project_policy
from aegispm.rbac.membership_service import (
    MemberAddRequest,
    MemberRead,
    MemberRoleUpdateRequest,
    add_or_update_member,
    list_members,
    remove_member,
)
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session

router = APIRouter(prefix="/api/v1/projects/{key}/members", tags=["project-members"])


@router.get("", response_model=list[MemberRead])
async def list_project_members(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("membership:list"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    override: bool = Query(default=False),
) -> list[MemberRead]:
    proj = await get_project_by_key(session, actor.org_id, key)
    if proj is None:
        authorize_project(actor, "membership:list", None, None, override=override)
        raise AssertionError("unreachable")
    role = await get_membership_role(session, proj.id, actor.user_id)
    authorize_project(actor, "membership:list", to_project_context(proj), role, override=override)
    return await list_members(session, proj.id)


@router.post("", response_model=MemberRead, status_code=201)
async def add_project_member(
    key: str,
    payload: MemberAddRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("membership:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    override: bool = Query(default=False),
) -> MemberRead:
    proj = await get_project_by_key(session, actor.org_id, key)
    if proj is None:
        authorize_project(actor, "membership:manage", None, None, override=override)
        raise AssertionError("unreachable")
    role = await get_membership_role(session, proj.id, actor.user_id)
    ctx = to_project_context(proj)
    used_override = authorize_project(actor, "membership:manage", ctx, role, override=override)
    return await add_or_update_member(
        session,
        project=ctx,
        target_user_id=payload.user_id,
        role=payload.role,
        actor_id=actor.user_id,
        override_flag=used_override,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )


@router.patch("/{user_id}", response_model=MemberRead)
async def update_project_member_role(
    key: str,
    user_id: uuid.UUID,
    payload: MemberRoleUpdateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("membership:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    override: bool = Query(default=False),
) -> MemberRead:
    proj = await get_project_by_key(session, actor.org_id, key)
    if proj is None:
        authorize_project(actor, "membership:manage", None, None, override=override)
        raise AssertionError("unreachable")
    role = await get_membership_role(session, proj.id, actor.user_id)
    ctx = to_project_context(proj)
    used_override = authorize_project(actor, "membership:manage", ctx, role, override=override)
    return await add_or_update_member(
        session,
        project=ctx,
        target_user_id=user_id,
        role=payload.role,
        actor_id=actor.user_id,
        override_flag=used_override,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )


@router.delete("/{user_id}", status_code=204)
async def remove_project_member(
    key: str,
    user_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("membership:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    override: bool = Query(default=False),
) -> None:
    proj = await get_project_by_key(session, actor.org_id, key)
    if proj is None:
        authorize_project(actor, "membership:manage", None, None, override=override)
        raise AssertionError("unreachable")
    role = await get_membership_role(session, proj.id, actor.user_id)
    ctx = to_project_context(proj)
    used_override = authorize_project(actor, "membership:manage", ctx, role, override=override)
    await remove_member(
        session,
        project=ctx,
        target_user_id=user_id,
        actor_id=actor.user_id,
        override_flag=used_override,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )
    await emit_project_event(
        session,
        project_id=proj.id,
        event="membership.revoked",
        project_key=proj.key,
        actor_id=actor.user_id,
        target_user_id=user_id,
    )
    await session.commit()
