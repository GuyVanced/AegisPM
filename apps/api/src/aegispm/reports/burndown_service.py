"""Sprint burndown & velocity report services."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.projects.models import Project
from aegispm.reports.models import DailyBurndownPoint, SprintReportSnapshot
from aegispm.reports.schemas import (
    BurndownPointRead,
    BurndownScopeMarker,
    SprintBurndownResponse,
    SprintVelocityResponse,
    VelocitySprintBar,
)
from aegispm.shared.errors import AegisError
from aegispm.sprints.models import Sprint, SprintScopeEvent
from aegispm.tickets.models import Ticket

CLOSED_STATUSES = {"DONE", "CANCELLED"}


async def record_daily_burndown_snapshot(
    session: AsyncSession,
    *,
    sprint: Sprint,
    point_date: date | None = None,
) -> DailyBurndownPoint:
    """Idempotently capture or update a sprint's daily burndown point."""
    snap_date = point_date or datetime.now(UTC).date()
    tickets = (
        await session.scalars(
            select(Ticket).where(
                Ticket.project_id == sprint.project_id,
                Ticket.sprint_id == sprint.id,
                Ticket.deleted_at.is_(None),
            )
        )
    ).all()
    total_pts = sum(t.story_points or 0 for t in tickets)
    completed_pts = sum((t.story_points or 0) for t in tickets if t.status_key == "DONE")
    remaining_pts = sum((t.story_points or 0) for t in tickets if t.status_key not in CLOSED_STATUSES)
    total_tickets = len(tickets)
    remaining_tickets = sum(1 for t in tickets if t.status_key not in CLOSED_STATUSES)

    scope_events = (
        await session.scalars(
            select(SprintScopeEvent).where(
                SprintScopeEvent.sprint_id == sprint.id,
                func.date(SprintScopeEvent.created_at) == snap_date,
            )
        )
    ).all()
    added_pts = sum(e.story_points_at_change or 0 for e in scope_events if e.change_type == "ADDED")
    removed_pts = sum(e.story_points_at_change or 0 for e in scope_events if e.change_type == "REMOVED")

    existing = await session.scalar(
        select(DailyBurndownPoint).where(
            DailyBurndownPoint.sprint_id == sprint.id,
            DailyBurndownPoint.point_date == snap_date,
        )
    )
    if existing is None:
        existing = DailyBurndownPoint(
            sprint_id=sprint.id,
            project_id=sprint.project_id,
            point_date=snap_date,
        )
        session.add(existing)

    existing.total_points = total_pts
    existing.remaining_points = remaining_pts
    existing.completed_points = completed_pts
    existing.total_tickets = total_tickets
    existing.remaining_tickets = remaining_tickets
    existing.scope_added_points = added_pts
    existing.scope_removed_points = removed_pts
    await session.flush()
    return existing


async def capture_all_active_sprint_burndowns(session: AsyncSession) -> int:
    """Capture today's burndown snapshot for every ACTIVE sprint across the org."""
    active_sprints = (await session.scalars(select(Sprint).where(Sprint.status == "ACTIVE"))).all()
    for sprint in active_sprints:
        await record_daily_burndown_snapshot(session, sprint=sprint)
    return len(active_sprints)


