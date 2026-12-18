"""Workflow template instantiation and status query service."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.workflows.models import WorkflowConfig, WorkflowStatus, WorkflowTransition


async def instantiate_workflow_for_project(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    template_data: dict[str, Any],
) -> WorkflowConfig:
    cfg = WorkflowConfig(
        project_id=project_id,
        template_type=str(template_data["template_type"]),
        enabled_ticket_types_json=list(template_data.get("ticket_types", [])),
    )
    session.add(cfg)
    await session.flush()

    for st in template_data.get("statuses", []):
        session.add(
            WorkflowStatus(
                workflow_config_id=cfg.id,
                status_key=str(st["status_key"]),
                display_name=str(st["display_name"]),
                category=str(st["category"]),
                position=int(st["position"]),
                wip_limit=st.get("wip_limit"),
            )
        )

    for tr in template_data.get("transitions", []):
        session.add(
            WorkflowTransition(
                workflow_config_id=cfg.id,
                from_status=str(tr["from_status"]),
                to_status=str(tr["to_status"]),
                allowed_roles_json=list(tr.get("allowed_roles", [])),
                requires_reason=bool(tr.get("requires_reason", False)),
            )
        )
    await session.flush()
    return cfg


async def get_workflow_statuses(session: AsyncSession, project_id: uuid.UUID) -> list[WorkflowStatus]:
    cfg = await session.scalar(select(WorkflowConfig).where(WorkflowConfig.project_id == project_id))
    if cfg is None:
        return []
    return list(
        (
            await session.scalars(
                select(WorkflowStatus)
                .where(WorkflowStatus.workflow_config_id == cfg.id)
                .order_by(WorkflowStatus.position.asc())
            )
        ).all()
    )
