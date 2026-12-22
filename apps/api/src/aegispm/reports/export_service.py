"""Sanitized CSV (UTF-8 BOM + formula-injection defense) and JSON export service."""

from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.identity.models import User
from aegispm.projects.models import Project
from aegispm.reports.service import (
    get_cycle_time_report,
    get_sprint_burndown,
    get_sprint_velocity,
    get_workload_report,
)
from aegispm.tickets.service import list_project_tickets

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection per REQ-075 & 11-security.md."""
    if value is None:
        return ""
    text = str(value)
    stripped = text.lstrip(" ")
    if text.startswith(_FORMULA_PREFIXES) or stripped.startswith(("=", "+", "-", "@")):
        return f"'{text}"
    return text


def render_csv(headers: list[str], rows: list[list[Any]]) -> bytes:
    """Render RFC 4180 CSV encoded as UTF-8 with BOM and sanitized cells."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow([sanitize_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


async def export_project_tickets(
    session: AsyncSession,
    *,
    project: Project,
    actor_id: UUIDLike,
    fmt: Literal["csv", "json"],
    statuses: list[str] | None = None,
    priorities: list[str] | None = None,
    types: list[str] | None = None,
    assignee_id: uuid.UUID | None = None,
    sprint_id: uuid.UUID | None = None,
    q: str | None = None,
) -> tuple[bytes, str, str]:
    page = await list_project_tickets(
        session,
        project=project,
        actor_id=actor_id,
        statuses=statuses,
        priorities=priorities,
        types=types,
        assignee_id=assignee_id,
        sprint_id=sprint_id,
        q=q,
        sort="rank",
        order="asc",
        limit=100,
    )
    all_items = list(page.items)
    cursor = page.next_cursor
    while cursor and len(all_items) < 5000:
        nxt = await list_project_tickets(
            session,
            project=project,
            actor_id=actor_id,
            statuses=statuses,
            priorities=priorities,
            types=types,
            assignee_id=assignee_id,
            sprint_id=sprint_id,
            q=q,
            sort="rank",
            order="asc",
            cursor=cursor,
            limit=100,
        )
        all_items.extend(nxt.items)
        cursor = nxt.next_cursor

    stamp = datetime.now(UTC).strftime("%Y%m%d")
    if fmt == "json":
        payload = {
            "exported_at": datetime.now(UTC).isoformat(),
            "project_key": project.key,
            "count": len(all_items),
            "tickets": [item.model_dump(mode="json") for item in all_items],
        }
        return (
            json.dumps(payload, indent=2).encode("utf-8"),
            "application/json",
            f"{project.key.lower()}-tickets-{stamp}.json",
        )

    headers = [
        "Key",
        "Type",
        "Title",
        "Status",
        "Priority",
        "Assignee",
        "Story Points",
        "Due Date",
        "Labels",
        "Blocker Reason",
        "Created At",
    ]
    assignee_ids = {t.assignee_id for t in all_items if t.assignee_id is not None}
    assignee_map: dict[uuid.UUID, str] = {}
    if assignee_ids:
        user_rows = (
            await session.execute(select(User.id, User.display_name).where(User.id.in_(assignee_ids)))
        ).all()
        assignee_map = {uid: name for uid, name in user_rows}

    rows: list[list[Any]] = []
    for t in all_items:
        rows.append(
            [
                t.key,
                t.type,
                t.title,
                t.status_key,
                t.priority,
                assignee_map.get(t.assignee_id, "") if t.assignee_id else "",
                t.story_points if t.story_points is not None else "",
                t.due_date.isoformat() if t.due_date else "",
                ", ".join(lbl.name for lbl in t.labels),
                t.blocker_reason or "",
                t.created_at.isoformat(),
            ]
        )
    return (
        render_csv(headers, rows),
        "text/csv; charset=utf-8",
        f"{project.key.lower()}-tickets-{stamp}.csv",
    )


