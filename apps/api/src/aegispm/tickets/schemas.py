"""Tickets Pydantic schemas (CRUD, optimistic concurrency, subtasks, labels, LexoRank)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from aegispm.projects.schemas import LabelRead

TicketType = Literal["EPIC", "STORY", "TASK", "BUG", "DESIGN", "OPS"]
TicketPriority = Literal["URGENT", "HIGH", "MEDIUM", "LOW"]
TicketSortField = Literal["rank", "created_at", "updated_at", "priority", "due_date", "ticket_number"]
SortOrder = Literal["asc", "desc"]
BulkLabelMode = Literal["replace", "add", "remove"]


def _clean_required_title(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Title must not be blank.")
    return cleaned


class SubtaskSummary(BaseModel):
    total: int = 0
    completed: int = 0
    in_progress: int = 0
    blocked: int = 0
    percent_complete: int = 0


class TicketSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    type: str
    title: str
    status_key: str
    priority: str
    assignee_id: uuid.UUID | None
    story_points: int | None
    due_date: date | None
    rank: str
    version: int


class TicketRead(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    project_key: str
    ticket_number: int
    key: str
    type: str
    title: str
    description_md: str
    status_key: str
    priority: str
    assignee_id: uuid.UUID | None
    reporter_id: uuid.UUID
    epic_id: uuid.UUID | None
    parent_ticket_id: uuid.UUID | None
    sprint_id: uuid.UUID | None
    story_points: int | None
    rollover_count: int
    due_date: date | None
    rank: str
    blocker_reason: str | None
    resolution: str | None
    started_at: datetime | None
    completed_at: datetime | None
    blocked_since: datetime | None
    blocked_duration_sec: int
    version: int
    created_at: datetime
    updated_at: datetime
    labels: list[LabelRead]
    subtask_summary: SubtaskSummary
    watcher_count: int
    is_watching: bool


class TicketDetailResponse(TicketRead):
    subtasks: list[TicketSummaryRead]


class TicketListResponse(BaseModel):
    items: list[TicketRead]
    next_cursor: str | None
    total_count: int
    total_estimate: int


class TicketCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    description_md: str = Field(default="", max_length=100_000)
    type: TicketType = "TASK"
    priority: TicketPriority = "MEDIUM"
    status_key: str | None = Field(default=None, min_length=1, max_length=32)
    assignee_id: uuid.UUID | None = None
    epic_id: uuid.UUID | None = None
    parent_ticket_id: uuid.UUID | None = None
    sprint_id: uuid.UUID | None = None
    story_points: int | None = Field(default=None, ge=0, le=1000)
    due_date: date | None = None
    label_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)
    before_ticket_key: str | None = Field(default=None, max_length=24)
    after_ticket_key: str | None = Field(default=None, max_length=24)

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str) -> str:
        return _clean_required_title(value)


class SubtaskCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    description_md: str = Field(default="", max_length=100_000)
    type: TicketType = "TASK"
    priority: TicketPriority = "MEDIUM"
    status_key: str | None = Field(default=None, min_length=1, max_length=32)
    assignee_id: uuid.UUID | None = None
    story_points: int | None = Field(default=None, ge=0, le=1000)
    due_date: date | None = None
    label_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str) -> str:
        return _clean_required_title(value)


class TicketUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int | None = Field(default=None, ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description_md: str | None = Field(default=None, max_length=100_000)
    type: TicketType | None = None
    priority: TicketPriority | None = None
    assignee_id: uuid.UUID | None = None
    epic_id: uuid.UUID | None = None
    parent_ticket_id: uuid.UUID | None = None
    sprint_id: uuid.UUID | None = None
    story_points: int | None = Field(default=None, ge=0, le=1000)
    due_date: date | None = None
    label_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)
    before_ticket_key: str | None = Field(default=None, max_length=24)
    after_ticket_key: str | None = Field(default=None, max_length=24)

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_required_title(value)


class TicketTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to_status: str = Field(min_length=1, max_length=32)
    version: int | None = Field(default=None, ge=1)
    blocker_reason: str | None = Field(default=None, max_length=2000)
    resolution: str | None = Field(default=None, max_length=64)
    reason: str | None = Field(default=None, max_length=2000)
    fast_close: bool = False
    override_unfinished_subtasks: bool = False


class TicketTransitionResponse(TicketDetailResponse):
    warnings: list[str] = Field(default_factory=list)


class AllowedTransitionRead(BaseModel):
    to_status: str
    requires_blocker_reason: bool = False
    requires_resolution: bool = False
    requires_reason: bool = False
    requires_fast_close: bool = False


class AllowedTransitionsResponse(BaseModel):
    current_status: str
    transitions: list[AllowedTransitionRead]


class TicketBulkMutateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_keys: list[str] = Field(min_length=1, max_length=100)
    status_key: str | None = Field(default=None, min_length=1, max_length=32)
    blocker_reason: str | None = Field(default=None, max_length=2000)
    resolution: str | None = Field(default=None, max_length=64)
    reason: str | None = Field(default=None, max_length=2000)
    fast_close: bool = False
    override_unfinished_subtasks: bool = False
    assignee_id: uuid.UUID | None = None
    sprint_id: uuid.UUID | None = None
    priority: TicketPriority | None = None
    label_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)
    label_mode: BulkLabelMode = "replace"


class BulkTicketFailure(BaseModel):
    ticket_key: str
    code: str
    reason: str
    status: int = 422


class TicketBulkMutateResponse(BaseModel):
    succeeded: list[TicketRead]
    succeeded_keys: list[str]
    failures: list[BulkTicketFailure]
    total_requested: int
    succeeded_count: int
    failed_count: int
