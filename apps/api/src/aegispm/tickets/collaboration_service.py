"""Tickets collaboration service: typed links, watchers, member-scoped comments & activity timeline."""

from __future__ import annotations

import re
import uuid
from collections import Counter
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.models import AuditEvent
from aegispm.audit.service import record_audit_event
from aegispm.identity.models import User
from aegispm.notifications.channels import DomainNotificationEvent
from aegispm.notifications.outbox_service import enqueue_event
from aegispm.notifications.service import notify_ticket_event
from aegispm.projects.models import Project
from aegispm.projects.service import get_membership_role, to_project_context
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError
from aegispm.tickets.models import Comment, Ticket, TicketLink, TicketWatcher
from aegispm.tickets.service import load_and_authorize_ticket

LinkCreateType = Literal["BLOCKS", "BLOCKED_BY", "RELATES_TO", "DUPLICATES"]
LinkReadType = Literal["BLOCKS", "BLOCKED_BY", "RELATES_TO", "DUPLICATES", "DUPLICATED_BY"]
LinkDirection = Literal["OUTGOING", "INCOMING"]
ActivityKind = Literal["status_change", "field_edit", "comment", "link", "lifecycle"]

_FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_MENTION_RE = re.compile(
    r"(?<![A-Za-z0-9._%+-])@([A-Za-z0-9._+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|[A-Za-z0-9._-]+)"
)


