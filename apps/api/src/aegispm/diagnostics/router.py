"""Admin Diagnostics FastAPI router (`REQ-079`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.diagnostics.schemas import DiagnosticsResponse
from aegispm.diagnostics.service import get_admin_diagnostics
from aegispm.rbac.dependencies import require_global_policy
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session

router = APIRouter(prefix="/api/v1/admin", tags=["diagnostics"])


@router.get("/diagnostics", response_model=DiagnosticsResponse)
async def admin_diagnostics_endpoint(
    actor: Annotated[Actor, Depends(require_global_policy("diagnostics:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> DiagnosticsResponse:
    return await get_admin_diagnostics(session, org_id=actor.org_id)
