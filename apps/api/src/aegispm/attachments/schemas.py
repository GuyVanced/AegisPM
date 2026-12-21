"""Pydantic schemas for ticket file attachments."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class AttachmentRead(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    ticket_id: uuid.UUID
    comment_id: uuid.UUID | None
    original_filename: str
    mime_type: str
    size_bytes: int
    sha256: str
    uploaded_by: uuid.UUID
    is_image: bool
    download_url: str
    thumbnail_url: str | None
    created_at: datetime


class AttachmentListResponse(BaseModel):
    items: list[AttachmentRead]
