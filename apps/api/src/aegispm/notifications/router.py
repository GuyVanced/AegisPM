"""API routes for In-App Notifications Inbox and SSE stream (REQ-064)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.notifications.schemas import (
    MarkAllReadResponse,
    NotificationListResponse,
    NotificationRead,
)
from aegispm.notifications.service import (
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)
from aegispm.notifications.sse import stream_user_notifications
from aegispm.rbac.dependencies import require_global_policy
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListResponse)
async def list_notifications_route(
    actor: Annotated[Actor, Depends(require_global_policy("profile:self"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    unread_only: Annotated[bool, Query()] = False,
    event_type: Annotated[str | None, Query(max_length=64)] = None,
    cursor: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> NotificationListResponse:
    return await list_notifications(
        session,
        actor=actor,
        unread_only=unread_only,
        event_type=event_type,
        cursor=cursor,
        limit=limit,
    )


@router.post("/read-all", response_model=MarkAllReadResponse)
async def mark_all_notifications_read_route(
    actor: Annotated[Actor, Depends(require_global_policy("profile:self"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MarkAllReadResponse:
    return await mark_all_notifications_read(session, actor=actor)


@router.post("/{notification_id}/read", response_model=NotificationRead)
async def mark_notification_read_route(
    notification_id: uuid.UUID,
    actor: Annotated[Actor, Depends(require_global_policy("profile:self"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> NotificationRead:
    return await mark_notification_read(session, actor=actor, notification_id=notification_id)


@router.get("/stream")
async def stream_notifications_route(
    request: Request,
    actor: Annotated[Actor, Depends(require_global_policy("profile:self"))],
    max_events: Annotated[int | None, Query(ge=0, le=100)] = None,
) -> StreamingResponse:
    return StreamingResponse(
        stream_user_notifications(
            user_id=actor.user_id,
            is_disconnected=request.is_disconnected,
            max_events=max_events,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
