"""Org-level Portfolio roll-up service strictly filtered by centralized PDP."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.notifications.models import ProjectSlackBinding
from aegispm.projects.models import Project
from aegispm.projects.service import to_project_context
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor
from aegispm.reports.schemas import PortfolioProjectSummary, PortfolioResponse
from aegispm.shared.errors import AegisError
from aegispm.sprints.models import Sprint
from aegispm.tickets.models import Ticket

CLOSED_STATUSES = {"DONE", "CANCELLED"}


async def get_portfolio_summary(session: AsyncSession, *, actor: Actor) -> PortfolioResponse:
    """Return cross-project portfolio metrics strictly filtered via centralized PDP."""
    projects = (
        await session.scalars(
            select(Project)
            .where(Project.org_id == actor.org_id, Project.status == "ACTIVE")
            .order_by(Project.key.asc())
        )
    ).all()
    memberships = (
        await session.scalars(
            select(ProjectMembership).where(ProjectMembership.user_id == actor.user_id)
        )
    ).all()
    role_by_project = {m.project_id: m.role for m in memberships}

    authorized_projects: list[Project] = []
    for proj in projects:
        role = role_by_project.get(proj.id)
        try:
            authorize_project(actor, "reports:read", to_project_context(proj), role)
        except AegisError:
            continue
        authorized_projects.append(proj)

    if not authorized_projects:
        return PortfolioResponse(
            projects=[],
            total_projects=0,
            total_active_tickets=0,
            total_blocked_tickets=0,
            total_overdue_tickets=0,
        )

    proj_ids = [p.id for p in authorized_projects]
    all_tickets = (
        await session.scalars(
            select(Ticket).where(Ticket.project_id.in_(proj_ids), Ticket.deleted_at.is_(None))
        )
    ).all()
    active_sprints = (
        await session.scalars(
            select(Sprint).where(Sprint.project_id.in_(proj_ids), Sprint.status == "ACTIVE")
        )
    ).all()
    bindings = (
        await session.scalars(
            select(ProjectSlackBinding).where(
                ProjectSlackBinding.project_id.in_(proj_ids),
                ProjectSlackBinding.status != "DISABLED",
            )
        )
    ).all()

    tickets_by_proj: dict[uuid.UUID, list[Ticket]] = defaultdict(list)
    for t in all_tickets:
        tickets_by_proj[t.project_id].append(t)
    sprint_by_proj = {s.project_id: s for s in active_sprints}
    binding_by_proj = {b.project_id: b.status for b in bindings}
    today = datetime.now(UTC).date()

    summaries: list[PortfolioProjectSummary] = []
    for proj in authorized_projects:
        p_tickets = tickets_by_proj.get(proj.id, [])
        todo_c = sum(1 for t in p_tickets if t.status_key in {"TODO", "BACKLOG", "BRIEF", "TRIAGE"})
        in_prog_c = sum(1 for t in p_tickets if t.status_key in {"IN_PROGRESS", "DESIGNING", "WORKING"})
        blocked_c = sum(1 for t in p_tickets if t.status_key == "BLOCKED")
        review_c = sum(1 for t in p_tickets if t.status_key in {"IN_REVIEW", "DESIGN_REVIEW", "QA"})
        done_c = sum(1 for t in p_tickets if t.status_key == "DONE")
        active_c = sum(1 for t in p_tickets if t.status_key not in CLOSED_STATUSES)
        overdue_c = sum(
            1
            for t in p_tickets
            if t.due_date is not None and t.due_date < today and t.status_key not in CLOSED_STATUSES
        )

        act_sprint = sprint_by_proj.get(proj.id)
        sprint_progress: float | None = None
        if act_sprint is not None:
            sp_tickets = [t for t in p_tickets if t.sprint_id == act_sprint.id]
            if sp_tickets:
                sp_done = sum(1 for t in sp_tickets if t.status_key == "DONE")
                sprint_progress = round((sp_done / len(sp_tickets)) * 100.0, 1)
            else:
                sprint_progress = 0.0

        summaries.append(
            PortfolioProjectSummary(
                project_id=proj.id,
                project_key=proj.key,
                project_name=proj.name,
                template_type=proj.template_type,
                sprints_enabled=proj.sprints_enabled,
                total_active_tickets=active_c,
                todo_count=todo_c,
                in_progress_count=in_prog_c,
                blocked_count=blocked_c,
                in_review_count=review_c,
                done_count=done_c,
                overdue_count=overdue_c,
                active_sprint_name=act_sprint.name if act_sprint else None,
                active_sprint_progress_pct=sprint_progress,
                slack_status=binding_by_proj.get(proj.id, "UNBOUND"),
            )
        )

    return PortfolioResponse(
        projects=summaries,
        total_projects=len(summaries),
        total_active_tickets=sum(s.total_active_tickets for s in summaries),
        total_blocked_tickets=sum(s.blocked_count for s in summaries),
        total_overdue_tickets=sum(s.overdue_count for s in summaries),
    )
