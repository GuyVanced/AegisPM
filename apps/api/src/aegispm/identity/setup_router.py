"""First-run web setup wizard endpoint (permanently locked with 404 once initialized)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.identity.models import Organization
from aegispm.identity.password_policy import validate_password_policy
from aegispm.identity.schemas import UserPublic
from aegispm.identity.service import ensure_org_and_admin, validate_timezone
from aegispm.shared.db import get_db_session
from aegispm.shared.errors import AegisError

router = APIRouter(prefix="/api/v1/setup", tags=["setup"])


class SetupInitializeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    org_name: str = Field(min_length=2, max_length=200)
    timezone: str = "Asia/Kathmandu"
    admin_name: str = Field(min_length=2, max_length=120)
    admin_email: str
    admin_password: str


class SetupInitializeResponse(BaseModel):
    org_id: str
    admin_user: UserPublic


@router.post("/initialize", response_model=SetupInitializeResponse, status_code=201)
async def initialize_instance(
    payload: SetupInitializeRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SetupInitializeResponse:
    existing_org = await session.scalar(select(Organization).limit(1))
    if existing_org is not None and existing_org.initialized_at is not None:
        raise AegisError(
            status=404,
            title="Not found",
            detail="Instance is already initialized.",
            error_code="SETUP_LOCKED",
        )

    tz = validate_timezone(payload.timezone)
    validate_password_policy(
        payload.admin_password, email=payload.admin_email, display_name=payload.admin_name
    )

    res = await ensure_org_and_admin(
        session,
        org_name=payload.org_name.strip(),
        org_slug="office-engineering",
        timezone=tz,
        admin_email=payload.admin_email.strip().lower(),
        admin_name=payload.admin_name.strip(),
        admin_password=payload.admin_password,
    )
    await record_audit_event(
        session,
        org_id=res.org_id,
        actor_id=res.admin_user_id,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        action="setup.initialized_web",
        resource_type="organization",
        resource_id=str(res.org_id),
    )
    await session.commit()

    from aegispm.identity.models import User

    admin_user = await session.scalar(select(User).where(User.id == res.admin_user_id))
    assert admin_user is not None
    return SetupInitializeResponse(
        org_id=str(res.org_id),
        admin_user=UserPublic.model_validate(admin_user),
    )
