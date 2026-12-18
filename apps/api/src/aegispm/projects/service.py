"""Projects domain service: template loading, project creation, settings, archival, labels."""

from __future__ import annotations

import json
import pathlib
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.projects.models import Label, Project
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.schemas import ProjectContext
from aegispm.shared.errors import AegisError
from aegispm.workflows.service import instantiate_workflow_for_project

_TEMPLATES_DIR = pathlib.Path(__file__).resolve().parent / "templates"
_TEMPLATE_FILES = {
    "SOFTWARE_SCRUM": "software_scrum.json",
    "SOFTWARE_KANBAN": "software_kanban.json",
    "DESIGN_REVIEW": "design_review.json",
    "GENERAL_OPS": "general_ops.json",
}


@lru_cache(maxsize=8)
def load_template(template_type: str) -> dict[str, Any]:
    fname = _TEMPLATE_FILES.get(template_type)
    if fname is None:
        raise AegisError(
            status=422,
            title="Unknown template",
            detail=f"Unsupported project template: {template_type}",
            error_code="INVALID_TEMPLATE",
        )
    raw = (_TEMPLATES_DIR / fname).read_text(encoding="utf-8")
    data: dict[str, Any] = json.loads(raw)
    return data


def to_project_context(project: Project) -> ProjectContext:
    return ProjectContext(
        id=project.id,
        org_id=project.org_id,
        key=project.key,
        status=project.status,
        sprints_enabled=project.sprints_enabled,
        qa_gate_enabled=project.qa_gate_enabled,
        auditor_visible=project.auditor_visible,
    )


async def get_project_by_key(session: AsyncSession, org_id: uuid.UUID, key: str) -> Project | None:
    return await session.scalar(select(Project).where(Project.org_id == org_id, Project.key == key.upper()))


async def get_membership_role(session: AsyncSession, project_id: uuid.UUID, user_id: uuid.UUID) -> str | None:
    return await session.scalar(
        select(ProjectMembership.role).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == user_id,
        )
    )


async def create_project(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    creator_id: uuid.UUID,
    key: str,
    name: str,
    description: str | None,
    template_type: str,
    auditor_visible: bool = False,
    is_demo: bool = False,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> Project:
    norm_key = key.strip().upper()
    existing = await get_project_by_key(session, org_id, norm_key)
    if existing is not None:
        raise AegisError(
            status=409,
            title="Project key already exists",
            detail=f"A project with key {norm_key} already exists.",
            error_code="PROJECT_KEY_EXISTS",
        )

    tpl = load_template(template_type)
    proj = Project(
        org_id=org_id,
        key=norm_key,
        name=name.strip(),
        description=description,
        template_type=template_type,
        visibility="PRIVATE",
        status="ACTIVE",
        sprints_enabled=bool(tpl.get("sprints_enabled", False)),
        qa_gate_enabled=bool(tpl.get("qa_gate_enabled", False)),
        auditor_visible=auditor_visible,
        is_demo=is_demo,
        lead_user_id=creator_id,
    )
    session.add(proj)
    await session.flush()

    await instantiate_workflow_for_project(session, project_id=proj.id, template_data=tpl)
    session.add(
        ProjectMembership(
            project_id=proj.id,
            user_id=creator_id,
            role="PROJECT_ADMIN",
            updated_by=creator_id,
        )
    )
    await record_audit_event(
        session,
        org_id=org_id,
        project_id=proj.id,
        actor_id=creator_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="project.created",
        resource_type="project",
        resource_id=str(proj.id),
        after_json={"key": norm_key, "template_type": template_type},
    )
    await session.flush()
    return proj


async def count_project_members(session: AsyncSession, project_id: uuid.UUID) -> int:
    cnt = await session.scalar(
        select(func.count()).select_from(ProjectMembership).where(ProjectMembership.project_id == project_id)
    )
    return int(cnt or 0)


async def list_project_labels(session: AsyncSession, project_id: uuid.UUID) -> list[Label]:
    return list(
        (
            await session.scalars(select(Label).where(Label.project_id == project_id).order_by(Label.name))
        ).all()
    )


async def archive_project(
    session: AsyncSession,
    *,
    project: Project,
    actor_id: uuid.UUID,
    actor_ip: str | None,
    request_id: str | None,
) -> Project:
    if project.status == "ARCHIVED":
        return project
    project.status = "ARCHIVED"
    project.archived_at = datetime.now(UTC)
    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="project.archived",
        resource_type="project",
        resource_id=str(project.id),
        before_json={"status": "ACTIVE"},
        after_json={"status": "ARCHIVED"},
    )
    await session.commit()
    await session.refresh(project)
    return project


async def unarchive_project(
    session: AsyncSession,
    *,
    project: Project,
    actor_id: uuid.UUID,
    override_flag: bool,
    actor_ip: str | None,
    request_id: str | None,
) -> Project:
    if project.status == "ACTIVE":
        return project
    project.status = "ACTIVE"
    project.archived_at = None
    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor_id,
        actor_ip=actor_ip,
        request_id=request_id,
        override_flag=override_flag,
        action="project.unarchived",
        resource_type="project",
        resource_id=str(project.id),
        before_json={"status": "ARCHIVED"},
        after_json={"status": "ACTIVE"},
    )
    await session.commit()
    await session.refresh(project)
    return project
