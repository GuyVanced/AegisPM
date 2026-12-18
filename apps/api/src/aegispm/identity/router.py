"""Authentication, session management, PATs, and user profile preference routes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.identity.models import ApiToken, User, UserSession
from aegispm.identity.schemas import (
    CsrfResponse,
    LoginRequest,
    LoginResponse,
    PatCreatedResponse,
    PatCreateRequest,
    PatRead,
    ProfilePreferencesUpdate,
    RedeemTokenRequest,
    SessionRead,
    UserPublic,
)
from aegispm.identity.service import (
    authenticate_and_create_session,
    create_pat,
    redeem_one_time_token,
    validate_timezone,
)
from aegispm.rbac.dependencies import (
    SESSION_COOKIE_HTTP,
    SESSION_COOKIE_HTTPS,
    get_authenticated_actor,
    require_global_policy,
)
from aegispm.rbac.pdp import authorize_global
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session
from aegispm.shared.errors import AegisError
from aegispm.shared.rate_limit import login_ip_limiter

router = APIRouter(prefix="/api/v1", tags=["auth"])


def _is_https(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", "")
    return request.url.scheme == "https" or proto.lower() == "https"


def _set_session_cookie(request: Request, response: Response, raw_token: str) -> None:
    https = _is_https(request)
    cookie_name = SESSION_COOKIE_HTTPS if https else SESSION_COOKIE_HTTP
    response.set_cookie(
        key=cookie_name,
        value=raw_token,
        httponly=True,
        secure=https,
        samesite="lax",
        path="/",
        max_age=14 * 24 * 3600,
    )


def _clear_session_cookies(response: Response) -> None:
    for name in (SESSION_COOKIE_HTTPS, SESSION_COOKIE_HTTP):
        response.delete_cookie(key=name, path="/")


@router.post("/auth/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> LoginResponse:
    client_ip = request.client.host if request.client else "unknown"
    login_ip_limiter.check(client_ip)
    req_id = getattr(request.state, "request_id", None)
    user, usess, raw_token = await authenticate_and_create_session(
        session,
        email=payload.email,
        password=payload.password,
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent"),
        request_id=req_id,
    )
    _set_session_cookie(request, response, raw_token)
    return LoginResponse(user=UserPublic.model_validate(user), csrf_token=usess.csrf_token)


@router.post("/auth/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    actor: Annotated[Actor, Depends(require_global_policy("profile:self"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    if actor.session_id is not None:
        usess = await session.scalar(select(UserSession).where(UserSession.id == actor.session_id))
        if usess is not None and usess.revoked_at is None:
            usess.revoked_at = datetime.now(UTC)
            await record_audit_event(
                session,
                org_id=actor.org_id,
                actor_id=actor.user_id,
                actor_ip=request.client.host if request.client else None,
                request_id=getattr(request.state, "request_id", None),
                action="auth.logout",
                resource_type="session",
                resource_id=str(usess.id),
            )
            await session.commit()
    _clear_session_cookies(response)


@router.get("/auth/csrf", response_model=CsrfResponse)
async def get_csrf(
    actor: Annotated[Actor, Depends(get_authenticated_actor)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CsrfResponse:
    if actor.session_id is None:
        return CsrfResponse(csrf_token="")  # PAT auth is exempt from CSRF
    usess = await session.scalar(select(UserSession).where(UserSession.id == actor.session_id))
    if usess is None:
        raise AegisError(
            status=401, title="Session invalid", detail="Session not found.", error_code="SESSION_INVALID"
        )
    return CsrfResponse(csrf_token=usess.csrf_token)


@router.get("/auth/me", response_model=UserPublic)
async def get_me(
    actor: Annotated[Actor, Depends(require_global_policy("profile:self"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserPublic:
    user = await session.scalar(select(User).where(User.id == actor.user_id))
    if user is None:
        raise AegisError(
            status=401, title="Unauthorized", detail="User not found.", error_code="UNAUTHENTICATED"
        )
    return UserPublic.model_validate(user)


@router.post("/auth/redeem-token", response_model=UserPublic)
async def redeem_token(
    payload: RedeemTokenRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserPublic:
    user = await redeem_one_time_token(
        session,
        raw_token=payload.token,
        new_password=payload.new_password,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )
    return UserPublic.model_validate(user)


@router.get("/auth/sessions", response_model=list[SessionRead])
async def list_my_sessions(
    actor: Annotated[Actor, Depends(require_global_policy("profile:self"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[SessionRead]:
    now = datetime.now(UTC)
    rows = (
        await session.scalars(
            select(UserSession)
            .where(
                UserSession.user_id == actor.user_id,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
            )
            .order_by(UserSession.created_at.desc())
        )
    ).all()
    return [
        SessionRead(
            id=r.id,
            ip_address=r.ip_address,
            user_agent=r.user_agent,
            expires_at=r.expires_at,
            last_used_at=r.last_used_at,
            created_at=r.created_at,
            is_current=(actor.session_id == r.id),
        )
        for r in rows
    ]


@router.delete("/auth/sessions/{session_id}", status_code=204)
async def revoke_session(
    session_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_global_policy("profile:self"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    target = await session.scalar(select(UserSession).where(UserSession.id == session_id))
    if target is None:
        raise AegisError(
            status=404, title="Session not found", detail="Session does not exist.", error_code="NOT_FOUND"
        )
    authorize_global(actor, "users:revoke_any_session", target_user_id=target.user_id)
    if target.revoked_at is None:
        target.revoked_at = datetime.now(UTC)
        await record_audit_event(
            session,
            org_id=actor.org_id,
            actor_id=actor.user_id,
            actor_ip=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            action="auth.session_revoked",
            resource_type="session",
            resource_id=str(target.id),
        )
        await session.commit()


@router.get("/tokens", response_model=list[PatRead])
async def list_pats(
    actor: Annotated[Actor, Depends(require_global_policy("profile:self"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[PatRead]:
    rows = (
        await session.scalars(
            select(ApiToken).where(ApiToken.user_id == actor.user_id).order_by(ApiToken.created_at.desc())
        )
    ).all()
    return [PatRead.model_validate(r) for r in rows]


@router.post("/tokens", response_model=PatCreatedResponse, status_code=201)
async def issue_pat(
    payload: PatCreateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_global_policy("profile:self"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PatCreatedResponse:
    user = await session.scalar(select(User).where(User.id == actor.user_id))
    if user is None:
        raise AegisError(
            status=401, title="Unauthorized", detail="User not found.", error_code="UNAUTHENTICATED"
        )
    pat, raw = await create_pat(
        session,
        user=user,
        name=payload.name,
        scopes=payload.scopes,
        expires_days=payload.expires_days,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )
    return PatCreatedResponse(token=PatRead.model_validate(pat), plaintext_token=raw)


@router.delete("/tokens/{token_id}", status_code=204)
async def revoke_pat(
    token_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_global_policy("profile:self"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    pat = await session.scalar(
        select(ApiToken).where(ApiToken.id == token_id, ApiToken.user_id == actor.user_id)
    )
    if pat is None:
        raise AegisError(
            status=404, title="Token not found", detail="Access token not found.", error_code="NOT_FOUND"
        )
    if pat.revoked_at is None:
        pat.revoked_at = datetime.now(UTC)
        await record_audit_event(
            session,
            org_id=actor.org_id,
            actor_id=actor.user_id,
            actor_ip=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            action="auth.pat_revoked",
            resource_type="api_token",
            resource_id=str(pat.id),
        )
        await session.commit()


@router.get("/users/me/preferences", response_model=UserPublic)
async def get_my_preferences(
    actor: Annotated[Actor, Depends(require_global_policy("profile:self"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserPublic:
    user = await session.scalar(select(User).where(User.id == actor.user_id))
    if user is None:
        raise AegisError(
            status=401, title="Unauthorized", detail="User not found.", error_code="UNAUTHENTICATED"
        )
    return UserPublic.model_validate(user)


@router.patch("/users/me/preferences", response_model=UserPublic)
async def update_my_preferences(
    payload: ProfilePreferencesUpdate,
    actor: Annotated[Actor, Depends(require_global_policy("profile:self"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserPublic:
    user = await session.scalar(select(User).where(User.id == actor.user_id))
    if user is None:
        raise AegisError(
            status=401, title="Unauthorized", detail="User not found.", error_code="UNAUTHENTICATED"
        )

    if payload.display_name is not None:
        user.display_name = payload.display_name.strip()
    if payload.timezone is not None:
        user.timezone = validate_timezone(payload.timezone)
    if payload.slack_user_id is not None:
        user.slack_user_id = payload.slack_user_id.strip() or None

    prefs = dict(user.preferences_json or {})
    if payload.theme is not None:
        prefs["theme"] = payload.theme
    if payload.density is not None:
        prefs["density"] = payload.density
    if payload.slack_mentions_enabled is not None:
        prefs["slack_mentions_enabled"] = payload.slack_mentions_enabled
    user.preferences_json = prefs

    await session.commit()
    await session.refresh(user)
    return UserPublic.model_validate(user)
