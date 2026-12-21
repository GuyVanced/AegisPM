"""In-App Notifications inbox domain service (recipient-isolated, transactional pg_notify)."""

from __future__ import annotations

import base64
import json
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.notifications.models import InAppNotification
from aegispm.notifications.schemas import (
    MarkAllReadResponse,
    NotificationListResponse,
    NotificationRead,
)
from aegispm.notifications.sse import emit_user_notification_event
from aegispm.projects.models import Project
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError
from aegispm.tickets.models import Ticket


def _encode_cursor(offset: int) -> str:
    raw = json.dumps({"o": offset}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str | None) -> int:
    if cursor is None:
        return 0
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        decoded = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        offset = int(decoded["o"])
        if offset < 0:
            raise ValueError("negative offset")
        return offset
    except Exception as exc:
        raise AegisError(
            status=400,
            title="Invalid pagination cursor",
            detail="The provided cursor parameter is malformed.",
            error_code="INVALID_CURSOR",
        ) from exc


def _to_read(notif: InAppNotification, *, project_key: str, ticket_key: str | None) -> NotificationRead:
    return NotificationRead(
        id=notif.id,
        user_id=notif.user_id,
        project_id=notif.project_id,
        project_key=project_key,
        ticket_id=notif.ticket_id,
        ticket_key=ticket_key,
        event_type=notif.event_type,
        title=notif.title,
        body=notif.body,
        read_at=notif.read_at,
        created_at=notif.created_at,
    )


def _membership_and_project_joins(actor: Actor) -> tuple[Any, Any]:
    return (
        and_(
            ProjectMembership.project_id == InAppNotification.project_id,
            ProjectMembership.user_id == actor.user_id,
        ),
        and_(Project.id == InAppNotification.project_id, Project.org_id == actor.org_id),
    )


async def create_in_app_notification(
    session: AsyncSession,
    *,
    recipient_user_id: uuid.UUID,
    project_id: uuid.UUID,
    ticket_id: uuid.UUID | None,
    event_type: str,
    title: str,
    body: str,
    actor_id: uuid.UUID | None = None,
) -> InAppNotification:
    """Insert an in-app notification and emit a minimal pg_notify invalidation envelope."""
    notif = InAppNotification(
        user_id=recipient_user_id,
        project_id=project_id,
        ticket_id=ticket_id,
        event_type=event_type,
        title=title[:240],
        body=body,
    )
    session.add(notif)
    await session.flush()
    await emit_user_notification_event(
        session,
        user_id=recipient_user_id,
        payload={
            "event": "notification.created",
            "notification_id": str(notif.id),
            "event_type": event_type,
            "project_id": str(project_id),
            "ticket_id": str(ticket_id) if ticket_id is not None else None,
            "actor_id": str(actor_id) if actor_id is not None else None,
        },
    )
    return notif


async def notify_ticket_event(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    ticket_id: uuid.UUID,
    actor_id: uuid.UUID,
    event_type: str,
    recipient_ids: Iterable[uuid.UUID],
    title: str,
    body: str,
) -> int:
    """Create notifications for eligible project-member recipients (excluding the acting user)."""
    candidates = [uid for uid in dict.fromkeys(recipient_ids) if uid != actor_id]
    if not candidates:
        return 0
    member_ids = set(
        (
            await session.scalars(
                select(ProjectMembership.user_id).where(
                    ProjectMembership.project_id == project_id,
                    ProjectMembership.user_id.in_(candidates),
                )
            )
        ).all()
    )
    created = 0
    for uid in candidates:
        if uid not in member_ids:
            continue
        await create_in_app_notification(
            session,
            recipient_user_id=uid,
            project_id=project_id,
            ticket_id=ticket_id,
            event_type=event_type,
            title=title,
            body=body,
            actor_id=actor_id,
        )
        created += 1
    return created


