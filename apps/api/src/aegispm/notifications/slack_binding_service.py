"""Project-scoped Slack channel binding CRUD service."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.notifications import isolation_guard
from aegispm.notifications.channels import ValidationResult
from aegispm.notifications.crypto import encrypt_slack_token, token_fingerprint
from aegispm.notifications.models import NotificationRule, ProjectSlackBinding
from aegispm.notifications.outbox_service import EVENT_CATALOGUE
from aegispm.notifications.slack_schemas import (
    SlackBindingCreateRequest,
    SlackBindingListResponse,
    SlackBindingRead,
    SlackBindingUpdateRequest,
)
from aegispm.projects.models import Project
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError

ChannelVerifier = Callable[..., Awaitable[ValidationResult]]


def _to_binding_read(b: ProjectSlackBinding) -> SlackBindingRead:
    return SlackBindingRead(
        id=b.id,
        project_id=b.project_id,
        slack_channel_id=b.slack_channel_id,
        slack_channel_name=b.slack_channel_name,
        is_private=b.is_private,
        allow_public_channel=b.allow_public_channel,
        status=b.status,
        token_configured=b.override_bot_token_enc is not None,
        token_fingerprint=b.override_token_fingerprint,
        quiet_hours_json=dict(b.quiet_hours_json or {}),
        digest_time_local=b.digest_time_local,
        last_verified_at=b.last_verified_at,
        created_at=b.created_at,
        updated_at=b.updated_at,
    )


async def get_project_binding(
    session: AsyncSession, project_id: uuid.UUID, binding_id: uuid.UUID | None
) -> ProjectSlackBinding:
    if binding_id is not None:
        stmt = select(ProjectSlackBinding).where(
            ProjectSlackBinding.id == binding_id, ProjectSlackBinding.project_id == project_id
        )
    else:
        stmt = (
            select(ProjectSlackBinding)
            .where(ProjectSlackBinding.project_id == project_id, ProjectSlackBinding.status != "DISABLED")
            .order_by(ProjectSlackBinding.created_at.desc())
        )
    binding = await session.scalar(stmt)
    if binding is None:
        raise AegisError(
            status=404,
            title="Slack binding not found",
            detail="No matching Slack channel binding exists for this project.",
            error_code="SLACK_BINDING_NOT_FOUND",
        )
    return binding


async def list_project_bindings(session: AsyncSession, *, project: Project) -> SlackBindingListResponse:
    rows = (
        await session.scalars(
            select(ProjectSlackBinding)
            .where(ProjectSlackBinding.project_id == project.id)
            .order_by(ProjectSlackBinding.created_at.desc())
        )
    ).all()
    return SlackBindingListResponse(items=[_to_binding_read(r) for r in rows])


async def create_project_binding(
    session: AsyncSession,
    *,
    project: Project,
    actor: Actor,
    payload: SlackBindingCreateRequest,
    verifier: ChannelVerifier | None = None,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> SlackBindingRead:
    verify_fn = verifier or isolation_guard.verify_slack_channel
    channel_id = payload.slack_channel_id.strip()
    raw_override = (payload.override_bot_token or "").strip() or None
    await isolation_guard.assert_channel_not_bound_elsewhere(
        session, project_id=project.id, slack_channel_id=channel_id
    )
    bot_token = isolation_guard.resolve_slack_bot_token(explicit_token=raw_override)
    validation = await verify_fn(channel_id, bot_token=bot_token)
    isolation_guard.assert_channel_validation_ok(
        validation, allow_public_channel=payload.allow_public_channel
    )

    now = datetime.now(UTC)
    enc_token = encrypt_slack_token(raw_override) if raw_override else None
    fp = token_fingerprint(raw_override) if raw_override else None
    binding = ProjectSlackBinding(
        project_id=project.id,
        slack_channel_id=validation.channel_id or channel_id,
        slack_channel_name=validation.channel_name or "",
        is_private=bool(validation.is_private),
        allow_public_channel=payload.allow_public_channel,
        status="ACTIVE",
        override_bot_token_enc=enc_token,
        override_token_fingerprint=fp,
        quiet_hours_json=dict(payload.quiet_hours_json),
        digest_time_local=payload.digest_time_local,
        last_verified_at=now,
        created_by=actor.user_id,
        created_at=now,
        updated_at=now,
    )
    session.add(binding)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise AegisError(
            status=409,
            title="Channel already bound",
            detail="This Slack channel is already actively bound to another project.",
            error_code="CHANNEL_ALREADY_BOUND",
        ) from exc

    for spec in EVENT_CATALOGUE.values():
        session.add(
            NotificationRule(
                binding_id=binding.id,
                event_type=spec.event_type,
                enabled=spec.default_enabled,
                delivery_mode=spec.default_mode,
                filter_json=dict(spec.default_filter),
            )
        )
    await record_audit_event(
        session,
        org_id=project.org_id,
        action="slack_binding.created",
        resource_type="project_slack_binding",
        resource_id=str(binding.id),
        actor_id=actor.user_id,
        project_id=project.id,
        actor_ip=actor_ip,
        request_id=request_id,
        after_json={
            "slack_channel_id": binding.slack_channel_id,
            "is_private": binding.is_private,
            "allow_public_channel": binding.allow_public_channel,
            "token_configured": enc_token is not None,
            "token_fingerprint": fp,
        },
    )
    await session.commit()
    return _to_binding_read(binding)


async def update_project_binding(
    session: AsyncSession,
    *,
    project: Project,
    binding_id: uuid.UUID,
    actor: Actor,
    payload: SlackBindingUpdateRequest,
    verifier: ChannelVerifier | None = None,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> SlackBindingRead:
    verify_fn = verifier or isolation_guard.verify_slack_channel
    binding = await get_project_binding(session, project.id, binding_id)
    now = datetime.now(UTC)
    next_allow_public = (
        binding.allow_public_channel if payload.allow_public_channel is None else payload.allow_public_channel
    )
    next_status = payload.status if payload.status is not None else binding.status
    raw_override = (payload.override_bot_token or "").strip() or None

    if next_status == "ACTIVE" and not next_allow_public and not binding.is_private:
        raise AegisError(
            status=422,
            title="Public channel forbidden",
            detail="Public Slack channels are forbidden unless allow_public_channel is enabled.",
            error_code="PUBLIC_CHANNEL_FORBIDDEN",
        )
    if next_status == "ACTIVE" and (binding.status != "ACTIVE" or raw_override is not None):
        await isolation_guard.assert_channel_not_bound_elsewhere(
            session, project_id=project.id, slack_channel_id=binding.slack_channel_id
        )
        bot_token = isolation_guard.resolve_slack_bot_token(binding, explicit_token=raw_override)
        validation = await verify_fn(binding.slack_channel_id, bot_token=bot_token)
        isolation_guard.assert_channel_validation_ok(validation, allow_public_channel=next_allow_public)
        binding.slack_channel_name = validation.channel_name or binding.slack_channel_name
        binding.is_private = bool(validation.is_private)
        binding.last_verified_at = now

    if payload.clear_override_token:
        binding.override_bot_token_enc = None
        binding.override_token_fingerprint = None
    elif raw_override is not None:
        binding.override_bot_token_enc = encrypt_slack_token(raw_override)
        binding.override_token_fingerprint = token_fingerprint(raw_override)
    binding.allow_public_channel = next_allow_public
    binding.status = next_status
    if payload.quiet_hours_json is not None:
        binding.quiet_hours_json = dict(payload.quiet_hours_json)
    if payload.digest_time_local is not None:
        binding.digest_time_local = payload.digest_time_local
    binding.updated_at = now
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise AegisError(
            status=409,
            title="Channel already bound",
            detail="This Slack channel is already actively bound to another project.",
            error_code="CHANNEL_ALREADY_BOUND",
        ) from exc

    await record_audit_event(
        session,
        org_id=project.org_id,
        action="slack_binding.updated",
        resource_type="project_slack_binding",
        resource_id=str(binding.id),
        actor_id=actor.user_id,
        project_id=project.id,
        actor_ip=actor_ip,
        request_id=request_id,
        after_json={
            "status": binding.status,
            "allow_public_channel": binding.allow_public_channel,
            "token_configured": binding.override_bot_token_enc is not None,
            "token_fingerprint": binding.override_token_fingerprint,
        },
    )
    await session.commit()
    return _to_binding_read(binding)


async def disable_project_binding(
    session: AsyncSession,
    *,
    project: Project,
    binding_id: uuid.UUID,
    actor: Actor,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> None:
    binding = await get_project_binding(session, project.id, binding_id)
    binding.status = "DISABLED"
    binding.updated_at = datetime.now(UTC)
    await record_audit_event(
        session,
        org_id=project.org_id,
        action="slack_binding.disabled",
        resource_type="project_slack_binding",
        resource_id=str(binding.id),
        actor_id=actor.user_id,
        project_id=project.id,
        actor_ip=actor_ip,
        request_id=request_id,
        after_json={"slack_channel_id": binding.slack_channel_id, "status": "DISABLED"},
    )
    await session.commit()
