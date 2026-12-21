"""Ticket hydration, PDP lookup, and optimistic-concurrency conflict helpers."""

from __future__ import annotations

import uuid
from collections import defaultdict
from typing import NoReturn

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.projects.models import Label, Project
from aegispm.projects.schemas import LabelRead
from aegispm.projects.service import get_membership_role, to_project_context
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError
from aegispm.tickets._helpers import _not_found_ticket_error
from aegispm.tickets.models import Ticket, TicketLabel, TicketWatcher
from aegispm.tickets.schemas import (
    SubtaskSummary,
    TicketDetailResponse,
    TicketRead,
    TicketSummaryRead,
)
from aegispm.workflows.service import get_workflow_statuses


async def hydrate_tickets(
    session: AsyncSession,
    *,
    tickets: list[Ticket],
    project_key: str,
    actor_id: uuid.UUID,
) -> list[TicketRead]:
    if not tickets:
        return []
    ticket_ids = [t.id for t in tickets]
    project_id = tickets[0].project_id

    statuses = await get_workflow_statuses(session, project_id)
    cat_by_status = {s.status_key: s.category for s in statuses}

    label_rows = (
        await session.execute(
            select(TicketLabel.ticket_id, Label)
            .join(Label, Label.id == TicketLabel.label_id)
            .where(TicketLabel.ticket_id.in_(ticket_ids))
            .order_by(Label.name.asc())
        )
    ).all()
    labels_by_ticket: dict[uuid.UUID, list[LabelRead]] = defaultdict(list)
    for tid, lbl in label_rows:
        labels_by_ticket[tid].append(LabelRead.model_validate(lbl))

    watcher_counts_rows = (
        await session.execute(
            select(TicketWatcher.ticket_id, func.count())
            .where(TicketWatcher.ticket_id.in_(ticket_ids))
            .group_by(TicketWatcher.ticket_id)
        )
    ).all()
    watcher_counts: dict[uuid.UUID, int] = {tid: int(cnt) for tid, cnt in watcher_counts_rows}

    actor_watching = set(
        (
            await session.scalars(
                select(TicketWatcher.ticket_id).where(
                    TicketWatcher.ticket_id.in_(ticket_ids),
                    TicketWatcher.user_id == actor_id,
                )
            )
        ).all()
    )

    subtask_rows = (
        await session.execute(
            select(Ticket.parent_ticket_id, Ticket.status_key, func.count())
            .where(Ticket.parent_ticket_id.in_(ticket_ids), Ticket.deleted_at.is_(None))
            .group_by(Ticket.parent_ticket_id, Ticket.status_key)
        )
    ).all()
    subtask_stats: dict[uuid.UUID, dict[str, int]] = defaultdict(
        lambda: {"total": 0, "completed": 0, "in_progress": 0, "blocked": 0}
    )
    for parent_id, st_key, cnt_raw in subtask_rows:
        if parent_id is None:
            continue
        cnt = int(cnt_raw)
        bucket = subtask_stats[parent_id]
        bucket["total"] += cnt
        category = cat_by_status.get(st_key, st_key)
        if category == "DONE" or st_key == "DONE":
            bucket["completed"] += cnt
        elif category in {"IN_PROGRESS", "REVIEW"} or st_key in {"IN_PROGRESS", "IN_REVIEW", "QA_READY"}:
            bucket["in_progress"] += cnt
        elif category == "BLOCKED" or st_key == "BLOCKED":
            bucket["blocked"] += cnt

    result: list[TicketRead] = []
    for t in tickets:
        st = subtask_stats.get(t.id)
        if st is None or st["total"] == 0:
            summary = SubtaskSummary()
        else:
            pct = round((st["completed"] * 100) / st["total"])
            summary = SubtaskSummary(
                total=st["total"],
                completed=st["completed"],
                in_progress=st["in_progress"],
                blocked=st["blocked"],
                percent_complete=pct,
            )
        result.append(
            TicketRead(
                id=t.id,
                org_id=t.org_id,
                project_id=t.project_id,
                project_key=project_key,
                ticket_number=t.ticket_number,
                key=t.key,
                type=t.type,
                title=t.title,
                description_md=t.description_md,
                status_key=t.status_key,
                priority=t.priority,
                assignee_id=t.assignee_id,
                reporter_id=t.reporter_id,
                epic_id=t.epic_id,
                parent_ticket_id=t.parent_ticket_id,
                sprint_id=t.sprint_id,
                story_points=t.story_points,
                rollover_count=t.rollover_count,
                due_date=t.due_date,
                rank=t.rank,
                blocker_reason=t.blocker_reason,
                resolution=t.resolution,
                started_at=t.started_at,
                completed_at=t.completed_at,
                blocked_since=t.blocked_since,
                blocked_duration_sec=t.blocked_duration_sec,
                version=t.version,
                created_at=t.created_at,
                updated_at=t.updated_at,
                labels=labels_by_ticket.get(t.id, []),
                subtask_summary=summary,
                watcher_count=watcher_counts.get(t.id, 0),
                is_watching=t.id in actor_watching,
            )
        )
    return result


