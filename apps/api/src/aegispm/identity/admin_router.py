"""Admin user provisioning, password reset links, deactivation, and session revocation."""

from __future__ import annotations

import secrets
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.identity.models import User, UserIdentity
from aegispm.identity.schemas import (
    AdminCreateUserRequest,
    AdminUserCreatedResponse,
    ResetLinkResponse,
    UpdateGlobalRoleRequest,
    UserPublic,
)
from aegispm.identity.service import (
    hash_password,
    issue_one_time_token,
    revoke_all_user_credentials,
    validate_timezone,
)
from aegispm.rbac.dependencies import require_global_policy
from aegispm.rbac.schemas import Actor
from aegispm.shared.config import get_settings
from aegispm.shared.db import get_db_session
from aegispm.shared.errors import AegisError

router = APIRouter(prefix="/api/v1/admin/users", tags=["admin-users"])


@router.get("", response_model=list[UserPublic])
async def list_users(
    actor: Annotated[Actor, Depends(require_global_policy("users:list_directory"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[UserPublic]:
    rows = (
        await session.scalars(select(User).where(User.org_id == actor.org_id).order_by(User.created_at.asc()))
    ).all()
    return [UserPublic.model_validate(u) for u in rows]


@router.post("", response_model=AdminUserCreatedResponse, status_code=201)
async def create_user(
    payload: AdminCreateUserRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_global_policy("users:create"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AdminUserCreatedResponse:
    email = payload.email.strip().lower()
    existing = await session.scalar(select(User).where(User.org_id == actor.org_id, User.email == email))
    if existing is not None:
        raise AegisError(
            status=409,
            title="User already exists",
            detail=f"An account with email {email} already exists.",
            error_code="USER_ALREADY_EXISTS",
        )
    tz = validate_timezone(payload.timezone)
    user = User(
        org_id=actor.org_id,
        email=email,
        # Random unusable placeholder password until user redeems one-time setup token
        password_hash=hash_password(secrets.token_urlsafe(32)),
        display_name=payload.display_name.strip(),
        global_role=payload.global_role,
        status="ACTIVE",
        timezone=tz,
    )
    session.add(user)
    await session.flush()
    session.add(UserIdentity(user_id=user.id, provider="local", external_subject=email))

    raw_token, _rec = await issue_one_time_token(
        session, user_id=user.id, purpose="setup", created_by=actor.user_id
    )
    await record_audit_event(
        session,
        org_id=actor.org_id,
        actor_id=actor.user_id,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        action="user.created",
        resource_type="user",
        resource_id=str(user.id),
        after_json={"email": email, "global_role": payload.global_role},
    )
    await session.commit()
    base_url = get_settings().app_base_url.rstrip("/")
    return AdminUserCreatedResponse(
        user=UserPublic.model_validate(user),
        setup_token=raw_token,
        setup_url=f"{base_url}/redeem-token?token={raw_token}",
    )


@router.post("/{user_id}/reset-link", response_model=ResetLinkResponse)
async def create_reset_link(
    user_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_global_policy("users:reset_password"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ResetLinkResponse:
    target = await session.scalar(select(User).where(User.id == user_id, User.org_id == actor.org_id))
    if target is None:
        raise AegisError(
            status=404, title="User not found", detail="User does not exist.", error_code="NOT_FOUND"
        )
    raw_token, rec = await issue_one_time_token(
        session, user_id=target.id, purpose="reset", created_by=actor.user_id
    )
    await record_audit_event(
        session,
        org_id=actor.org_id,
        actor_id=actor.user_id,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        action="user.reset_link_issued",
        resource_type="user",
        resource_id=str(target.id),
    )
    await session.commit()
    base_url = get_settings().app_base_url.rstrip("/")
    return ResetLinkResponse(
        reset_token=raw_token,
        reset_url=f"{base_url}/redeem-token?token={raw_token}",
        expires_at=rec.expires_at,
    )


@router.post("/{user_id}/deactivate", response_model=UserPublic)
async def deactivate_user(
    user_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_global_policy("users:deactivate"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserPublic:
    if user_id == actor.user_id:
        raise AegisError(
            status=409,
            title="Cannot deactivate self",
            detail="An administrator cannot deactivate their own active account.",
            error_code="CANNOT_DEACTIVATE_SELF",
        )
    target = await session.scalar(select(User).where(User.id == user_id, User.org_id == actor.org_id))
    if target is None:
        raise AegisError(
            status=404, title="User not found", detail="User does not exist.", error_code="NOT_FOUND"
        )
    before = {"status": target.status}
    target.status = "DEACTIVATED"
    await revoke_all_user_credentials(session, target.id)
    await record_audit_event(
        session,
        org_id=actor.org_id,
        actor_id=actor.user_id,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        action="user.deactivated",
        resource_type="user",
        resource_id=str(target.id),
        before_json=before,
        after_json={"status": "DEACTIVATED"},
    )
    await session.commit()
    await session.refresh(target)
    return UserPublic.model_validate(target)


@router.post("/{user_id}/reactivate", response_model=UserPublic)
async def reactivate_user(
    user_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_global_policy("users:deactivate"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserPublic:
    target = await session.scalar(select(User).where(User.id == user_id, User.org_id == actor.org_id))
    if target is None:
        raise AegisError(
            status=404, title="User not found", detail="User does not exist.", error_code="NOT_FOUND"
        )
    before = {"status": target.status}
    target.status = "ACTIVE"
    target.failed_login_count = 0
    target.locked_until = None
    await record_audit_event(
        session,
        org_id=actor.org_id,
        actor_id=actor.user_id,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        action="user.reactivated",
        resource_type="user",
        resource_id=str(target.id),
        before_json=before,
        after_json={"status": "ACTIVE"},
    )
    await session.commit()
    await session.refresh(target)
    return UserPublic.model_validate(target)


@router.patch("/{user_id}/role", response_model=UserPublic)
async def update_global_role(
    user_id: uuid.UUID,
    payload: UpdateGlobalRoleRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_global_policy("users:update_role"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserPublic:
    target = await session.scalar(select(User).where(User.id == user_id, User.org_id == actor.org_id))
    if target is None:
        raise AegisError(
            status=404, title="User not found", detail="User does not exist.", error_code="NOT_FOUND"
        )
    before = {"global_role": target.global_role}
    target.global_role = payload.global_role
    await record_audit_event(
        session,
        org_id=actor.org_id,
        actor_id=actor.user_id,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        action="user.global_role_updated",
        resource_type="user",
        resource_id=str(target.id),
        before_json=before,
        after_json={"global_role": payload.global_role},
    )
    await session.commit()
    await session.refresh(target)
    return UserPublic.model_validate(target)


@router.delete("/{user_id}/sessions", status_code=204)
async def revoke_all_sessions_for_user(
    user_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_global_policy("users:revoke_any_session"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    target = await session.scalar(select(User).where(User.id == user_id, User.org_id == actor.org_id))
    if target is None:
        raise AegisError(
            status=404, title="User not found", detail="User does not exist.", error_code="NOT_FOUND"
        )
    await revoke_all_user_credentials(session, target.id)
    await record_audit_event(
        session,
        org_id=actor.org_id,
        actor_id=actor.user_id,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        action="user.sessions_revoked_by_admin",
        resource_type="user",
        resource_id=str(target.id),
    )
    await session.commit()
