"""Multi-channel notification protocol and typed domain event / envelope contracts (REQ-063)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol, runtime_checkable

ChannelType = Literal["slack", "in_app", "email", "webhook"]
DeliveryStatus = Literal["SENT", "RETRYING", "DLQ", "CONFIG_ERROR"]


@dataclass(frozen=True, slots=True)
class ChannelConfig:
    """Configuration payload passed to a channel adapter for validation."""

    channel_type: ChannelType
    project_id: uuid.UUID
    binding_id: uuid.UUID | None = None
    target_channel_id: str | None = None
    token: str | None = None
    allow_public_channel: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ValidationResult:
    """Outcome of channel connectivity and isolation validation."""

    ok: bool
    channel_id: str | None = None
    channel_name: str | None = None
    is_private: bool | None = None
    is_member: bool | None = None
    error_code: str | None = None
    error_message: str | None = None


@dataclass(frozen=True, slots=True)
class OutboxEnvelope:
    """Immutable delivery envelope read from notification_outbox by channel workers."""

    outbox_id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    binding_id: uuid.UUID
    channel_type: ChannelType
    event_type: str
    dedupe_key: str
    payload_json: dict[str, Any]
    attempts: int = 0


@dataclass(frozen=True, slots=True)
class DeliveryOutcome:
    """Result returned by a NotificationChannel.deliver() call."""

    status: DeliveryStatus
    http_status: int | None = None
    latency_ms: int | None = None
    retry_after_sec: float | None = None
    error_code: str | None = None
    error_message: str | None = None
    provider_message_ts: str | None = None


@dataclass(frozen=True, slots=True)
class DomainNotificationEvent:
    """Typed domain event emitted by ticket/sprint services without coupling to Slack."""

    org_id: uuid.UUID
    project_id: uuid.UUID
    project_key: str
    event_type: str
    actor_id: uuid.UUID
    actor_name: str
    ticket_id: uuid.UUID | None = None
    ticket_key: str | None = None
    ticket_title: str | None = None
    priority: str | None = None
    status_key: str | None = None
    from_status_key: str | None = None
    blocker_reason: str | None = None
    assignee_id: uuid.UUID | None = None
    mentioned_user_ids: tuple[uuid.UUID, ...] = ()
    comment_excerpt: str | None = None
    sprint_id: uuid.UUID | None = None
    sprint_name: str | None = None
    sprint_goal: str | None = None
    sprint_start_date: str | None = None
    sprint_end_date: str | None = None
    ticket_count: int | None = None
    committed_points: int | None = None
    completed_points: int | None = None
    rolled_over_count: int | None = None
    overdue_tickets: tuple[dict[str, Any], ...] = ()
    occurred_at: datetime | None = None


@runtime_checkable
class NotificationChannel(Protocol):
    """Protocol decoupling domain events from concrete notification delivery adapters."""

    channel_type: ChannelType

    async def validate_config(self, config: ChannelConfig) -> ValidationResult: ...

    async def deliver(self, envelope: OutboxEnvelope) -> DeliveryOutcome: ...
