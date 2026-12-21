"""Pydantic schemas for Global Search, Saved Views, and My Work APIs."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SavedViewScope = Literal["PERSONAL", "PROJECT"]

ALLOWED_VIEW_QUERY_KEYS: frozenset[str] = frozenset(
    {
        "status",
        "priority",
        "type",
        "assignee_id",
        "unassigned",
        "label_id",
        "epic_id",
        "parent_ticket_id",
        "top_level_only",
        "q",
        "sort",
        "order",
        "group_by",
    }
)


class SearchTicketItem(BaseModel):
    id: uuid.UUID
    key: str
    project_id: uuid.UUID
    project_key: str
    project_name: str
    type: str
    title: str
    status_key: str
    priority: str
    assignee_id: uuid.UUID | None
    due_date: date | None
    updated_at: datetime
    score: float
    snippet: str | None = None


class SearchFacets(BaseModel):
    by_project: dict[str, int] = Field(default_factory=dict)
    by_status: dict[str, int] = Field(default_factory=dict)
    by_priority: dict[str, int] = Field(default_factory=dict)


class SearchResponse(BaseModel):
    query: str
    items: list[SearchTicketItem]
    total_count: int
    next_cursor: str | None = None
    facets: SearchFacets


class SavedViewCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scope: SavedViewScope = "PERSONAL"
    query_params: dict[str, str | list[str] | bool | int | None] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Saved view name must not be blank.")
        return trimmed

    @field_validator("query_params")
    @classmethod
    def _validate_query_params(
        cls,
        value: dict[str, str | list[str] | bool | int | None],
    ) -> dict[str, str | list[str] | bool | int | None]:
        unknown = sorted(k for k in value if k not in ALLOWED_VIEW_QUERY_KEYS)
        if unknown:
            raise ValueError(f"Unsupported saved view query parameters: {', '.join(unknown)}")
        return value


class SavedViewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    owner_user_id: uuid.UUID
    name: str
    scope: str
    query_params: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class SavedViewListResponse(BaseModel):
    items: list[SavedViewRead]
    total_count: int


class MyWorkTicketItem(BaseModel):
    id: uuid.UUID
    key: str
    project_id: uuid.UUID
    project_key: str
    project_name: str
    type: str
    title: str
    status_key: str
    priority: str
    assignee_id: uuid.UUID | None
    due_date: date | None
    is_overdue: bool
    blocker_reason: str | None
    updated_at: datetime
    is_watching: bool


class MyWorkSummary(BaseModel):
    urgent_or_blocked_count: int
    assigned_active_count: int
    watched_count: int
    overdue_count: int
    unread_mentions_count: int
    unread_notifications_count: int


class MyWorkResponse(BaseModel):
    urgent_or_blocked: list[MyWorkTicketItem]
    assigned_active: list[MyWorkTicketItem]
    watched: list[MyWorkTicketItem]
    summary: MyWorkSummary
