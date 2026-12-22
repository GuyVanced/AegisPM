"""Deterministic M4 seed data: historical sprint velocity snapshots & active burndown curve."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.projects.service import get_project_by_key
from aegispm.reports.models import DailyBurndownPoint, SprintReportSnapshot
from aegispm.sprints.models import Sprint


async def seed_m4_reports_async(session: AsyncSession, *, org_id: uuid.UUID) -> int:
    """Idempotently seed 4 completed historical sprints + active sprint burndown points for CORE."""
    created = 0
    core = await get_project_by_key(session, org_id, "CORE")
    if core is None or not core.sprints_enabled:
        return 0

    today = date.today()
    now = datetime.now(UTC)

    # 1. Seed 4 historical completed sprints with immutable velocity snapshots if none exist
    existing_snaps = (
        await session.scalar(
            select(func.count(SprintReportSnapshot.id)).where(
                SprintReportSnapshot.project_id == core.id
            )
        )
        or 0
    )
    if existing_snaps == 0:
        history = [
            ("Sprint 10 — Auth & RBAC", 26, 24, 2, 0, 1, 56),
            ("Sprint 11 — Ticket Core", 30, 28, 3, 1, 1, 42),
            ("Sprint 12 — Search & Inbox", 28, 26, 0, 2, 1, 28),
            ("Sprint 13 — Slack Outbox", 32, 30, 4, 0, 1, 14),
        ]
        for name, committed, completed, added, removed, rolled, days_ago in history:
            start_d = today - timedelta(days=days_ago + 13)
            end_d = today - timedelta(days=days_ago)
            sp = Sprint(
                project_id=core.id,
                name=name,
                goal=f"Historical completed velocity baseline for {name}.",
                status="COMPLETED",
                start_date=start_d,
                end_date=end_d,
                capacity_points=committed + 2,
                committed_points=committed,
                started_at=now - timedelta(days=days_ago + 13),
                completed_at=now - timedelta(days=days_ago),
            )
            session.add(sp)
            await session.flush()
            session.add(
                SprintReportSnapshot(
                    sprint_id=sp.id,
                    project_id=core.id,
                    snapshot_date=end_d,
                    total_points=committed,
                    completed_points=completed,
                    scope_added_points=added,
                    scope_removed_points=removed,
                    metrics_json={"rolled_over_tickets": rolled},
                )
            )
            created += 1

    # 2. Seed daily burndown points for CORE's ACTIVE sprint if none exist yet
    active_sprint = await session.scalar(
        select(Sprint).where(Sprint.project_id == core.id, Sprint.status == "ACTIVE").limit(1)
    )
    if active_sprint is not None:
        existing_pts = (
            await session.scalar(
                select(func.count(DailyBurndownPoint.id)).where(
                    DailyBurndownPoint.sprint_id == active_sprint.id
                )
            )
            or 0
        )
        if existing_pts == 0:
            base_pts = max(active_sprint.committed_points, 16)
            curve = [
                (today - timedelta(days=3), base_pts, 0),
                (today - timedelta(days=2), max(0, base_pts - 3), 3),
                (today - timedelta(days=1), max(0, base_pts - 6), 6),
                (today, max(0, base_pts - 8), 8),
            ]
            for pt_date, remaining, completed in curve:
                session.add(
                    DailyBurndownPoint(
                        sprint_id=active_sprint.id,
                        project_id=core.id,
                        point_date=pt_date,
                        total_points=base_pts,
                        remaining_points=remaining,
                        completed_points=completed,
                        total_tickets=6,
                        remaining_tickets=max(1, round((remaining / max(base_pts, 1)) * 6)),
                        scope_added_points=2 if pt_date == today - timedelta(days=1) else 0,
                        scope_removed_points=0,
                    )
                )
                created += 1

    await session.flush()
    return created
