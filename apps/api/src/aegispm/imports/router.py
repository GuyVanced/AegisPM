"""FastAPI routes for CSV / Jira CSV / Trello JSON backlog imports."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.imports.schemas import ImportDryRunResponse, ImportExecuteResponse, ImportRequest
from aegispm.imports.service import dry_run_import, execute_import
from aegispm.projects.models import Project
from aegispm.projects.service import get_membership_role, get_project_by_key, to_project_context
from aegispm.rbac.dependencies import require_project_policy
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session

router = APIRouter(prefix="/api/v1", tags=["imports"])


async def _authorize_import_project(
    session: AsyncSession,
    actor: Actor,
    key: str,
) -> Project:
    project = await get_project_by_key(session, actor.org_id, key)
    if project is None:
        authorize_project(actor, "import:execute", None, None)
        raise AssertionError("unreachable")
    role = await get_membership_role(session, project.id, actor.user_id)
    authorize_project(actor, "import:execute", to_project_context(project), role)
    return project


@router.post("/projects/{key}/imports/dry-run", response_model=ImportDryRunResponse)
async def dry_run_import_endpoint(
    key: str,
    payload: ImportRequest,
    actor: Annotated[Actor, Depends(require_project_policy("import:execute"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ImportDryRunResponse:
    project = await _authorize_import_project(session, actor, key)
    return await dry_run_import(session, project=project, payload=payload)


@router.post("/projects/{key}/imports/execute", response_model=ImportExecuteResponse, status_code=201)
async def execute_import_endpoint(
    key: str,
    payload: ImportRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("import:execute"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ImportExecuteResponse:
    project = await _authorize_import_project(session, actor, key)
    ip = request.client.host if request.client else None
    req_id = getattr(request.state, "request_id", None)
    return await execute_import(
        session,
        project=project,
        actor=actor,
        payload=payload,
        actor_ip=ip,
        request_id=req_id,
    )