async def export_project_report(
    session: AsyncSession,
    *,
    project: Project,
    report: Literal["burndown", "velocity", "cycle-time", "workload"],
    fmt: Literal["csv", "json"],
    sprint_id: uuid.UUID | None = None,
) -> tuple[bytes, str, str]:
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    if report == "burndown":
        data_b = await get_sprint_burndown(session, project=project, sprint_id=sprint_id)
        if fmt == "json":
            return (
                json.dumps(data_b.model_dump(mode="json"), indent=2).encode("utf-8"),
                "application/json",
                f"{project.key.lower()}-burndown-{stamp}.json",
            )
        headers = [
            "Date",
            "Ideal Points",
            "Remaining Points",
            "Completed Points",
            "Total Points",
            "Remaining Tickets",
            "Scope Added Points",
            "Scope Removed Points",
        ]
        rows = [
            [
                p.point_date.isoformat(),
                p.ideal_points,
                p.remaining_points,
                p.completed_points,
                p.total_points,
                p.remaining_tickets,
                p.scope_added_points,
                p.scope_removed_points,
            ]
            for p in data_b.points
        ]
        return (
            render_csv(headers, rows),
            "text/csv; charset=utf-8",
            f"{project.key.lower()}-burndown-{stamp}.csv",
        )

    if report == "velocity":
        data_v = await get_sprint_velocity(session, project=project)
        if fmt == "json":
            return (
                json.dumps(data_v.model_dump(mode="json"), indent=2).encode("utf-8"),
                "application/json",
                f"{project.key.lower()}-velocity-{stamp}.json",
            )
        headers = [
            "Sprint",
            "Snapshot Date",
            "Committed Points",
            "Completed Points",
            "Scope Added",
            "Scope Removed",
            "Rolled Over Tickets",
        ]
        rows = [
            [
                s.sprint_name,
                s.snapshot_date.isoformat(),
                s.committed_points,
                s.completed_points,
                s.scope_added_points,
                s.scope_removed_points,
                s.rollover_count,
            ]
            for s in data_v.sprints
        ]
        return (
            render_csv(headers, rows),
            "text/csv; charset=utf-8",
            f"{project.key.lower()}-velocity-{stamp}.csv",
        )

    if report == "cycle-time":
        data_c = await get_cycle_time_report(session, project=project)
        if fmt == "json":
            return (
                json.dumps(data_c.model_dump(mode="json"), indent=2).encode("utf-8"),
                "application/json",
                f"{project.key.lower()}-cycle-time-{stamp}.json",
            )
        headers = ["Key", "Title", "Status", "Priority", "Assignee", "Days In Status", "Blocked"]
        rows = [
            [
                t.key,
                t.title,
                t.status_key,
                t.priority,
                t.assignee_name or "Unassigned",
                t.days_in_status,
                "Yes" if t.is_blocked else "No",
            ]
            for t in data_c.stuck_tickets
        ]
        return (
            render_csv(headers, rows),
            "text/csv; charset=utf-8",
            f"{project.key.lower()}-cycle-time-{stamp}.csv",
        )

    data_w = await get_workload_report(session, project=project)
    if fmt == "json":
        return (
            json.dumps(data_w.model_dump(mode="json"), indent=2).encode("utf-8"),
            "application/json",
            f"{project.key.lower()}-workload-{stamp}.json",
        )
    headers = [
        "Member",
        "Email",
        "Role",
        "Active Tickets",
        "In Progress",
        "Blocked",
        "Story Points",
        "Overloaded",
    ]
    rows = [
        [
            m.display_name,
            m.email or "",
            m.role or "",
            m.active_tickets,
            m.in_progress_tickets,
            m.blocked_tickets,
            m.story_points,
            "Yes" if m.overloaded else "No",
        ]
        for m in data_w.members
    ]
    return render_csv(headers, rows), "text/csv; charset=utf-8", f"{project.key.lower()}-workload-{stamp}.csv"


UUIDLike = uuid.UUID
