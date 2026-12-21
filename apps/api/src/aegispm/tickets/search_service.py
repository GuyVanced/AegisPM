"""Global PostgreSQL FTS (tsvector) + pg_trgm search service (strictly membership-scoped)."""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.projects.models import Label, Project
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError
from aegispm.tickets._helpers import (
    _decode_offset_cursor,
    _encode_offset_cursor,
    _expand_csv_values,
)
from aegispm.tickets.models import Comment, Ticket, TicketLabel
from aegispm.tickets.my_work_service import get_my_work
from aegispm.tickets.saved_views_service import (
    create_saved_view,
    delete_saved_view,
    list_saved_views,
)
from aegispm.tickets.search_schemas import SearchFacets, SearchResponse, SearchTicketItem

__all__ = [
    "create_saved_view",
    "delete_saved_view",
    "get_my_work",
    "list_saved_views",
    "search_tickets",
]


def _escape_like(raw: str) -> str:
    return raw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def search_tickets(
    session: AsyncSession,
    *,
    actor: Actor,
    q: str,
    project_key: str | None = None,
    statuses: list[str] | None = None,
    priorities: list[str] | None = None,
    types: list[str] | None = None,
    cursor: str | None = None,
    limit: int = 20,
) -> SearchResponse:
    """Execute membership-scoped FTS (tsvector) + pg_trgm ticket search with facets."""
    q_clean = q.strip()
    if not q_clean:
        raise AegisError(
            status=422,
            title="Invalid search query",
            detail="Search query must not be blank.",
            error_code="INVALID_SEARCH_QUERY",
        )

    offset = _decode_offset_cursor(cursor)
    q_upper = q_clean.upper()
    escaped_q = _escape_like(q_clean)
    tsq = func.websearch_to_tsquery("english", q_clean)

    comment_match = exists(
        select(Comment.id).where(
            Comment.ticket_id == Ticket.id,
            Comment.deleted_at.is_(None),
            func.to_tsvector("english", Comment.body_md).op("@@")(tsq),
        )
    )
    label_match = exists(
        select(TicketLabel.ticket_id)
        .join(Label, Label.id == TicketLabel.label_id)
        .where(
            TicketLabel.ticket_id == Ticket.id,
            Label.name.ilike(f"%{escaped_q}%", escape="\\"),
        )
    )
    match_predicate = or_(
        func.upper(Ticket.key) == q_upper,
        Ticket.key.ilike(f"{escaped_q}%", escape="\\"),
        Ticket.title.ilike(f"%{escaped_q}%", escape="\\"),
        Ticket.search_tsv.op("@@")(tsq),
        func.similarity(Ticket.key, q_clean) >= 0.3,
        func.similarity(Ticket.title, q_clean) >= 0.25,
        comment_match,
        label_match,
    )

    filters: list[Any] = [
        Ticket.org_id == actor.org_id,
        Ticket.deleted_at.is_(None),
        match_predicate,
    ]
    if project_key is not None and project_key.strip():
        filters.append(Project.key == project_key.strip().upper())
    norm_statuses = _expand_csv_values(statuses)
    if norm_statuses:
        filters.append(Ticket.status_key.in_(norm_statuses))
    norm_priorities = _expand_csv_values(priorities)
    if norm_priorities:
        filters.append(Ticket.priority.in_(norm_priorities))
    norm_types = _expand_csv_values(types)
    if norm_types:
        filters.append(Ticket.type.in_(norm_types))

    membership_join = and_(
        ProjectMembership.project_id == Ticket.project_id,
        ProjectMembership.user_id == actor.user_id,
    )
    project_join = and_(Project.id == Ticket.project_id, Project.org_id == actor.org_id)

    exact_key_boost = case((func.upper(Ticket.key) == q_upper, 10.0), else_=0.0)
    prefix_key_boost = case((Ticket.key.ilike(f"{escaped_q}%", escape="\\"), 4.0), else_=0.0)
    fts_rank = func.coalesce(func.ts_rank_cd(Ticket.search_tsv, tsq), 0.0)
    trgm_rank = func.greatest(
        func.coalesce(func.similarity(Ticket.key, q_clean), 0.0),
        func.coalesce(func.similarity(Ticket.title, q_clean), 0.0),
    )
    score_expr = (exact_key_boost + prefix_key_boost + (fts_rank * 2.0) + trgm_rank).label("score")
    snippet_source = func.concat(Ticket.title, " — ", Ticket.description_md)
    snippet_expr = func.ts_headline(
        "english", snippet_source, tsq, "MaxWords=24, MinWords=6, ShortWord=2"
    ).label("snippet")

    rows = (
        await session.execute(
            select(Ticket, Project.key, Project.name, score_expr, snippet_expr)
            .join(ProjectMembership, membership_join)
            .join(Project, project_join)
            .where(*filters)
            .order_by(score_expr.desc(), Ticket.updated_at.desc(), Ticket.id.asc())
            .offset(offset)
            .limit(limit + 1)
        )
    ).all()

    has_more = len(rows) > limit
    page_rows = cast(
        list[tuple[Ticket, str, str, float | None, str | None]],
        [tuple(r) for r in rows[:limit]],
    )
    next_cursor = _encode_offset_cursor(offset + limit) if has_more else None

    proj_facet_rows = (
        await session.execute(
            select(Project.key, func.count(Ticket.id))
            .join(ProjectMembership, membership_join)
            .join(Project, project_join)
            .where(*filters)
            .group_by(Project.key)
            .order_by(Project.key.asc())
        )
    ).all()
    status_facet_rows = (
        await session.execute(
            select(Ticket.status_key, func.count(Ticket.id))
            .join(ProjectMembership, membership_join)
            .join(Project, project_join)
            .where(*filters)
            .group_by(Ticket.status_key)
        )
    ).all()
    priority_facet_rows = (
        await session.execute(
            select(Ticket.priority, func.count(Ticket.id))
            .join(ProjectMembership, membership_join)
            .join(Project, project_join)
            .where(*filters)
            .group_by(Ticket.priority)
        )
    ).all()

    by_project = {str(k): int(v) for k, v in proj_facet_rows}
    by_status = {str(k): int(v) for k, v in status_facet_rows}
    by_priority = {str(k): int(v) for k, v in priority_facet_rows}
    total_count = sum(by_project.values())

    items = [
        SearchTicketItem(
            id=t.id,
            key=t.key,
            project_id=t.project_id,
            project_key=p_key,
            project_name=p_name,
            type=t.type,
            title=t.title,
            status_key=t.status_key,
            priority=t.priority,
            assignee_id=t.assignee_id,
            due_date=t.due_date,
            updated_at=t.updated_at,
            score=round(float(score or 0.0), 4),
            snippet=str(snippet) if snippet else t.title,
        )
        for t, p_key, p_name, score, snippet in page_rows
    ]
    return SearchResponse(
        query=q_clean,
        items=items,
        total_count=total_count,
        next_cursor=next_cursor,
        facets=SearchFacets(by_project=by_project, by_status=by_status, by_priority=by_priority),
    )
