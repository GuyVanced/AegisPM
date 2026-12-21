"""Pydantic schemas for In-App Notifications Inbox API."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class NotificationRead(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    project_id: uuid.UUID
    project_key: str
    ticket_id: uuid.UUID | None
    ticket_key: str | None
    event_type: str
    title: str
    body: str
    read_at: datetime | None
    created_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationRead]
    unread_count: int
    total_count: int
    next_cursor: str | None = None


class MarkAllReadResponse(BaseModel):
    marked_count: int
    unread_count: int