async def get_sprint_burndown(
    session: AsyncSession,
    *,
    project: Project,
    sprint_id: uuid.UUID | None = None,
) -> SprintBurndownResponse:
    sprint: Sprint | None = None
    if sprint_id is not None:
        sprint = await session.scalar(
            select(Sprint).where(Sprint.id == sprint_id, Sprint.project_id == project.id)
        )
        if sprint is None:
            raise AegisError(404, "Not Found", "Sprint not found.", "SPRINT_NOT_FOUND")
    else:
        sprint = await session.scalar(
            select(Sprint).where(Sprint.project_id == project.id, Sprint.status == "ACTIVE")
        )
        if sprint is None:
            sprint = await session.scalar(
                select(Sprint)
                .where(Sprint.project_id == project.id, Sprint.status == "COMPLETED")
                .order_by(Sprint.completed_at.desc())
                .limit(1)
            )

    if sprint is None:
        return SprintBurndownResponse(
            project_key=project.key,
            sprint_id=None,
            sprint_name=None,
            sprint_status=None,
            start_date=None,
            end_date=None,
            committed_points=0,
            points=[],
            scope_markers=[],
        )

    today = datetime.now(UTC).date()
    start_d = sprint.start_date or (sprint.started_at.date() if sprint.started_at else today)
    end_d = sprint.end_date or (start_d + timedelta(days=13))
    if end_d < start_d:
        end_d = start_d

    stored = (
        await session.scalars(
            select(DailyBurndownPoint)
            .where(DailyBurndownPoint.sprint_id == sprint.id)
            .order_by(DailyBurndownPoint.point_date.asc())
        )
    ).all()
    by_date: dict[date, DailyBurndownPoint] = {p.point_date: p for p in stored}

    if sprint.status == "ACTIVE" and today not in by_date:
        live = await record_daily_burndown_snapshot(session, sprint=sprint, point_date=today)
        by_date[today] = live

    committed = sprint.committed_points
    if committed == 0 and by_date:
        committed = by_date[min(by_date)].total_points

    total_days = max((end_d - start_d).days, 1)
    points: list[BurndownPointRead] = []
    for dt in sorted(by_date.keys()):
        row = by_date[dt]
        elapsed = max(0, min((dt - start_d).days, total_days))
        ideal = round(max(0.0, committed * (1.0 - elapsed / total_days)), 2)
        points.append(
            BurndownPointRead(
                point_date=dt,
                ideal_points=ideal,
                remaining_points=row.remaining_points,
                completed_points=row.completed_points,
                total_points=row.total_points,
                remaining_tickets=row.remaining_tickets,
                total_tickets=row.total_tickets,
                scope_added_points=row.scope_added_points,
                scope_removed_points=row.scope_removed_points,
            )
        )

    scope_rows = (
        await session.execute(
            select(SprintScopeEvent, Ticket.key)
            .join(Ticket, Ticket.id == SprintScopeEvent.ticket_id)
            .where(SprintScopeEvent.sprint_id == sprint.id)
            .order_by(SprintScopeEvent.created_at.asc())
        )
    ).all()
    markers = [
        BurndownScopeMarker(
            event_date=ev.created_at.date(),
            change_type=ev.change_type,
            ticket_key=t_key,
            story_points=ev.story_points_at_change or 0,
        )
        for ev, t_key in scope_rows
    ]

    return SprintBurndownResponse(
        project_key=project.key,
        sprint_id=sprint.id,
        sprint_name=sprint.name,
        sprint_status=sprint.status,
        start_date=start_d,
        end_date=end_d,
        committed_points=committed,
        points=points,
        scope_markers=markers,
    )


async def get_sprint_velocity(
    session: AsyncSession,
    *,
    project: Project,
    limit: int = 6,
) -> SprintVelocityResponse:
    rows = (
        await session.execute(
            select(SprintReportSnapshot, Sprint.name)
            .join(Sprint, Sprint.id == SprintReportSnapshot.sprint_id)
            .where(SprintReportSnapshot.project_id == project.id)
            .order_by(SprintReportSnapshot.snapshot_date.desc(), SprintReportSnapshot.created_at.desc())
            .limit(max(1, min(limit, 24)))
        )
    ).all()
    bars: list[VelocitySprintBar] = []
    for snap, s_name in reversed(rows):
        metrics = snap.metrics_json or {}
        rollover = int(metrics.get("rolled_over_tickets", 0)) if isinstance(metrics, dict) else 0
        bars.append(
            VelocitySprintBar(
                sprint_id=snap.sprint_id,
                sprint_name=s_name,
                snapshot_date=snap.snapshot_date,
                committed_points=snap.total_points,
                completed_points=snap.completed_points,
                scope_added_points=snap.scope_added_points,
                scope_removed_points=snap.scope_removed_points,
                rollover_count=rollover,
            )
        )

    if not bars:
        return SprintVelocityResponse(
            project_key=project.key,
            sprints=[],
            average_committed_points=0.0,
            average_completed_points=0.0,
            completion_rate_pct=0.0,
        )

    avg_committed = round(sum(b.committed_points for b in bars) / len(bars), 2)
    avg_completed = round(sum(b.completed_points for b in bars) / len(bars), 2)
    total_committed = sum(b.committed_points for b in bars)
    total_completed = sum(b.completed_points for b in bars)
    rate = round((total_completed / total_committed) * 100.0, 1) if total_committed else 0.0
    return SprintVelocityResponse(
        project_key=project.key,
        sprints=bars,
        average_committed_points=avg_committed,
        average_completed_points=avg_completed,
        completion_rate_pct=rate,
    )
