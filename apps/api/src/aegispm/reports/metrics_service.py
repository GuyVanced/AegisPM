"""Cycle-time, status aging, and team workload report services."""

from __future__ import annotations

import math
import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.identity.models import User
from aegispm.projects.models import Project
from aegispm.rbac.models import ProjectMembership
from aegispm.reports.schemas import (
    AgingTicketRead,
    CycleTimeReportResponse,
    StatusAgingBucket,
    WorkloadMemberRow,
    WorkloadReportResponse,
)
from aegispm.tickets.models import Ticket

CLOSED_STATUSES = {"DONE", "CANCELLED"}


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    rank = (len(sorted_vals) - 1) * pct
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return round(sorted_vals[low], 2)
    val = sorted_vals[low] + (sorted_vals[high] - sorted_vals[low]) * (rank - low)
    return round(val, 2)


async def get_cycle_time_report(
    session: AsyncSession,
    *,
    project: Project,
    days: int = 30,
    aging_threshold_days: int = 3,
) -> CycleTimeReportResponse:
    now = datetime.now(UTC)
    cutoff = now - timedelta(days=max(1, days))

    completed = (
        await session.scalars(
            select(Ticket).where(
                Ticket.project_id == project.id,
                Ticket.deleted_at.is_(None),
                Ticket.status_key == "DONE",
                Ticket.completed_at.is_not(None),
                Ticket.completed_at >= cutoff,
            )
        )
    ).all()
    cycle_days: list[float] = []
    for t in completed:
        if t.completed_at is None:
            continue
        start_ts = t.started_at or t.created_at
        delta_days = max(0.0, (t.completed_at - start_ts).total_seconds() / 86400.0)
        cycle_days.append(delta_days)
    cycle_days.sort()

    active_rows = (
        await session.execute(
            select(Ticket, User.display_name)
            .outerjoin(User, User.id == Ticket.assignee_id)
            .where(
                Ticket.project_id == project.id,
                Ticket.deleted_at.is_(None),
                Ticket.status_key.not_in(list(CLOSED_STATUSES)),
            )
        )
    ).all()

    by_status: dict[str, list[float]] = defaultdict(list)
    stuck: list[AgingTicketRead] = []
    for ticket, assignee_name in active_rows:
        anchor = (
            ticket.blocked_since
            if ticket.status_key == "BLOCKED" and ticket.blocked_since
            else (ticket.updated_at or ticket.created_at)
        )
        age = round(max(0.0, (now - anchor).total_seconds() / 86400.0), 2)
        by_status[ticket.status_key].append(age)
        if age >= float(aging_threshold_days):
            stuck.append(
                AgingTicketRead(
                    ticket_id=ticket.id,
                    key=ticket.key,
                    title=ticket.title,
                    status_key=ticket.status_key,
                    priority=ticket.priority,
                    assignee_name=assignee_name,
                    days_in_status=age,
                    is_blocked=ticket.status_key == "BLOCKED",
                )
            )
    stuck.sort(key=lambda r: r.days_in_status, reverse=True)

    buckets = [
        StatusAgingBucket(
            status_key=st,
            ticket_count=len(ages),
            avg_days=round(sum(ages) / len(ages), 2),
            max_days=round(max(ages), 2),
        )
        for st, ages in sorted(by_status.items())
    ]

    return CycleTimeReportResponse(
        project_key=project.key,
        window_days=days,
        aging_threshold_days=aging_threshold_days,
        sample_size=len(cycle_days),
        median_days=_percentile(cycle_days, 0.50),
        p85_days=_percentile(cycle_days, 0.85),
        status_buckets=buckets,
        stuck_tickets=stuck,
    )


async def get_workload_report(
    session: AsyncSession,
    *,
    project: Project,
    overload_ticket_threshold: int = 5,
    overload_points_threshold: int = 13,
) -> WorkloadReportResponse:
    member_rows = (
        await session.execute(
            select(ProjectMembership.role, User)
            .join(User, User.id == ProjectMembership.user_id)
            .where(ProjectMembership.project_id == project.id, User.status == "ACTIVE")
            .order_by(User.display_name.asc())
        )
    ).all()

    active_tickets = (
        await session.scalars(
            select(Ticket).where(
                Ticket.project_id == project.id,
                Ticket.deleted_at.is_(None),
                Ticket.status_key.not_in(list(CLOSED_STATUSES)),
            )
        )
    ).all()

    counts: dict[uuid.UUID | None, list[Ticket]] = defaultdict(list)
    for t in active_tickets:
        counts[t.assignee_id].append(t)

    rows: list[WorkloadMemberRow] = []
    for role, user in member_rows:
        t_list = counts.get(user.id, [])
        pts = sum(t.story_points or 0 for t in t_list)
        in_prog = sum(1 for t in t_list if t.status_key == "IN_PROGRESS")
        blocked = sum(1 for t in t_list if t.status_key == "BLOCKED")
        overloaded = len(t_list) > overload_ticket_threshold or pts > overload_points_threshold
        rows.append(
            WorkloadMemberRow(
                user_id=user.id,
                display_name=user.display_name,
                email=user.email,
                role=role,
                active_tickets=len(t_list),
                in_progress_tickets=in_prog,
                blocked_tickets=blocked,
                story_points=pts,
                overloaded=overloaded,
            )
        )

    unassigned_list = counts.get(None, [])
    if unassigned_list:
        rows.append(
            WorkloadMemberRow(
                user_id=None,
                display_name="Unassigned",
                email=None,
                role=None,
                active_tickets=len(unassigned_list),
                in_progress_tickets=sum(1 for t in unassigned_list if t.status_key == "IN_PROGRESS"),
                blocked_tickets=sum(1 for t in unassigned_list if t.status_key == "BLOCKED"),
                story_points=sum(t.story_points or 0 for t in unassigned_list),
                overloaded=False,
            )
        )

    rows.sort(key=lambda r: (r.user_id is None, -r.active_tickets, r.display_name.lower()))
    return WorkloadReportResponse(
        project_key=project.key,
        overload_ticket_threshold=overload_ticket_threshold,
        overload_points_threshold=overload_points_threshold,
        members=rows,
    )