def _clean_required_body(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Comment body must not be blank.")
    return value


class LinkedTicketSummary(BaseModel):
    id: uuid.UUID
    key: str
    project_key: str
    title: str
    type: str
    status_key: str
    priority: str


class TicketLinkRead(BaseModel):
    id: uuid.UUID
    link_type: LinkReadType
    direction: LinkDirection
    ticket: LinkedTicketSummary
    created_by: uuid.UUID
    created_at: datetime


class TicketLinkListResponse(BaseModel):
    items: list[TicketLinkRead]


class TicketLinkCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_ticket_key: str = Field(min_length=1, max_length=24)
    link_type: LinkCreateType

    @field_validator("target_ticket_key")
    @classmethod
    def _clean_target_key(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("target_ticket_key must not be blank.")
        return cleaned


class TicketWatcherRead(BaseModel):
    user_id: uuid.UUID
    display_name: str
    email: str
    created_at: datetime


class TicketWatcherListResponse(BaseModel):
    ticket_key: str
    watcher_count: int
    is_watching: bool
    items: list[TicketWatcherRead]


class WatchToggleResponse(BaseModel):
    ticket_key: str
    is_watching: bool
    watcher_count: int


class CommentRead(BaseModel):
    id: uuid.UUID
    ticket_id: uuid.UUID
    project_id: uuid.UUID
    author_id: uuid.UUID
    author_display_name: str
    author_email: str
    body_md: str
    mentioned_user_ids: list[uuid.UUID]
    is_edited: bool
    edited_at: datetime | None
    created_at: datetime
    deleted_at: datetime | None


class CommentListResponse(BaseModel):
    items: list[CommentRead]


class CommentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body_md: str = Field(min_length=1, max_length=50_000)

    @field_validator("body_md")
    @classmethod
    def _validate_body(cls, value: str) -> str:
        return _clean_required_body(value)


class CommentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body_md: str = Field(min_length=1, max_length=50_000)

    @field_validator("body_md")
    @classmethod
    def _validate_body(cls, value: str) -> str:
        return _clean_required_body(value)


class TicketActivityItem(BaseModel):
    id: uuid.UUID
    kind: ActivityKind
    action: str
    actor_id: uuid.UUID | None
    actor_display_name: str | None
    created_at: datetime
    before: dict[str, Any] | None
    after: dict[str, Any] | None


class TicketActivityListResponse(BaseModel):
    ticket_key: str
    items: list[TicketActivityItem]


def _inverse_link_type(stored_type: str) -> LinkReadType:
    if stored_type == "BLOCKS":
        return "BLOCKED_BY"
    if stored_type == "DUPLICATES":
        return "DUPLICATED_BY"
    return "RELATES_TO"


def _outgoing_link_type(stored_type: str) -> LinkReadType:
    if stored_type == "BLOCKS":
        return "BLOCKS"
    if stored_type == "DUPLICATES":
        return "DUPLICATES"
    return "RELATES_TO"


async def _authorized_project_map(
    session: AsyncSession,
    *,
    actor: Actor,
    project_ids: set[uuid.UUID],
) -> dict[uuid.UUID, Project]:
    if not project_ids:
        return {}
    projects = list(
        (
            await session.scalars(
                select(Project).where(Project.id.in_(project_ids), Project.org_id == actor.org_id)
            )
        ).all()
    )
    allowed: dict[uuid.UUID, Project] = {}
    for proj in projects:
        role = await get_membership_role(session, proj.id, actor.user_id)
        try:
            authorize_project(actor, "ticket:read", to_project_context(proj), role)
        except AegisError:
            continue
        allowed[proj.id] = proj
    return allowed


async def list_ticket_links(
    session: AsyncSession,
    *,
    ticket: Ticket,
    actor: Actor,
) -> TicketLinkListResponse:
    """List typed links with dynamic inverse computation and cross-project RBAC filtering (REQ-034)."""
    links = list(
        (
            await session.scalars(
                select(TicketLink)
                .where(
                    or_(
                        TicketLink.source_ticket_id == ticket.id,
                        TicketLink.target_ticket_id == ticket.id,
                    )
                )
                .order_by(TicketLink.created_at.asc(), TicketLink.id.asc())
            )
        ).all()
    )
    if not links:
        return TicketLinkListResponse(items=[])

    peer_ids = {
        link.target_ticket_id if link.source_ticket_id == ticket.id else link.source_ticket_id
        for link in links
    }
    peer_tickets = list(
        (
            await session.scalars(
                select(Ticket).where(
                    Ticket.id.in_(peer_ids),
                    Ticket.org_id == actor.org_id,
                    Ticket.deleted_at.is_(None),
                )
            )
        ).all()
    )
    peer_by_id = {t.id: t for t in peer_tickets}
    peer_project_ids = {t.project_id for t in peer_tickets}
    allowed_projects = await _authorized_project_map(
        session,
        actor=actor,
        project_ids=peer_project_ids,
    )

    items: list[TicketLinkRead] = []
    for link in links:
        is_outgoing = link.source_ticket_id == ticket.id
        peer_id = link.target_ticket_id if is_outgoing else link.source_ticket_id
        peer = peer_by_id.get(peer_id)
        if peer is None:
            continue
        peer_project = allowed_projects.get(peer.project_id)
        if peer_project is None:
            continue

        display_type = (
            _outgoing_link_type(link.link_type) if is_outgoing else _inverse_link_type(link.link_type)
        )
        direction: LinkDirection = "OUTGOING" if is_outgoing else "INCOMING"
        items.append(
            TicketLinkRead(
                id=link.id,
                link_type=display_type,
                direction=direction,
                ticket=LinkedTicketSummary(
                    id=peer.id,
                    key=peer.key,
                    project_key=peer_project.key,
                    title=peer.title,
                    type=peer.type,
                    status_key=peer.status_key,
                    priority=peer.priority,
                ),
                created_by=link.created_by,
                created_at=link.created_at,
            )
        )
    return TicketLinkListResponse(items=items)


async def create_ticket_link(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    actor: Actor,
    payload: TicketLinkCreateRequest,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> TicketLinkRead:
    """Create a typed ticket link within authorized projects without dual-row drift (REQ-034)."""
    target_ticket, target_project, _target_role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=payload.target_ticket_key,
        action="ticket:read",
    )

    if target_ticket.id == ticket.id:
        raise AegisError(
            status=422,
            title="Self-link forbidden",
            detail="A ticket cannot be linked to itself.",
            error_code="SELF_LINK_FORBIDDEN",
        )

    if payload.link_type == "BLOCKED_BY":
        stored_source_id = target_ticket.id
        stored_target_id = ticket.id
        stored_type = "BLOCKS"
        direction: LinkDirection = "INCOMING"
    else:
        stored_source_id = ticket.id
        stored_target_id = target_ticket.id
        stored_type = payload.link_type
        direction = "OUTGOING"

    dup_filters: list[Any] = [
        and_(
            TicketLink.source_ticket_id == stored_source_id,
            TicketLink.target_ticket_id == stored_target_id,
            TicketLink.link_type == stored_type,
        )
    ]
    if stored_type == "RELATES_TO":
        dup_filters.append(
            and_(
                TicketLink.source_ticket_id == stored_target_id,
                TicketLink.target_ticket_id == stored_source_id,
                TicketLink.link_type == "RELATES_TO",
            )
        )

    existing = await session.scalar(select(TicketLink.id).where(or_(*dup_filters)).limit(1))
    if existing is not None:
        raise AegisError(
            status=409,
            title="Duplicate ticket link",
            detail="This link already exists between the two tickets.",
            error_code="DUPLICATE_TICKET_LINK",
        )

    link = TicketLink(
        source_ticket_id=stored_source_id,
        target_ticket_id=stored_target_id,
        link_type=stored_type,
        created_by=actor.user_id,
    )
    session.add(link)
    await session.flush()

    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="ticket.link_created",
        resource_type="ticket",
        resource_id=str(ticket.id),
        after_json={
            "link_id": str(link.id),
            "link_type": payload.link_type,
            "source_key": ticket.key,
            "target_key": target_ticket.key,
            "target_project_id": str(target_project.id),
        },
    )
    await session.commit()
    await session.refresh(link)

    return TicketLinkRead(
        id=link.id,
        link_type=payload.link_type,
        direction=direction,
        ticket=LinkedTicketSummary(
            id=target_ticket.id,
            key=target_ticket.key,
            project_key=target_project.key,
            title=target_ticket.title,
            type=target_ticket.type,
            status_key=target_ticket.status_key,
            priority=target_ticket.priority,
        ),
        created_by=link.created_by,
        created_at=link.created_at,
    )


async def delete_ticket_link(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    actor: Actor,
    link_id: uuid.UUID,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> None:
    """Delete a typed ticket link if visible/authorized for the actor."""
    link = await session.scalar(
        select(TicketLink).where(
            TicketLink.id == link_id,
            or_(
                TicketLink.source_ticket_id == ticket.id,
                TicketLink.target_ticket_id == ticket.id,
            ),
        )
    )
    if link is None:
        raise AegisError(
            status=404,
            title="Ticket link not found",
            detail="The requested ticket link does not exist or you do not have access.",
            error_code="LINK_NOT_FOUND",
        )

    is_outgoing = link.source_ticket_id == ticket.id
    peer_id = link.target_ticket_id if is_outgoing else link.source_ticket_id
    peer = await session.scalar(select(Ticket).where(Ticket.id == peer_id, Ticket.org_id == actor.org_id))
    if peer is None:
        raise AegisError(
            status=404,
            title="Ticket link not found",
            detail="The requested ticket link does not exist or you do not have access.",
            error_code="LINK_NOT_FOUND",
        )

    allowed_projects = await _authorized_project_map(
        session,
        actor=actor,
        project_ids={peer.project_id},
    )
    if peer.project_id not in allowed_projects:
        raise AegisError(
            status=404,
            title="Ticket link not found",
            detail="The requested ticket link does not exist or you do not have access.",
            error_code="LINK_NOT_FOUND",
        )

    display_type = _outgoing_link_type(link.link_type) if is_outgoing else _inverse_link_type(link.link_type)
    before_payload = {
        "link_id": str(link.id),
        "link_type": display_type,
        "source_key": ticket.key,
        "target_key": peer.key,
        "target_project_id": str(peer.project_id),
    }

    await session.delete(link)
    await session.flush()

    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="ticket.link_deleted",
        resource_type="ticket",
        resource_id=str(ticket.id),
        before_json=before_payload,
    )
    await session.commit()


async def list_ticket_watchers(
    session: AsyncSession,
    *,
    ticket: Ticket,
    actor_id: uuid.UUID,
) -> TicketWatcherListResponse:
    """List watchers for a ticket (REQ-036)."""
    rows = (
        await session.execute(
            select(TicketWatcher, User)
            .join(User, User.id == TicketWatcher.user_id)
            .where(TicketWatcher.ticket_id == ticket.id)
            .order_by(TicketWatcher.created_at.asc(), User.display_name.asc())
        )
    ).all()
    items = [
        TicketWatcherRead(
            user_id=user.id,
            display_name=user.display_name,
            email=user.email,
            created_at=watcher.created_at,
        )
        for watcher, user in rows
    ]
    is_watching = any(item.user_id == actor_id for item in items)
    return TicketWatcherListResponse(
        ticket_key=ticket.key,
        watcher_count=len(items),
        is_watching=is_watching,
        items=items,
    )


async def set_ticket_watch(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    actor: Actor,
    watching: bool,
) -> WatchToggleResponse:
    """Idempotently watch or unwatch a ticket for the authenticated project member (REQ-036)."""
    if project.status == "ARCHIVED":
        raise AegisError(
            status=409,
            title="Project is archived",
            detail="Archived projects are read-only until unarchived by an ORG_ADMIN.",
            error_code="PROJECT_ARCHIVED",
        )

    if watching:
        await session.execute(
            pg_insert(TicketWatcher)
            .values(ticket_id=ticket.id, user_id=actor.user_id)
            .on_conflict_do_nothing(index_elements=["ticket_id", "user_id"])
        )
    else:
        await session.execute(
            delete(TicketWatcher).where(
                TicketWatcher.ticket_id == ticket.id,
                TicketWatcher.user_id == actor.user_id,
            )
        )
    await session.commit()

    count = await session.scalar(
        select(func.count()).select_from(TicketWatcher).where(TicketWatcher.ticket_id == ticket.id)
    )
    return WatchToggleResponse(
        ticket_key=ticket.key,
        is_watching=watching,
        watcher_count=int(count or 0),
    )


def _extract_mention_tokens(body_md: str) -> list[str]:
    stripped = _FENCED_CODE_RE.sub(" ", body_md)
    stripped = _INLINE_CODE_RE.sub(" ", stripped)
    tokens: list[str] = []
    for match in _MENTION_RE.finditer(stripped):
        raw = match.group(1).rstrip(".,:;!?)]}")
        if raw:
            tokens.append(raw.lower())
    return tokens


async def _resolve_member_mentions(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    body_md: str,
) -> list[uuid.UUID]:
    """Resolve @mention tokens strictly to active members of the ticket's project (REQ-035)."""
    tokens = _extract_mention_tokens(body_md)
    if not tokens:
        return []

    members = list(
        (
            await session.scalars(
                select(User)
                .join(ProjectMembership, ProjectMembership.user_id == User.id)
                .where(
                    User.org_id == org_id,
                    User.status == "ACTIVE",
                    ProjectMembership.project_id == project_id,
                )
            )
        ).all()
    )
    if not members:
        return []

    by_email: dict[str, uuid.UUID] = {u.email.lower(): u.id for u in members}

    local_counts = Counter(u.email.split("@", 1)[0].lower() for u in members)
    by_local: dict[str, uuid.UUID] = {
        u.email.split("@", 1)[0].lower(): u.id
        for u in members
        if local_counts[u.email.split("@", 1)[0].lower()] == 1
    }

    slug_candidates: list[tuple[str, uuid.UUID]] = []
    for u in members:
        compact = re.sub(r"\s+", "", u.display_name.strip().lower())
        dotted = re.sub(r"\s+", ".", u.display_name.strip().lower())
        if compact:
            slug_candidates.append((compact, u.id))
        if dotted and dotted != compact:
            slug_candidates.append((dotted, u.id))
    slug_counts = Counter(slug for slug, _ in slug_candidates)
    by_slug: dict[str, uuid.UUID] = {slug: uid for slug, uid in slug_candidates if slug_counts[slug] == 1}

    resolved: list[uuid.UUID] = []
    seen: set[uuid.UUID] = set()
    for token in tokens:
        uid = by_email.get(token) or by_local.get(token) or by_slug.get(token)
        if uid is not None and uid not in seen:
            seen.add(uid)
            resolved.append(uid)
    return resolved


def _to_comment_read(comment: Comment, author: User | None) -> CommentRead:
    is_deleted = comment.deleted_at is not None
    raw_mentions = [] if is_deleted else (comment.mentioned_user_ids_json or [])
    mentioned_ids: list[uuid.UUID] = []
    for raw in raw_mentions:
        try:
            mentioned_ids.append(uuid.UUID(str(raw)))
        except ValueError:
            continue
    return CommentRead(
        id=comment.id,
        ticket_id=comment.ticket_id,
        project_id=comment.project_id,
        author_id=comment.author_id,
        author_display_name=author.display_name if author is not None else "Unknown user",
        author_email=author.email if author is not None else "",
        body_md="[Comment deleted]" if is_deleted else comment.body_md,
        mentioned_user_ids=mentioned_ids,
        is_edited=comment.edited_at is not None,
        edited_at=comment.edited_at,
        created_at=comment.created_at,
        deleted_at=comment.deleted_at,
    )


async def list_ticket_comments(
    session: AsyncSession,
    *,
    ticket: Ticket,
    include_deleted: bool = False,
) -> CommentListResponse:
    """List chronological comments for a ticket (REQ-035)."""
    stmt = (
        select(Comment, User).join(User, User.id == Comment.author_id).where(Comment.ticket_id == ticket.id)
    )
    if not include_deleted:
        stmt = stmt.where(Comment.deleted_at.is_(None))
    rows = (await session.execute(stmt.order_by(Comment.created_at.asc(), Comment.id.asc()))).all()
    return CommentListResponse(items=[_to_comment_read(comment, user) for comment, user in rows])


async def create_ticket_comment(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    actor: Actor,
    payload: CommentCreateRequest,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> CommentRead:
    """Create a Markdown comment with strict active project-member @mention resolution (REQ-035)."""
    mentioned_ids = await _resolve_member_mentions(
        session,
        org_id=project.org_id,
        project_id=project.id,
        body_md=payload.body_md,
    )
    mentioned_str = [str(uid) for uid in mentioned_ids]

    comment = Comment(
        ticket_id=ticket.id,
        project_id=project.id,
        author_id=actor.user_id,
        body_md=payload.body_md,
        mentioned_user_ids_json=mentioned_str,
    )
    session.add(comment)
    await session.flush()

    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="ticket.comment_created",
        resource_type="ticket",
        resource_id=str(ticket.id),
        after_json={
            "comment_id": str(comment.id),
            "mentioned_user_ids": mentioned_str,
        },
    )
    if mentioned_ids:
        await notify_ticket_event(
            session,
            project_id=project.id,
            ticket_id=ticket.id,
            actor_id=actor.user_id,
            event_type="mention",
            recipient_ids=mentioned_ids,
            title=f"Mentioned in {ticket.key}",
            body=f"{actor.display_name} mentioned you on {ticket.key}: {ticket.title}",
        )
        await enqueue_event(
            session,
            DomainNotificationEvent(
                org_id=project.org_id,
                project_id=project.id,
                project_key=project.key,
                event_type="ticket.mentioned",
                actor_id=actor.user_id,
                actor_name=actor.display_name,
                ticket_id=ticket.id,
                ticket_key=ticket.key,
                ticket_title=ticket.title,
                priority=ticket.priority,
                mentioned_user_ids=tuple(mentioned_ids),
                comment_excerpt=payload.body_md[:240],
            ),
        )
    await enqueue_event(
        session,
        DomainNotificationEvent(
            org_id=project.org_id,
            project_id=project.id,
            project_key=project.key,
            event_type="ticket.comment_added",
            actor_id=actor.user_id,
            actor_name=actor.display_name,
            ticket_id=ticket.id,
            ticket_key=ticket.key,
            ticket_title=ticket.title,
            priority=ticket.priority,
            comment_excerpt=payload.body_md[:240],
        ),
    )
    mentioned_set = set(mentioned_ids)
    watcher_ids = [
        uid
        for uid in (
            await session.scalars(select(TicketWatcher.user_id).where(TicketWatcher.ticket_id == ticket.id))
        ).all()
        if uid not in mentioned_set
    ]
    if watcher_ids:
        await notify_ticket_event(
            session,
            project_id=project.id,
            ticket_id=ticket.id,
            actor_id=actor.user_id,
            event_type="watched_update",
            recipient_ids=watcher_ids,
            title=f"New comment on {ticket.key}",
            body=f"{actor.display_name} commented on {ticket.key}: {ticket.title}",
        )
    await session.commit()
    await session.refresh(comment)
    author = await session.scalar(select(User).where(User.id == actor.user_id))
    return _to_comment_read(comment, author)


async def update_ticket_comment(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    actor: Actor,
    comment_id: uuid.UUID,
    payload: CommentUpdateRequest,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> CommentRead:
    """Edit own comment, tracking edited_at and re-resolving project-scoped mentions (REQ-035)."""
    comment = await session.scalar(
        select(Comment).where(
            Comment.id == comment_id,
            Comment.ticket_id == ticket.id,
            Comment.deleted_at.is_(None),
        )
    )
    if comment is None:
        raise AegisError(
            status=404,
            title="Comment not found",
            detail="The requested comment does not exist.",
            error_code="COMMENT_NOT_FOUND",
        )
    if comment.author_id != actor.user_id:
        raise AegisError(
            status=403,
            title="Comment edit forbidden",
            detail="Only the comment author may edit this comment.",
            error_code="COMMENT_EDIT_FORBIDDEN",
        )

    mentioned_ids = await _resolve_member_mentions(
        session,
        org_id=project.org_id,
        project_id=project.id,
        body_md=payload.body_md,
    )
    mentioned_str = [str(uid) for uid in mentioned_ids]
    now = datetime.now(UTC)

    comment.body_md = payload.body_md
    comment.mentioned_user_ids_json = mentioned_str
    comment.edited_at = now
    await session.flush()

    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="ticket.comment_edited",
        resource_type="ticket",
        resource_id=str(ticket.id),
        before_json={"comment_id": str(comment.id)},
        after_json={
            "comment_id": str(comment.id),
            "edited_at": now.isoformat(),
            "mentioned_user_ids": mentioned_str,
        },
    )
    await session.commit()
    await session.refresh(comment)
    author = await session.scalar(select(User).where(User.id == comment.author_id))
    return _to_comment_read(comment, author)


async def soft_delete_ticket_comment(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    role: str | None,
    actor: Actor,
    comment_id: uuid.UUID,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> None:
    """Soft-delete a comment by its author or PROJECT_LEAD/PROJECT_ADMIN moderator (REQ-035)."""
    comment = await session.scalar(
        select(Comment).where(
            Comment.id == comment_id,
            Comment.ticket_id == ticket.id,
            Comment.deleted_at.is_(None),
        )
    )
    if comment is None:
        raise AegisError(
            status=404,
            title="Comment not found",
            detail="The requested comment does not exist.",
            error_code="COMMENT_NOT_FOUND",
        )
    if comment.author_id != actor.user_id and role not in {"PROJECT_ADMIN", "PROJECT_LEAD"}:
        raise AegisError(
            status=403,
            title="Comment delete forbidden",
            detail="Only the comment author, PROJECT_LEAD, or PROJECT_ADMIN may delete this comment.",
            error_code="COMMENT_DELETE_FORBIDDEN",
        )

    now = datetime.now(UTC)
    comment.deleted_at = now
    await session.flush()

    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="ticket.comment_deleted",
        resource_type="ticket",
        resource_id=str(ticket.id),
        before_json={
            "comment_id": str(comment.id),
            "author_id": str(comment.author_id),
        },
    )
    await session.commit()


def _classify_activity_kind(action: str) -> ActivityKind:
    if action == "ticket.transitioned":
        return "status_change"
    if action == "ticket.updated":
        return "field_edit"
    if action.startswith("ticket.comment_"):
        return "comment"
    if action.startswith("ticket.link_"):
        return "link"
    return "lifecycle"


def _sanitize_link_payload(
    payload: dict[str, Any] | None,
    *,
    current_project_id: uuid.UUID,
    allowed_project_ids: set[uuid.UUID],
) -> dict[str, Any] | None:
    if payload is None:
        return None
    copied = dict(payload)
    raw_target_proj = copied.get("target_project_id")
    if isinstance(raw_target_proj, str):
        try:
            target_proj_uuid = uuid.UUID(raw_target_proj)
        except ValueError:
            target_proj_uuid = None
        if (
            target_proj_uuid is not None
            and target_proj_uuid != current_project_id
            and target_proj_uuid not in allowed_project_ids
        ):
            copied["target_key"] = "[Restricted ticket]"
            copied.pop("target_project_id", None)
    return copied


async def list_ticket_activity(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    actor: Actor,
    limit: int = 100,
) -> TicketActivityListResponse:
    """Return chronological activity timeline for a ticket (REQ-040)."""
    events = list(
        (
            await session.scalars(
                select(AuditEvent)
                .where(
                    AuditEvent.project_id == project.id,
                    AuditEvent.resource_type == "ticket",
                    AuditEvent.resource_id == str(ticket.id),
                )
                .order_by(AuditEvent.created_at.asc(), AuditEvent.id.asc())
                .limit(limit)
            )
        ).all()
    )
    if not events:
        return TicketActivityListResponse(ticket_key=ticket.key, items=[])

    actor_ids = {ev.actor_id for ev in events if ev.actor_id is not None}
    actor_names: dict[uuid.UUID, str] = {}
    if actor_ids:
        user_rows = (
            await session.execute(select(User.id, User.display_name).where(User.id.in_(actor_ids)))
        ).all()
        actor_names = {uid: name for uid, name in user_rows}

    cross_project_ids: set[uuid.UUID] = set()
    for ev in events:
        if not ev.action.startswith("ticket.link_"):
            continue
        for payload_dict in (ev.before_json, ev.after_json):
            if not isinstance(payload_dict, dict):
                continue
            raw_pid = payload_dict.get("target_project_id")
            if isinstance(raw_pid, str):
                try:
                    pid = uuid.UUID(raw_pid)
                except ValueError:
                    continue
                if pid != project.id:
                    cross_project_ids.add(pid)

    allowed_cross_projects = await _authorized_project_map(
        session,
        actor=actor,
        project_ids=cross_project_ids,
    )
    allowed_cross_ids = set(allowed_cross_projects.keys())

    items: list[TicketActivityItem] = []
    for ev in events:
        kind = _classify_activity_kind(ev.action)
        before_val = ev.before_json
        after_val = ev.after_json
        if kind == "link":
            before_val = _sanitize_link_payload(
                before_val,
                current_project_id=project.id,
                allowed_project_ids=allowed_cross_ids,
            )
            after_val = _sanitize_link_payload(
                after_val,
                current_project_id=project.id,
                allowed_project_ids=allowed_cross_ids,
            )
        items.append(
            TicketActivityItem(
                id=ev.id,
                kind=kind,
                action=ev.action,
                actor_id=ev.actor_id,
                actor_display_name=actor_names.get(ev.actor_id) if ev.actor_id is not None else None,
                created_at=ev.created_at,
                before=before_val,
                after=after_val,
            )
        )
    return TicketActivityListResponse(ticket_key=ticket.key, items=items)
