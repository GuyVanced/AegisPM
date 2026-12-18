"""Identity public Pydantic schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    email: str
    display_name: str
    global_role: str
    status: str
    timezone: str
    created_at: datetime


class BootstrapResult(BaseModel):
    org_id: uuid.UUID
    admin_user_id: uuid.UUID
    created_org: bool
    created_admin: bool
