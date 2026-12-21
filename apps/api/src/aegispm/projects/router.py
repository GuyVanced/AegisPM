"""Projects API routes (CRUD, overview, settings, labels, archive/unarchive, admin registry)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.projects.events import stream_project_events
from aegispm.projects.models import Label, Project
from aegispm.projects.schemas import (
    LabelCreateRequest,
    LabelRead,
    ProjectCreateRequest,
    ProjectOverviewResponse,
    ProjectRead,
    ProjectSettingsUpdate,
    WorkflowStatusRead,
)
from aegispm.projects.service import (
    archive_project,
    count_project_members,
    create_project,
    get_membership_role,
    get_project_by_key,
    list_project_labels,
    to_project_context,
    unarchive_project,
)
from aegispm.rbac.dependencies import require_global_policy, require_project_policy
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.pdp import authorize_project, compute_project_permissions
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session
from aegispm.shared.errors import AegisError
from aegispm.workflows.service import get_workflow_statuses

router = APIRouter(prefix="/api/v1", tags=["projects"])


async def _load_and_authorize(
    session: AsyncSession,
    actor: Actor,
    key: str,
    action: str,
    *,
    override: bool = False,
) -> tuple[Project, str | None, bool]:
    project = await get_project_by_key(session, actor.org_id, key)
    if project is None:
        authorize_project(actor, action, None, None, override=override)
        raise AssertionError("unreachable")
    role = await get_membership_role(session, project.id, actor.user_id)
    used_override = authorize_project(actor, action, to_project_context(project), role, override=override)
    return project, role, used_override


@router.get("/projects", response_model=list[ProjectRead])
async def list_my_projects(
    actor: Annotated[Actor, Depends(require_global_policy("projects:list_mine"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    include_archived: bool = Query(default=False),
) -> list[ProjectRead]:
    stmt = (
        select(Project)
        .join(ProjectMembership, ProjectMembership.project_id == Project.id)
        .where(Project.org_id == actor.org_id, ProjectMembership.user_id == actor.user_id)
        .order_by(Project.key.asc())
    )
    if not include_archived:
        stmt = stmt.where(Project.status == "ACTIVE")
    rows = (await session.scalars(stmt)).all()
    return [ProjectRead.model_validate(p) for p in rows]


@router.get("/admin/projects", response_model=list[ProjectRead])
async def list_admin_project_registry(
    actor: Annotated[Actor, Depends(require_global_policy("projects:list_all_registry"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[ProjectRead]:
    stmt = select(Project).where(Project.org_id == actor.org_id).order_by(Project.created_at.desc())
    if actor.global_role == "ORG_AUDITOR":
        stmt = stmt.where(Project.auditor_visible.is_(True))
    rows = (await session.scalars(stmt)).all()
    return [ProjectRead.model_validate(p) for p in rows]


@router.post("/projects", response_model=ProjectRead, status_code=201)
async def create_project_route(
    payload: ProjectCreateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_global_policy("projects:create"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProjectRead:
    proj = await create_project(
        session,
        org_id=actor.org_id,
        creator_id=actor.user_id,
        key=payload.key,
        name=payload.name,
        description=payload.description,
        template_type=payload.template_type,
        auditor_visible=payload.auditor_visible,
        is_demo=payload.is_demo,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )
    await session.commit()
    await session.refresh(proj)
    return ProjectRead.model_validate(proj)


@router.get("/projects/{key}", response_model=ProjectRead)
async def get_project_route(
    key: str,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("project:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    override: bool = Query(default=False),
) -> ProjectRead:
    proj, _role, used_override = await _load_and_authorize(
        session, actor, key, "project:read", override=override
    )
    if used_override:
        await record_audit_event(
            session,
            org_id=actor.org_id,
            project_id=proj.id,
            actor_id=actor.user_id,
            actor_ip=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            override_flag=True,
            action="project.override_read",
            resource_type="project",
            resource_id=str(proj.id),
        )
        await session.commit()
    return ProjectRead.model_validate(proj)


@router.get("/projects/{key}/overview", response_model=ProjectOverviewResponse)
async def get_project_overview(
    key: str,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("project:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    override: bool = Query(default=False),
) -> ProjectOverviewResponse:
    proj, role, used_override = await _load_and_authorize(
        session, actor, key, "project:read", override=override
    )
    if used_override:
        await record_audit_event(
            session,
            org_id=actor.org_id,
            project_id=proj.id,
            actor_id=actor.user_id,
            actor_ip=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            override_flag=True,
            action="project.override_overview",
            resource_type="project",
            resource_id=str(proj.id),
        )
        await session.commit()
    statuses = await get_workflow_statuses(session, proj.id)
    member_cnt = await count_project_members(session, proj.id)
    labels = await list_project_labels(session, proj.id)
    perms = compute_project_permissions(actor, to_project_context(proj), role).to_dict()
    return ProjectOverviewResponse(
        project=ProjectRead.model_validate(proj),
        permissions=perms,
        statuses=[WorkflowStatusRead.model_validate(s) for s in statuses],
        member_count=member_cnt,
        labels=[LabelRead.model_validate(lb) for lb in labels],
        my_role=role,
    )


@router.patch("/projects/{key}/settings", response_model=ProjectRead)
async def update_project_settings(
    key: str,
    payload: ProjectSettingsUpdate,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("project:update_settings"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProjectRead:
    proj, _role, _ov = await _load_and_authorize(session, actor, key, "project:update_settings")
    before = {
        "name": proj.name,
        "sprints_enabled": proj.sprints_enabled,
        "qa_gate_enabled": proj.qa_gate_enabled,
        "auditor_visible": proj.auditor_visible,
    }
    if payload.name is not None:
        proj.name = payload.name.strip()
    if payload.description is not None:
        proj.description = payload.description
    if payload.sprints_enabled is not None:
        proj.sprints_enabled = payload.sprints_enabled
    if payload.qa_gate_enabled is not None:
        proj.qa_gate_enabled = payload.qa_gate_enabled
    if payload.auditor_visible is not None:
        proj.auditor_visible = payload.auditor_visible
    if payload.default_assignee_id is not None:
        proj.default_assignee_id = payload.default_assignee_id

    await record_audit_event(
        session,
        org_id=actor.org_id,
        project_id=proj.id,
        actor_id=actor.user_id,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        action="project.settings_updated",
        resource_type="project",
        resource_id=str(proj.id),
        before_json=before,
        after_json={
            "name": proj.name,
            "sprints_enabled": proj.sprints_enabled,
            "qa_gate_enabled": proj.qa_gate_enabled,
            "auditor_visible": proj.auditor_visible,
        },
    )
    await session.commit()
    await session.refresh(proj)
    return ProjectRead.model_validate(proj)


@router.post("/projects/{key}/archive", response_model=ProjectRead)
async def archive_project_route(
    key: str,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("project:archive"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProjectRead:
    proj, _role, _ov = await _load_and_authorize(session, actor, key, "project:archive")
    updated = await archive_project(
        session,
        project=proj,
        actor_id=actor.user_id,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )
    return ProjectRead.model_validate(updated)


@router.post("/projects/{key}/unarchive", response_model=ProjectRead)
async def unarchive_project_route(
    key: str,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("project:unarchive"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProjectRead:
    proj, _role, used_override = await _load_and_authorize(session, actor, key, "project:unarchive")
    updated = await unarchive_project(
        session,
        project=proj,
        actor_id=actor.user_id,
        override_flag=used_override,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )
    return ProjectRead.model_validate(updated)


@router.delete("/projects/{key}", status_code=204)
async def delete_project_forbidden(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("project:delete"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    proj = await get_project_by_key(session, actor.org_id, key)
    if proj is None:
        raise AegisError(
            status=404,
            title="Project not found",
            detail="The requested project does not exist or you do not have access.",
            error_code="PROJECT_NOT_FOUND",
        )
    role = await get_membership_role(session, proj.id, actor.user_id)
    if role is None:
        raise AegisError(
            status=404,
            title="Project not found",
            detail="The requested project does not exist or you do not have access.",
            error_code="PROJECT_NOT_FOUND",
        )
    raise AegisError(
        status=409,
        title="Project deletion disabled",
        detail="Projects cannot be deleted via API/UI. Use Archive Project instead (REQ-030).",
        error_code="PROJECT_DELETE_FORBIDDEN_USE_ARCHIVE",
    )


@router.get("/projects/{key}/labels", response_model=list[LabelRead])
async def get_labels_route(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("project:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[LabelRead]:
    proj, _role, _ov = await _load_and_authorize(session, actor, key, "project:read")
    return [LabelRead.model_validate(lb) for lb in await list_project_labels(session, proj.id)]


@router.post("/projects/{key}/labels", response_model=LabelRead, status_code=201)
async def create_label_route(
    key: str,
    payload: LabelCreateRequest,
    actor: Annotated[Actor, Depends(require_project_policy("project:manage_labels"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> LabelRead:
    proj, _role, _ov = await _load_and_authorize(session, actor, key, "project:manage_labels")
    existing = await session.scalar(
        select(Label).where(Label.project_id == proj.id, Label.name == payload.name.strip())
    )
    if existing is not None:
        raise AegisError(
            status=409,
            title="Label exists",
            detail="Label already exists in project.",
            error_code="LABEL_EXISTS",
        )
    lb = Label(project_id=proj.id, name=payload.name.strip(), color_token=payload.color_token)
    session.add(lb)
    await session.commit()
    await session.refresh(lb)
    return LabelRead.model_validate(lb)


@router.delete("/projects/{key}/labels/{label_id}", status_code=204)
async def delete_label_route(
    key: str,
    label_id: uuid.UUID,
    actor: Annotated[Actor, Depends(require_project_policy("project:manage_labels"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    proj, _role, _ov = await _load_and_authorize(session, actor, key, "project:manage_labels")
    lb = await session.scalar(select(Label).where(Label.id == label_id, Label.project_id == proj.id))
    if lb is None:
        raise AegisError(
            status=404, title="Label not found", detail="Label not found.", error_code="NOT_FOUND"
        )
    await session.delete(lb)
    await session.commit()


@router.get("/projects/{key}/events/stream")
async def stream_project_events_route(
    key: str,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("project:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    override: bool = Query(default=False),
    max_events: Annotated[int | None, Query(ge=0, le=100)] = None,
) -> StreamingResponse:
    proj, _role, used_override = await _load_and_authorize(
        session, actor, key, "project:read", override=override
    )
    if used_override:
        await record_audit_event(
            session,
            org_id=actor.org_id,
            project_id=proj.id,
            actor_id=actor.user_id,
            actor_ip=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            override_flag=True,
            action="project.override_events_stream",
            resource_type="project",
            resource_id=str(proj.id),
        )
        await session.commit()
    return StreamingResponse(
        stream_project_events(
            actor=actor,
            project_id=proj.id,
            project_key=proj.key,
            override=used_override,
            is_disconnected=request.is_disconnected,
            max_events=max_events,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
