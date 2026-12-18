"""Identity public Pydantic schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    email: str
    display_name: str
    global_role: str
    status: str
    timezone: str
    slack_user_id: str | None = None
    preferences_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class BootstrapResult(BaseModel):
    org_id: uuid.UUID
    admin_user_id: uuid.UUID
    created_org: bool
    created_admin: bool


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str


class LoginResponse(BaseModel):
    user: UserPublic
    csrf_token: str


class CsrfResponse(BaseModel):
    csrf_token: str


class SessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ip_address: str | None
    user_agent: str | None
    expires_at: datetime
    last_used_at: datetime
    created_at: datetime
    is_current: bool = False


class PatCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    scopes: list[str] = Field(default_factory=lambda: ["api:read", "api:write"])
    expires_days: int = Field(default=90, ge=1, le=365)


class PatRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    token_prefix: str
    scopes_json: list[str]
    expires_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class PatCreatedResponse(BaseModel):
    token: PatRead
    plaintext_token: str


class AdminCreateUserRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    display_name: str = Field(min_length=2, max_length=120)
    global_role: Literal["ORG_ADMIN", "ORG_AUDITOR", "ORG_MEMBER"] = "ORG_MEMBER"
    timezone: str = "Asia/Kathmandu"


class AdminUserCreatedResponse(BaseModel):
    user: UserPublic
    setup_token: str
    setup_url: str


class ResetLinkResponse(BaseModel):
    reset_token: str
    reset_url: str
    expires_at: datetime


class RedeemTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str
    new_password: str


class UpdateGlobalRoleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    global_role: Literal["ORG_ADMIN", "ORG_AUDITOR", "ORG_MEMBER"]


class ProfilePreferencesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=2, max_length=120)
    timezone: str | None = None
    theme: Literal["light", "dark", "system"] | None = None
    density: Literal["comfortable", "compact"] | None = None
    slack_user_id: str | None = Field(default=None, max_length=32)
    slack_mentions_enabled: bool | None = None
