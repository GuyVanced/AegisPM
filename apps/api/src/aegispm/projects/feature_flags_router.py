"""Feature flag registry routes (REQ-085)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.projects.models import FeatureFlag
from aegispm.rbac.dependencies import require_global_policy
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session
from aegispm.shared.errors import AegisError

router = APIRouter(prefix="/api/v1/admin/feature-flags", tags=["feature-flags"])


class FeatureFlagRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    description: str
    enabled_globally: bool
    enabled_project_ids_json: list[str]
    updated_at: datetime


class FeatureFlagUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled_globally: bool | None = None
    enabled_project_ids_json: list[str] | None = None
    description: str | None = None


@router.get("", response_model=list[FeatureFlagRead])
async def list_feature_flags(
    _actor: Annotated[Actor, Depends(require_global_policy("feature_flags:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[FeatureFlagRead]:
    rows = (await session.scalars(select(FeatureFlag).order_by(FeatureFlag.key.asc()))).all()
    return [FeatureFlagRead.model_validate(f) for f in rows]


@router.patch("/{flag_key}", response_model=FeatureFlagRead)
async def upsert_feature_flag(
    flag_key: str,
    payload: FeatureFlagUpdate,
    request: Request,
    actor: Annotated[Actor, Depends(require_global_policy("feature_flags:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> FeatureFlagRead:
    if not flag_key or len(flag_key) > 64:
        raise AegisError(
            status=422, title="Invalid key", detail="Invalid flag key.", error_code="INVALID_KEY"
        )
    flag = await session.scalar(select(FeatureFlag).where(FeatureFlag.key == flag_key))
    if flag is None:
        flag = FeatureFlag(
            key=flag_key,
            description=payload.description or "",
            enabled_globally=bool(payload.enabled_globally),
            enabled_project_ids_json=payload.enabled_project_ids_json or [],
        )
        session.add(flag)
    else:
        if payload.enabled_globally is not None:
            flag.enabled_globally = payload.enabled_globally
        if payload.enabled_project_ids_json is not None:
            flag.enabled_project_ids_json = payload.enabled_project_ids_json
        if payload.description is not None:
            flag.description = payload.description
        flag.updated_at = datetime.now(UTC)

    await record_audit_event(
        session,
        org_id=actor.org_id,
        actor_id=actor.user_id,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        action="feature_flag.updated",
        resource_type="feature_flag",
        resource_id=flag_key,
        after_json={
            "enabled_globally": flag.enabled_globally,
            "enabled_project_ids": flag.enabled_project_ids_json,
        },
    )
    await session.commit()
    await session.refresh(flag)
    return FeatureFlagRead.model_validate(flag)
