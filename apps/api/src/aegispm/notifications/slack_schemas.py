"""Pydantic schemas for project-scoped Slack bindings, rules, test & delivery log API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class SlackBindingRead(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    slack_channel_id: str
    slack_channel_name: str
    is_private: bool
    allow_public_channel: bool
    status: str
    token_configured: bool
    token_fingerprint: str | None
    quiet_hours_json: dict[str, Any]
    digest_time_local: str
    last_verified_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SlackBindingListResponse(BaseModel):
    items: list[SlackBindingRead]


class SlackBindingCreateRequest(BaseModel):
    slack_channel_id: str = Field(min_length=2, max_length=64)
    allow_public_channel: bool = False
    override_bot_token: str | None = Field(default=None, max_length=256)
    quiet_hours_json: dict[str, Any] = Field(default_factory=dict)
    digest_time_local: str = Field(default="09:15", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class SlackBindingUpdateRequest(BaseModel):
    allow_public_channel: bool | None = None
    status: Literal["ACTIVE", "DISABLED"] | None = None
    override_bot_token: str | None = Field(default=None, max_length=256)
    clear_override_token: bool = False
    quiet_hours_json: dict[str, Any] | None = None
    digest_time_local: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class NotificationRuleRead(BaseModel):
    id: uuid.UUID | None
    binding_id: uuid.UUID
    event_type: str
    enabled: bool
    delivery_mode: Literal["REALTIME", "DIGEST"]
    filter_json: dict[str, Any]
    coalesce_sec: int


class NotificationRuleListResponse(BaseModel):
    items: list[NotificationRuleRead]


class NotificationRuleItemUpdate(BaseModel):
    event_type: str = Field(min_length=2, max_length=64)
    enabled: bool
    delivery_mode: Literal["REALTIME", "DIGEST"] = "REALTIME"
    filter_json: dict[str, Any] = Field(default_factory=dict)


class NotificationRulesUpdateRequest(BaseModel):
    binding_id: uuid.UUID | None = None
    rules: list[NotificationRuleItemUpdate] = Field(min_length=1)


class SlackTestRequest(BaseModel):
    binding_id: uuid.UUID | None = None
    slack_channel_id: str | None = Field(default=None, min_length=2, max_length=64)
    allow_public_channel: bool = False
    override_bot_token: str | None = Field(default=None, max_length=256)


class SlackTestResponse(BaseModel):
    ok: bool
    channel_id: str
    channel_name: str | None = None
    is_private: bool | None = None
    is_member: bool | None = None
    verified_at: datetime
    message_ts: str | None = None


class SlackDeliveryRead(BaseModel):
    id: uuid.UUID
    outbox_id: uuid.UUID
    project_id: uuid.UUID
    binding_id: uuid.UUID
    event_type: str
    outbox_status: str
    attempt_number: int
    status: str
    http_status: int | None
    latency_ms: int | None
    error_code: str | None
    error_message: str | None
    provider_message_ts: str | None
    created_at: datetime


class SlackDeliveryListResponse(BaseModel):
    items: list[SlackDeliveryRead]
    total_count: int


class OutboxRetryResponse(BaseModel):
    outbox_id: uuid.UUID
    status: str
    attempts: int
    next_attempt_at: datetime
