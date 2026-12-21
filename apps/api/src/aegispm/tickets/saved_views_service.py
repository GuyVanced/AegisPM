"""Project Saved Views domain service (personal & project-shared URL filter views)."""

from __future__ import annotations

import uuid

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.projects.models import Project
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError
from aegispm.tickets.models import SavedView
from aegispm.tickets.search_schemas import (
    SavedViewCreateRequest,
    SavedViewListResponse,
    SavedViewRead,
)

_PROJECT_VIEW_ROLES = frozenset({"PROJECT_ADMIN", "PROJECT_LEAD"})


def _to_saved_view_read(view: SavedView) -> SavedViewRead:
    return SavedViewRead(
        id=view.id,
        project_id=view.project_id,
        owner_user_id=view.owner_user_id,
        name=view.name,
        scope=view.scope,
        query_params=dict(view.query_params_json),
        created_at=view.created_at,
        updated_at=view.updated_at,
    )


async def list_saved_views(session: AsyncSession, *, project: Project, actor: Actor) -> SavedViewListResponse:
    rows = list(
        (
            await session.scalars(
                select(SavedView)
                .where(
                    SavedView.project_id == project.id,
                    or_(
                        SavedView.scope == "PROJECT",
                        and_(SavedView.scope == "PERSONAL", SavedView.owner_user_id == actor.user_id),
                    ),
                )
                .order_by(SavedView.scope.asc(), SavedView.name.asc(), SavedView.created_at.asc())
            )
        ).all()
    )
    items = [_to_saved_view_read(v) for v in rows]
    return SavedViewListResponse(items=items, total_count=len(items))


async def create_saved_view(
    session: AsyncSession,
    *,
    project: Project,
    role: str | None,
    actor: Actor,
    payload: SavedViewCreateRequest,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> SavedViewRead:
    if payload.scope == "PROJECT" and role not in _PROJECT_VIEW_ROLES:
        raise AegisError(
            status=403,
            title="Forbidden",
            detail="Only Project Admins or Project Leads can create project-shared saved views.",
            error_code="FORBIDDEN",
        )
    view = SavedView(
        project_id=project.id,
        owner_user_id=actor.user_id,
        name=payload.name,
        scope=payload.scope,
        query_params_json=dict(payload.query_params),
    )
    session.add(view)
    await session.flush()
    await record_audit_event(
        session,
        org_id=actor.org_id,
        action="saved_view.created",
        resource_type="saved_view",
        resource_id=str(view.id),
        actor_id=actor.user_id,
        project_id=project.id,
        actor_ip=actor_ip,
        request_id=request_id,
        after_json={"name": view.name, "scope": view.scope, "query_params": view.query_params_json},
    )
    await session.commit()
    await session.refresh(view)
    return _to_saved_view_read(view)


async def delete_saved_view(
    session: AsyncSession,
    *,
    project: Project,
    role: str | None,
    actor: Actor,
    view_id: uuid.UUID,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> None:
    view = await session.scalar(
        select(SavedView).where(SavedView.id == view_id, SavedView.project_id == project.id)
    )
    if view is None or (view.scope == "PERSONAL" and view.owner_user_id != actor.user_id):
        raise AegisError(
            status=404,
            title="Saved view not found",
            detail="The requested saved view does not exist.",
            error_code="SAVED_VIEW_NOT_FOUND",
        )
    if view.scope == "PROJECT" and view.owner_user_id != actor.user_id and role not in _PROJECT_VIEW_ROLES:
        raise AegisError(
            status=403,
            title="Forbidden",
            detail="Only the creator or a Project Admin/Lead can delete a project-shared saved view.",
            error_code="FORBIDDEN",
        )
    before = {"name": view.name, "scope": view.scope, "query_params": view.query_params_json}
    await record_audit_event(
        session,
        org_id=actor.org_id,
        action="saved_view.deleted",
        resource_type="saved_view",
        resource_id=str(view.id),
        actor_id=actor.user_id,
        project_id=project.id,
        actor_ip=actor_ip,
        request_id=request_id,
        before_json=before,
    )
    await session.delete(view)
    await session.commit()
