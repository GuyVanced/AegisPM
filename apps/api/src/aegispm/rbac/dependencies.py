"""FastAPI authentication and centralized PolicyCheck dependencies."""

from __future__ import annotations

import secrets
from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.identity.service import resolve_pat_token, resolve_session_token
from aegispm.rbac.pdp import authorize_global
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session
from aegispm.shared.errors import AegisError

SESSION_COOKIE_HTTPS = "__Host-aegis_session"
SESSION_COOKIE_HTTP = "aegis_session"
_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _extract_session_cookie(request: Request) -> str | None:
    return request.cookies.get(SESSION_COOKIE_HTTPS) or request.cookies.get(SESSION_COOKIE_HTTP)


async def get_authenticated_actor(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> Actor:
    """Authenticate caller via Bearer PAT or HttpOnly session cookie + CSRF."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        raw_pat = auth_header[7:].strip()
        resolved_pat = await resolve_pat_token(session, raw_pat)
        if resolved_pat is None:
            raise AegisError(
                status=401,
                title="Unauthorized",
                detail="Invalid, expired, or revoked access token.",
                error_code="INVALID_TOKEN",
            )
        user, pat = resolved_pat
        return Actor(
            user_id=user.id,
            org_id=user.org_id,
            email=user.email,
            display_name=user.display_name,
            global_role=user.global_role,
            auth_method="pat",
            token_scopes=tuple(pat.scopes_json),
        )

    raw_cookie = _extract_session_cookie(request)
    if not raw_cookie:
        raise AegisError(
            status=401,
            title="Authentication required",
            detail="Sign in to access this resource.",
            error_code="UNAUTHENTICATED",
        )

    resolved_sess = await resolve_session_token(session, raw_cookie)
    if resolved_sess is None:
        raise AegisError(
            status=401,
            title="Session expired",
            detail="Your session has expired or been revoked.",
            error_code="SESSION_INVALID",
        )

    user, usess = resolved_sess
    if request.method in _MUTATING_METHODS:
        csrf_hdr = request.headers.get("X-CSRF-Token", "")
        if not csrf_hdr or not secrets.compare_digest(csrf_hdr, usess.csrf_token):
            raise AegisError(
                status=403,
                title="CSRF validation failed",
                detail="Missing or invalid X-CSRF-Token header.",
                error_code="CSRF_INVALID",
            )

    return Actor(
        user_id=user.id,
        org_id=user.org_id,
        email=user.email,
        display_name=user.display_name,
        global_role=user.global_role,
        auth_method="session",
        session_id=usess.id,
    )


class PolicyCheck:
    """Marker dependency enforced by static route introspection (NFR-010)."""

    def __init__(self, action: str, *, project_scoped: bool = False) -> None:
        self.action = action
        self.project_scoped = project_scoped


def require_global_policy(action: str) -> Callable[..., Coroutine[Any, Any, Actor]]:
    policy_marker = PolicyCheck(action, project_scoped=False)

    async def _dep(
        actor: Annotated[Actor, Depends(get_authenticated_actor)],
    ) -> Actor:
        authorize_global(actor, action)
        return actor

    # Attach marker metadata for static route introspection
    _dep.__aegis_policy__ = policy_marker  # type: ignore[attr-defined]
    return _dep


def require_project_policy(action: str) -> Callable[..., Coroutine[Any, Any, Actor]]:
    """Marks a project-scoped route as guarded by PDP; route invokes pdp.authorize_project()."""
    policy_marker = PolicyCheck(action, project_scoped=True)

    async def _dep(
        actor: Annotated[Actor, Depends(get_authenticated_actor)],
    ) -> Actor:
        return actor

    _dep.__aegis_policy__ = policy_marker  # type: ignore[attr-defined]
    return _dep
