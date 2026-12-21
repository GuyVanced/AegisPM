"""Four-layer Slack channel isolation guard and channel verification (REQ-057, NFR-006)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.notifications.channels import ValidationResult
from aegispm.notifications.crypto import decrypt_slack_token, redact_slack_tokens
from aegispm.notifications.models import NotificationDelivery, NotificationOutbox, ProjectSlackBinding
from aegispm.projects.models import Project
from aegispm.shared.config import get_settings
from aegispm.shared.errors import AegisError


@dataclass(frozen=True, slots=True)
class IsolationCheckResult:
    """Outcome of the Layer-3 pre-send router isolation guard."""

    ok: bool
    binding: ProjectSlackBinding | None
    project: Project | None
    reason: str | None = None


def resolve_slack_bot_token(
    binding: ProjectSlackBinding | None = None,
    *,
    explicit_token: str | None = None,
) -> str:
    """Resolve effective Slack bot token: explicit -> per-project override -> workspace default."""
    if explicit_token and explicit_token.strip():
        return explicit_token.strip()
    if binding is not None and binding.override_bot_token_enc:
        return decrypt_slack_token(binding.override_bot_token_enc)
    settings = get_settings()
    if settings.slack_bot_token.strip():
        return settings.slack_bot_token.strip()
    if settings.slack_mode == "fake":
        return "fake-workspace-token"
    raise AegisError(
        status=422,
        title="Slack token not configured",
        detail="Configure a workspace Slack bot token or a per-project override bot token.",
        error_code="SLACK_TOKEN_NOT_CONFIGURED",
    )


async def verify_slack_channel(
    channel_id: str,
    *,
    bot_token: str,
    api_base_url: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> ValidationResult:
    """Call Slack conversations.info to verify channel privacy, membership, and archive status."""
    base = (api_base_url or get_settings().slack_api_base_url).rstrip("/")
    headers = {"Authorization": f"Bearer {bot_token}"}
    try:
        async with httpx.AsyncClient(timeout=10.0, transport=transport) as client:
            resp = await client.post(
                f"{base}/conversations.info", json={"channel": channel_id}, headers=headers
            )
    except httpx.HTTPError as exc:
        return ValidationResult(
            ok=False,
            channel_id=channel_id,
            error_code="SLACK_UNREACHABLE",
            error_message=redact_slack_tokens(str(exc)),
        )

    if resp.status_code >= 400:
        msg = f"Slack API returned HTTP {resp.status_code}."
        return ValidationResult(
            ok=False, channel_id=channel_id, error_code="SLACK_UNREACHABLE", error_message=msg
        )

    data: dict[str, Any] = resp.json() if resp.content else {}
    if not data.get("ok"):
        err = str(data.get("error") or "slack_error")
        msg = f"Slack conversations.info failed: {err}."
        return ValidationResult(ok=False, channel_id=channel_id, error_code=err, error_message=msg)

    ch = data.get("channel") or {}
    name = str(ch.get("name") or "")
    is_private = bool(ch.get("is_private", False))
    is_member = bool(ch.get("is_member", False))
    if bool(ch.get("is_archived", False)):
        return ValidationResult(
            ok=False,
            channel_id=channel_id,
            channel_name=name,
            is_private=is_private,
            is_member=is_member,
            error_code="CHANNEL_ARCHIVED",
            error_message="Target Slack channel is archived.",
        )
    resolved_id = str(ch.get("id") or channel_id)
    return ValidationResult(
        ok=True, channel_id=resolved_id, channel_name=name, is_private=is_private, is_member=is_member
    )


async def post_slack_test_message(
    channel_id: str,
    *,
    project_key: str,
    bot_token: str,
    api_base_url: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    """Send a lightweight verification message via Slack chat.postMessage."""
    base = (api_base_url or get_settings().slack_api_base_url).rstrip("/")
    headers = {"Authorization": f"Bearer {bot_token}"}
    verified_mrkdwn = f"*AegisPM Connection Verified* for project *{project_key}*."
    body: dict[str, Any] = {
        "channel": channel_id,
        "text": f"[{project_key}] AegisPM Slack channel verification succeeded.",
        "blocks": [{"type": "section", "text": {"type": "mrkdwn", "text": verified_mrkdwn}}],
    }
    try:
        async with httpx.AsyncClient(timeout=10.0, transport=transport) as client:
            resp = await client.post(f"{base}/chat.postMessage", json=body, headers=headers)
    except httpx.HTTPError as exc:
        raise AegisError(
            status=502,
            title="Slack unreachable",
            detail=redact_slack_tokens(f"Unable to reach Slack API: {exc}"),
            error_code="SLACK_UNREACHABLE",
        ) from exc

    if resp.status_code >= 400:
        raise AegisError(
            status=502,
            title="Slack delivery failed",
            detail=f"Slack chat.postMessage returned HTTP {resp.status_code}.",
            error_code="SLACK_UNREACHABLE",
        )
    data: dict[str, Any] = resp.json() if resp.content else {}
    if not data.get("ok"):
        err = str(data.get("error") or "slack_error")
        raise AegisError(
            status=422,
            title="Slack test message failed",
            detail=f"Slack rejected test message: {err}.",
            error_code=err.upper(),
        )
    return str(data.get("ts") or "")


async def assert_channel_not_bound_elsewhere(
    session: AsyncSession, *, project_id: uuid.UUID, slack_channel_id: str
) -> None:
    """Layer 1: enforce unique active channel binding without leaking other project metadata."""
    existing_id = await session.scalar(
        select(ProjectSlackBinding.id).where(
            ProjectSlackBinding.slack_channel_id == slack_channel_id,
            ProjectSlackBinding.status != "DISABLED",
            ProjectSlackBinding.project_id != project_id,
        )
    )
    if existing_id is not None:
        raise AegisError(
            status=409,
            title="Channel already bound",
            detail="This Slack channel is already actively bound to another project.",
            error_code="CHANNEL_ALREADY_BOUND",
        )


def assert_channel_validation_ok(result: ValidationResult, *, allow_public_channel: bool) -> None:
    """Layer 2: enforce private-channel-only policy and bot membership."""
    if not result.ok:
        code = (result.error_code or "SLACK_CHANNEL_INVALID").upper()
        status = 502 if code == "SLACK_UNREACHABLE" else 422
        if code in {"INVALID_AUTH", "NOT_AUTHED", "ACCOUNT_INACTIVE", "TOKEN_REVOKED"}:
            code = "SLACK_AUTH_FAILED"
        raise AegisError(
            status=status,
            title="Slack channel validation failed",
            detail=result.error_message or f"Slack channel validation failed ({code}).",
            error_code=code,
        )
    if result.is_private is False and not allow_public_channel:
        raise AegisError(
            status=422,
            title="Public channel forbidden",
            detail="Public Slack channels are forbidden unless allow_public_channel is enabled.",
            error_code="PUBLIC_CHANNEL_FORBIDDEN",
        )
    if result.is_member is False:
        raise AegisError(
            status=422,
            title="Bot not in channel",
            detail="Invite the AegisPM Slack bot to the target channel before binding.",
            error_code="BOT_NOT_IN_CHANNEL",
        )


async def verify_outbox_isolation(
    session: AsyncSession,
    outbox: NotificationOutbox,
    *,
    actor_id: uuid.UUID | None = None,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> IsolationCheckResult:
    """Layer 3: pre-send router isolation guard. Aborts & audits on any mismatch."""
    binding = await session.get(ProjectSlackBinding, outbox.binding_id)
    project = await session.get(Project, outbox.project_id)
    payload = outbox.payload_json if isinstance(outbox.payload_json, dict) else {}

    reason: str | None = None
    if binding is None:
        reason = "binding_missing"
    elif project is None:
        reason = "project_missing"
    elif binding.project_id != outbox.project_id:
        reason = "binding_project_mismatch"
    elif str(payload.get("project_id", "")) != str(binding.project_id):
        reason = "payload_project_mismatch"
    elif payload.get("channel") != binding.slack_channel_id:
        reason = "payload_channel_mismatch"
    elif binding.status != "ACTIVE":
        reason = f"binding_not_active:{binding.status}"
    elif project.status != "ACTIVE":
        reason = f"project_not_active:{project.status}"

    if reason is None:
        return IsolationCheckResult(ok=True, binding=binding, project=project, reason=None)

    now = datetime.now(UTC)
    outbox.status = "CONFIG_ERROR"
    outbox.last_error = f"ISOLATION_GUARD_ABORT: {reason}"
    outbox.locked_by = None
    outbox.locked_at = None
    outbox.updated_at = now
    if binding is not None:
        session.add(
            NotificationDelivery(
                outbox_id=outbox.id,
                project_id=outbox.project_id,
                binding_id=binding.id,
                attempt_number=max(1, outbox.attempts + 1),
                status="CONFIG_ERROR",
                error_code="ISOLATION_GUARD_ABORT",
                error_message=reason,
            )
        )
    await record_audit_event(
        session,
        org_id=outbox.org_id,
        action="ISOLATION_GUARD_ABORT",
        resource_type="notification_outbox",
        resource_id=str(outbox.id),
        actor_id=actor_id,
        project_id=outbox.project_id,
        actor_ip=actor_ip,
        request_id=request_id,
        after_json={
            "reason": reason,
            "outbox_id": str(outbox.id),
            "outbox_project_id": str(outbox.project_id),
            "binding_id": str(outbox.binding_id),
            "binding_project_id": str(binding.project_id) if binding is not None else None,
            "binding_status": binding.status if binding is not None else None,
            "project_status": project.status if project is not None else None,
        },
    )
    await session.flush()
    return IsolationCheckResult(ok=False, binding=binding, project=project, reason=reason)


async def resolve_active_project_binding(
    session: AsyncSession, project_id: uuid.UUID
) -> ProjectSlackBinding | None:
    """Layer 4: return active binding for a project or None (zero default-channel fallback)."""
    return await session.scalar(
        select(ProjectSlackBinding).where(
            ProjectSlackBinding.project_id == project_id,
            ProjectSlackBinding.status == "ACTIVE",
        )
    )
