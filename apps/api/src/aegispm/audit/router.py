"""Audit log query and CSV/JSON export routes (REQ-017, REQ-075)."""

from __future__ import annotations

import json
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.models import AuditEvent
from aegispm.audit.schemas import AuditEventRead
from aegispm.rbac.dependencies import require_global_policy
from aegispm.rbac.schemas import Actor
from aegispm.shared.csv_sanitize import render_safe_csv
from aegispm.shared.db import get_db_session

router = APIRouter(prefix="/api/v1/admin/audit-events", tags=["audit"])


@router.get("", response_model=list[AuditEventRead])
async def list_audit_events(
    actor: Annotated[Actor, Depends(require_global_policy("audit_log:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    action: str | None = None,
    project_id: Annotated[uuid.UUID | None, Query()] = None,
    actor_id: Annotated[uuid.UUID | None, Query()] = None,
    override_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AuditEventRead]:
    stmt = select(AuditEvent).where(AuditEvent.org_id == actor.org_id)
    if action:
        stmt = stmt.where(AuditEvent.action == action)
    if project_id:
        stmt = stmt.where(AuditEvent.project_id == project_id)
    if actor_id:
        stmt = stmt.where(AuditEvent.actor_id == actor_id)
    if override_only:
        stmt = stmt.where(AuditEvent.override_flag.is_(True))
    rows = (await session.scalars(stmt.order_by(AuditEvent.created_at.desc()).limit(limit))).all()
    return [AuditEventRead.model_validate(r) for r in rows]


@router.get("/export")
async def export_audit_events(
    actor: Annotated[Actor, Depends(require_global_policy("audit_log:export"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    format: Literal["csv", "json"] = Query(default="csv"),
    limit: int = Query(default=500, ge=1, le=2000),
) -> Response:
    rows = (
        await session.scalars(
            select(AuditEvent)
            .where(AuditEvent.org_id == actor.org_id)
            .order_by(AuditEvent.created_at.desc())
            .limit(limit)
        )
    ).all()

    if format == "json":
        payload = [AuditEventRead.model_validate(r).model_dump(mode="json") for r in rows]
        return Response(
            content=json.dumps({"items": payload}, indent=2).encode("utf-8"),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="audit-events.json"'},
        )

    csv_bytes = render_safe_csv(
        [
            "id",
            "created_at",
            "actor_id",
            "project_id",
            "action",
            "resource_type",
            "resource_id",
            "override_flag",
            "after_json",
        ],
        [
            [
                r.id,
                r.created_at.isoformat(),
                r.actor_id or "",
                r.project_id or "",
                r.action,
                r.resource_type,
                r.resource_id,
                r.override_flag,
                json.dumps(r.after_json) if r.after_json else "",
            ]
            for r in rows
        ],
    )
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="audit-events.csv"'},
    )
