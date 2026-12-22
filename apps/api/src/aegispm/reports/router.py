"""Reports, Portfolio & Export FastAPI routes."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.projects.models import Project
from aegispm.projects.service import get_membership_role, get_project_by_key, to_project_context
from aegispm.rbac.dependencies import require_global_policy, require_project_policy
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor
from aegispm.reports.export_service import export_project_report, export_project_tickets
from aegispm.reports.schemas import (
    CycleTimeReportResponse,
    PortfolioResponse,
    SprintBurndownResponse,
    SprintVelocityResponse,
    WorkloadReportResponse,
)
from aegispm.reports.service import (
    get_cycle_time_report,
    get_portfolio_summary,
    get_sprint_burndown,
    get_sprint_velocity,
    get_workload_report,
)
from aegispm.shared.db import get_db_session

router = APIRouter(prefix="/api/v1", tags=["reports"])


async def _authorize_reports_project(
    session: AsyncSession,
    actor: Actor,
    key: str,
) -> Project:
    project = await get_project_by_key(session, actor.org_id, key)
    if project is None:
        authorize_project(actor, "reports:read", None, None)
        raise AssertionError("unreachable")
    role = await get_membership_role(session, project.id, actor.user_id)
    authorize_project(actor, "reports:read", to_project_context(project), role)
    return project


@router.get("/projects/{key}/reports/burndown", response_model=SprintBurndownResponse)
async def sprint_burndown_endpoint(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("reports:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    sprint_id: Annotated[uuid.UUID | None, Query()] = None,
) -> SprintBurndownResponse:
    project = await _authorize_reports_project(session, actor, key)
    resp = await get_sprint_burndown(session, project=project, sprint_id=sprint_id)
    await session.commit()
    return resp


@router.get("/projects/{key}/reports/velocity", response_model=SprintVelocityResponse)
async def sprint_velocity_endpoint(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("reports:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: int = Query(default=6, ge=1, le=24),
) -> SprintVelocityResponse:
    project = await _authorize_reports_project(session, actor, key)
    return await get_sprint_velocity(session, project=project, limit=limit)


@router.get("/projects/{key}/reports/cycle-time", response_model=CycleTimeReportResponse)
async def cycle_time_endpoint(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("reports:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    days: int = Query(default=30, ge=1, le=365),
    aging_threshold_days: int = Query(default=3, ge=1, le=90),
) -> CycleTimeReportResponse:
    project = await _authorize_reports_project(session, actor, key)
    return await get_cycle_time_report(
        session,
        project=project,
        days=days,
        aging_threshold_days=aging_threshold_days,
    )


@router.get("/projects/{key}/reports/workload", response_model=WorkloadReportResponse)
async def workload_endpoint(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("reports:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    overload_ticket_threshold: int = Query(default=5, ge=1, le=100),
    overload_points_threshold: int = Query(default=13, ge=1, le=500),
) -> WorkloadReportResponse:
    project = await _authorize_reports_project(session, actor, key)
    return await get_workload_report(
        session,
        project=project,
        overload_ticket_threshold=overload_ticket_threshold,
        overload_points_threshold=overload_points_threshold,
    )


@router.get("/projects/{key}/export/tickets")
async def export_tickets_endpoint(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("reports:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    format: Annotated[Literal["csv", "json"], Query()] = "csv",
    status: Annotated[list[str] | None, Query()] = None,
    priority: Annotated[list[str] | None, Query()] = None,
    type: Annotated[list[str] | None, Query()] = None,
    assignee_id: Annotated[uuid.UUID | None, Query()] = None,
    sprint_id: Annotated[uuid.UUID | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
) -> Response:
    project = await _authorize_reports_project(session, actor, key)
    body, media_type, filename = await export_project_tickets(
        session,
        project=project,
        actor_id=actor.user_id,
        fmt=format,
        statuses=status,
        priorities=priority,
        types=type,
        assignee_id=assignee_id,
        sprint_id=sprint_id,
        q=q,
    )
    return Response(
        content=body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/projects/{key}/reports/export")
async def export_report_endpoint(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("reports:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    report: Annotated[Literal["burndown", "velocity", "cycle-time", "workload"], Query()],
    format: Annotated[Literal["csv", "json"], Query()] = "csv",
    sprint_id: Annotated[uuid.UUID | None, Query()] = None,
) -> Response:
    project = await _authorize_reports_project(session, actor, key)
    body, media_type, filename = await export_project_report(
        session,
        project=project,
        report=report,
        fmt=format,
        sprint_id=sprint_id,
    )
    return Response(
        content=body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/portfolio", response_model=PortfolioResponse)
async def portfolio_endpoint(
    actor: Annotated[Actor, Depends(require_global_policy("projects:list_mine"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PortfolioResponse:
    return await get_portfolio_summary(session, actor=actor)