async def hydrate_ticket_detail(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project_key: str,
    actor_id: uuid.UUID,
) -> TicketDetailResponse:
    base = (
        await hydrate_tickets(
            session,
            tickets=[ticket],
            project_key=project_key,
            actor_id=actor_id,
        )
    )[0]
    subtask_rows = (
        await session.scalars(
            select(Ticket)
            .where(Ticket.parent_ticket_id == ticket.id, Ticket.deleted_at.is_(None))
            .order_by(Ticket.rank.asc(), Ticket.id.asc())
        )
    ).all()
    return TicketDetailResponse(
        **base.model_dump(),
        subtasks=[TicketSummaryRead.model_validate(s) for s in subtask_rows],
    )


async def load_and_authorize_ticket(
    session: AsyncSession,
    *,
    actor: Actor,
    ticket_key: str,
    action: str,
) -> tuple[Ticket, Project, str | None]:
    """Load an active ticket by key and authorize via PDP with zero cross-project existence leakage."""
    norm_key = ticket_key.strip().upper()
    ticket = await session.scalar(
        select(Ticket).where(
            Ticket.org_id == actor.org_id,
            Ticket.key == norm_key,
            Ticket.deleted_at.is_(None),
        )
    )
    if ticket is None:
        raise _not_found_ticket_error()

    project = await session.scalar(select(Project).where(Project.id == ticket.project_id))
    if project is None:
        raise _not_found_ticket_error()

    role = await get_membership_role(session, project.id, actor.user_id)
    try:
        authorize_project(actor, action, to_project_context(project), role)
    except AegisError as exc:
        if exc.status == 404:
            raise _not_found_ticket_error() from exc
        raise
    return ticket, project, role


async def _raise_version_conflict(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project_key: str,
    actor_id: uuid.UUID,
    detail: str = "Ticket was modified by another user. Reload latest state before retrying.",
) -> NoReturn:
    latest_state = await hydrate_ticket_detail(
        session,
        ticket=ticket,
        project_key=project_key,
        actor_id=actor_id,
    )
    raise AegisError(
        status=409,
        title="Version conflict",
        detail=detail,
        error_code="VERSION_CONFLICT",
        error_type="https://aegispm.local/errors/version-conflict",
        extra={"latest_server_state": latest_state.model_dump(mode="json")},
    )


async def _rollback_and_raise_version_conflict(
    session: AsyncSession,
    *,
    ticket_id: uuid.UUID,
    project_key: str,
    actor_id: uuid.UUID,
    detail: str = "Ticket was modified by another user. Reload latest state before retrying.",
) -> NoReturn:
    # PITFALL-001: scalar identifiers passed in before rollback expires ORM objects
    await session.rollback()
    latest_ticket = await session.scalar(
        select(Ticket)
        .where(Ticket.id == ticket_id, Ticket.deleted_at.is_(None))
        .execution_options(populate_existing=True)
    )
    if latest_ticket is None:
        raise _not_found_ticket_error()
    await _raise_version_conflict(
        session,
        ticket=latest_ticket,
        project_key=project_key,
        actor_id=actor_id,
        detail=detail,
    )
