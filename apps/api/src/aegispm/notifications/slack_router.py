"""API routes for project-scoped Slack bindings, notification rules, test & delivery log."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.notifications.slack_binding_service import (
    create_project_binding,
    disable_project_binding,
    list_project_bindings,
    update_project_binding,
)
from aegispm.notifications.slack_delivery_service import (
    list_notification_rules,
    list_project_deliveries,
    retry_outbox_item,
    test_project_slack_binding,
    upsert_notification_rules,
)
from aegispm.notifications.slack_schemas import (
    NotificationRuleListResponse,
    NotificationRulesUpdateRequest,
    OutboxRetryResponse,
    SlackBindingCreateRequest,
    SlackBindingListResponse,
    SlackBindingRead,
    SlackBindingUpdateRequest,
    SlackDeliveryListResponse,
    SlackTestRequest,
    SlackTestResponse,
)
from aegispm.projects.models import Project
from aegispm.projects.service import get_membership_role, get_project_by_key, to_project_context
from aegispm.rbac.dependencies import require_project_policy
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session

router = APIRouter(prefix="/api/v1", tags=["slack"])


async def _authorize_slack_project(
    session: AsyncSession,
    actor: Actor,
    key: str,
    action: str,
) -> Project:
    project = await get_project_by_key(session, actor.org_id, key)
    if project is None:
        authorize_project(actor, action, None, None)
        raise AssertionError("unreachable")
    role = await get_membership_role(session, project.id, actor.user_id)
    authorize_project(actor, action, to_project_context(project), role)
    return project


def _req_meta(request: Request) -> tuple[str | None, str | None]:
    ip = request.client.host if request.client else None
    req_id = getattr(request.state, "request_id", None)
    return ip, req_id


@router.get("/projects/{key}/slack/bindings", response_model=SlackBindingListResponse)
async def list_slack_bindings_route(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("slack_binding:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SlackBindingListResponse:
    project = await _authorize_slack_project(session, actor, key, "slack_binding:read")
    return await list_project_bindings(session, project=project)


@router.post("/projects/{key}/slack/bindings", response_model=SlackBindingRead, status_code=201)
async def create_slack_binding_route(
    key: str,
    payload: SlackBindingCreateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("slack_binding:configure"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SlackBindingRead:
    project = await _authorize_slack_project(session, actor, key, "slack_binding:configure")
    ip, req_id = _req_meta(request)
    return await create_project_binding(
        session, project=project, actor=actor, payload=payload, actor_ip=ip, request_id=req_id
    )


@router.patch("/projects/{key}/slack/bindings/{binding_id}", response_model=SlackBindingRead)
async def update_slack_binding_route(
    key: str,
    binding_id: uuid.UUID,
    payload: SlackBindingUpdateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("slack_binding:configure"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SlackBindingRead:
    project = await _authorize_slack_project(session, actor, key, "slack_binding:configure")
    ip, req_id = _req_meta(request)
    return await update_project_binding(
        session,
        project=project,
        binding_id=binding_id,
        actor=actor,
        payload=payload,
        actor_ip=ip,
        request_id=req_id,
    )


@router.delete("/projects/{key}/slack/bindings/{binding_id}", status_code=204)
async def delete_slack_binding_route(
    key: str,
    binding_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("slack_binding:configure"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> Response:
    project = await _authorize_slack_project(session, actor, key, "slack_binding:configure")
    ip, req_id = _req_meta(request)
    await disable_project_binding(
        session, project=project, binding_id=binding_id, actor=actor, actor_ip=ip, request_id=req_id
    )
    return Response(status_code=204)


@router.get("/projects/{key}/slack/rules", response_model=NotificationRuleListResponse)
async def list_slack_rules_route(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("slack_binding:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    binding_id: Annotated[uuid.UUID | None, Query()] = None,
) -> NotificationRuleListResponse:
    project = await _authorize_slack_project(session, actor, key, "slack_binding:read")
    return await list_notification_rules(session, project=project, binding_id=binding_id)


@router.put("/projects/{key}/slack/rules", response_model=NotificationRuleListResponse)
async def update_slack_rules_route(
    key: str,
    payload: NotificationRulesUpdateRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("slack_binding:configure"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> NotificationRuleListResponse:
    project = await _authorize_slack_project(session, actor, key, "slack_binding:configure")
    ip, req_id = _req_meta(request)
    return await upsert_notification_rules(
        session, project=project, actor=actor, payload=payload, actor_ip=ip, request_id=req_id
    )


@router.post("/projects/{key}/slack/test", response_model=SlackTestResponse)
async def test_slack_binding_route(
    key: str,
    payload: SlackTestRequest,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("slack_binding:configure"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SlackTestResponse:
    project = await _authorize_slack_project(session, actor, key, "slack_binding:configure")
    ip, req_id = _req_meta(request)
    return await test_project_slack_binding(
        session, project=project, actor=actor, payload=payload, actor_ip=ip, request_id=req_id
    )


@router.get("/projects/{key}/slack/deliveries", response_model=SlackDeliveryListResponse)
async def list_slack_deliveries_route(
    key: str,
    actor: Annotated[Actor, Depends(require_project_policy("slack_binding:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    status: Annotated[str | None, Query(max_length=16)] = None,
    event_type: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> SlackDeliveryListResponse:
    project = await _authorize_slack_project(session, actor, key, "slack_binding:read")
    return await list_project_deliveries(
        session, project=project, status=status, event_type=event_type, limit=limit
    )


@router.post("/projects/{key}/slack/outbox/{outbox_id}/retry", response_model=OutboxRetryResponse)
async def retry_slack_outbox_route(
    key: str,
    outbox_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("slack_binding:configure"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> OutboxRetryResponse:
    project = await _authorize_slack_project(session, actor, key, "slack_binding:configure")
    ip, req_id = _req_meta(request)
    return await retry_outbox_item(
        session, project=project, outbox_id=outbox_id, actor=actor, actor_ip=ip, request_id=req_id
    )
