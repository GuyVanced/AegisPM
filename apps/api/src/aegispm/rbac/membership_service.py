"""Project membership management service enforcing last PROJECT_ADMIN invariant (REQ-023)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.identity.models import User
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.schemas import ProjectContext
from aegispm.shared.errors import AegisError

ProjectRoleLiteral = Literal["PROJECT_ADMIN", "PROJECT_LEAD", "QA_REVIEWER", "CONTRIBUTOR", "VIEWER"]


class MemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    display_name: str
    user_status: str
    role: str
    created_at: datetime


class MemberAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    role: ProjectRoleLiteral = "CONTRIBUTOR"


class MemberRoleUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: ProjectRoleLiteral


async def list_members(session: AsyncSession, project_id: uuid.UUID) -> list[MemberRead]:
    rows = await session.execute(
        select(ProjectMembership, User)
        .join(User, User.id == ProjectMembership.user_id)
        .where(ProjectMembership.project_id == project_id)
        .order_by(ProjectMembership.created_at.asc())
    )
    return [
        MemberRead(
            id=m.id,
            project_id=m.project_id,
            user_id=m.user_id,
            email=u.email,
            display_name=u.display_name,
            user_status=u.status,
            role=m.role,
            created_at=m.created_at,
        )
        for m, u in rows.all()
    ]


async def _count_active_project_admins(session: AsyncSession, project_id: uuid.UUID) -> int:
    cnt = await session.scalar(
        select(func.count())
        .select_from(ProjectMembership)
        .join(User, User.id == ProjectMembership.user_id)
        .where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.role == "PROJECT_ADMIN",
            User.status == "ACTIVE",
        )
    )
    return int(cnt or 0)


async def add_or_update_member(
    session: AsyncSession,
    *,
    project: ProjectContext,
    target_user_id: uuid.UUID,
    role: str,
    actor_id: uuid.UUID,
    override_flag: bool,
    actor_ip: str | None,
    request_id: str | None,
) -> MemberRead:
    target_user = await session.scalar(
        select(User).where(User.id == target_user_id, User.org_id == project.org_id)
    )
    if target_user is None:
        raise AegisError(
            status=404, title="User not found", detail="User does not exist.", error_code="USER_NOT_FOUND"
        )

    existing = await session.scalar(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project.id,
            ProjectMembership.user_id == target_user_id,
        )
    )
    before_role = existing.role if existing is not None else None
    if existing is not None:
        if (
            existing.role == "PROJECT_ADMIN"
            and role != "PROJECT_ADMIN"
            and await _count_active_project_admins(session, project.id) <= 1
        ):
            raise AegisError(
                status=409,
                title="Cannot demote last Project Admin",
                detail="A project must retain at least one active PROJECT_ADMIN.",
                error_code="LAST_PROJECT_ADMIN",
            )
        existing.role = role
        existing.updated_by = actor_id
        membership = existing
    else:
        membership = ProjectMembership(
            project_id=project.id,
            user_id=target_user_id,
            role=role,
            updated_by=actor_id,
        )
        session.add(membership)
        await session.flush()

    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor_id,
        actor_ip=actor_ip,
        request_id=request_id,
        override_flag=override_flag,
        action="membership.updated" if before_role else "membership.added",
        resource_type="project_membership",
        resource_id=str(membership.id),
        before_json={"target_user_id": str(target_user_id), "role": before_role},
        after_json={"target_user_id": str(target_user_id), "role": role},
    )
    await session.commit()
    await session.refresh(membership)
    return MemberRead(
        id=membership.id,
        project_id=membership.project_id,
        user_id=membership.user_id,
        email=target_user.email,
        display_name=target_user.display_name,
        user_status=target_user.status,
        role=membership.role,
        created_at=membership.created_at,
    )


async def remove_member(
    session: AsyncSession,
    *,
    project: ProjectContext,
    target_user_id: uuid.UUID,
    actor_id: uuid.UUID,
    override_flag: bool,
    actor_ip: str | None,
    request_id: str | None,
) -> None:
    existing = await session.scalar(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project.id,
            ProjectMembership.user_id == target_user_id,
        )
    )
    if existing is None:
        raise AegisError(
            status=404,
            title="Membership not found",
            detail="User is not a member of this project.",
            error_code="MEMBERSHIP_NOT_FOUND",
        )
    if existing.role == "PROJECT_ADMIN" and await _count_active_project_admins(session, project.id) <= 1:
        raise AegisError(
            status=409,
            title="Cannot remove last Project Admin",
            detail="A project must retain at least one active PROJECT_ADMIN.",
            error_code="LAST_PROJECT_ADMIN",
        )

    before_role = existing.role
    membership_id = existing.id
    await session.delete(existing)
    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor_id,
        actor_ip=actor_ip,
        request_id=request_id,
        override_flag=override_flag,
        action="membership.removed",
        resource_type="project_membership",
        resource_id=str(membership_id),
        before_json={"target_user_id": str(target_user_id), "role": before_role},
        after_json=None,
    )
    await session.commit()