async def list_notifications(
    session: AsyncSession,
    *,
    actor: Actor,
    unread_only: bool = False,
    event_type: str | None = None,
    cursor: str | None = None,
    limit: int = 30,
) -> NotificationListResponse:
    """List recipient-scoped notifications strictly filtered by active project memberships."""
    offset = _decode_cursor(cursor)
    membership_join, project_join = _membership_and_project_joins(actor)

    base_filters: list[Any] = [InAppNotification.user_id == actor.user_id]
    filtered = list(base_filters)
    if unread_only:
        filtered.append(InAppNotification.read_at.is_(None))
    if event_type is not None and event_type.strip():
        filtered.append(InAppNotification.event_type == event_type.strip())

    unread_count = int(
        (
            await session.scalar(
                select(func.count(InAppNotification.id))
                .join(ProjectMembership, membership_join)
                .join(Project, project_join)
                .where(*base_filters, InAppNotification.read_at.is_(None))
            )
        )
        or 0
    )
    total_count = int(
        (
            await session.scalar(
                select(func.count(InAppNotification.id))
                .join(ProjectMembership, membership_join)
                .join(Project, project_join)
                .where(*filtered)
            )
        )
        or 0
    )

    raw_rows = (
        await session.execute(
            select(InAppNotification, Project.key, Ticket.key)
            .join(ProjectMembership, membership_join)
            .join(Project, project_join)
            .outerjoin(Ticket, Ticket.id == InAppNotification.ticket_id)
            .where(*filtered)
            .order_by(InAppNotification.created_at.desc(), InAppNotification.id.desc())
            .offset(offset)
            .limit(limit + 1)
        )
    ).all()

    has_more = len(raw_rows) > limit
    page_rows = cast(
        list[tuple[InAppNotification, str, str | None]],
        [tuple(r) for r in raw_rows[:limit]],
    )
    next_cursor = _encode_cursor(offset + limit) if has_more else None

    return NotificationListResponse(
        items=[_to_read(n, project_key=pk, ticket_key=tk) for n, pk, tk in page_rows],
        unread_count=unread_count,
        total_count=total_count,
        next_cursor=next_cursor,
    )


async def mark_notification_read(
    session: AsyncSession,
    *,
    actor: Actor,
    notification_id: uuid.UUID,
) -> NotificationRead:
    """Mark a single notification as read for its recipient (404 for non-owners)."""
    membership_join, project_join = _membership_and_project_joins(actor)
    row = (
        await session.execute(
            select(InAppNotification, Project.key, Ticket.key)
            .join(ProjectMembership, membership_join)
            .join(Project, project_join)
            .outerjoin(Ticket, Ticket.id == InAppNotification.ticket_id)
            .where(InAppNotification.id == notification_id, InAppNotification.user_id == actor.user_id)
        )
    ).one_or_none()
    if row is None:
        raise AegisError(
            status=404,
            title="Notification not found",
            detail="The requested notification does not exist.",
            error_code="NOTIFICATION_NOT_FOUND",
        )
    notif, project_key, ticket_key = cast(tuple[InAppNotification, str, str | None], tuple(row))
    if notif.read_at is None:
        notif.read_at = datetime.now(UTC)
        await emit_user_notification_event(
            session,
            user_id=actor.user_id,
            payload={
                "event": "notification.read",
                "notification_id": str(notif.id),
                "project_id": str(notif.project_id),
            },
        )
        await session.commit()
        await session.refresh(notif)
    return _to_read(notif, project_key=project_key, ticket_key=ticket_key)


async def mark_all_notifications_read(
    session: AsyncSession,
    *,
    actor: Actor,
) -> MarkAllReadResponse:
    """Mark all unread notifications for the authenticated user as read."""
    member_project_ids = select(ProjectMembership.project_id).where(
        ProjectMembership.user_id == actor.user_id
    )
    now = datetime.now(UTC)
    result = await session.execute(
        update(InAppNotification)
        .where(
            InAppNotification.user_id == actor.user_id,
            InAppNotification.read_at.is_(None),
            InAppNotification.project_id.in_(member_project_ids),
        )
        .values(read_at=now)
        .returning(InAppNotification.id)
    )
    marked_count = len(result.scalars().all())
    if marked_count > 0:
        await emit_user_notification_event(
            session,
            user_id=actor.user_id,
            payload={"event": "notification.all_read"},
        )
    await session.commit()
    return MarkAllReadResponse(marked_count=marked_count, unread_count=0)
