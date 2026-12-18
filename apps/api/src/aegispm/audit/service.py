"""Append-only audit log writer service."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.models import AuditEvent


async def record_audit_event(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    action: str,
    resource_type: str,
    resource_id: str,
    actor_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    actor_ip: str | None = None,
    request_id: str | None = None,
    override_flag: bool = False,
    before_json: dict[str, Any] | None = None,
    after_json: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        org_id=org_id,
        project_id=project_id,
        actor_id=actor_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        override_flag=override_flag,
        before_json=before_json,
        after_json=after_json,
    )
    session.add(event)
    await session.flush()
    return event
