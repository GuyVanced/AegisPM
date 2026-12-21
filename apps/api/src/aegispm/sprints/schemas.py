"""Pydantic schemas for Sprint lifecycle, planning, scope tracking, and rollover."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SprintStatus = Literal["PLANNED", "ACTIVE", "COMPLETED", "ARCHIVED"]
RolloverDestination = Literal["BACKLOG", "NEXT_SPRINT"]
ScopeChangeType = Literal["ADDED", "REMOVED"]


class SprintCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    goal: str = Field(default="", max_length=2000)
    start_date: date | None = None
    end_date: date | None = None
    capacity_points: int | None = Field(default=None, ge=0)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Sprint name must not be blank.")
        return stripped

    @model_validator(mode="after")
    def _validate_dates(self) -> SprintCreateRequest:
        if self.start_date is not None and self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        return self


class SprintUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    goal: str | None = Field(default=None, max_length=2000)
    start_date: date | None = None
    end_date: date | None = None
    capacity_points: int | None = Field(default=None, ge=0)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped:
            raise ValueError("Sprint name must not be blank.")
        return stripped


class SprintStartRequest(BaseModel):
    start_date: date | None = None
    end_date: date | None = None
    goal: str | None = Field(default=None, max_length=2000)


class SprintCompleteRequest(BaseModel):
    rollover_destination: RolloverDestination
    target_sprint_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _validate_target(self) -> SprintCompleteRequest:
        if self.rollover_destination == "NEXT_SPRINT" and self.target_sprint_id is None:
            raise ValueError("target_sprint_id is required when rollover_destination is NEXT_SPRINT.")
        return self


class SprintTicketAssignRequest(BaseModel):
    ticket_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


class SprintSummaryMetrics(BaseModel):
    total_tickets: int = 0
    completed_tickets: int = 0
    incomplete_tickets: int = 0
    total_points: int = 0
    completed_points: int = 0
    incomplete_points: int = 0
    scope_added_count: int = 0
    scope_removed_count: int = 0


class SprintRead(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    goal: str
    status: str
    start_date: date | None
    end_date: date | None
    capacity_points: int | None
    committed_points: int
    started_at: datetime | None
    completed_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime
    metrics: SprintSummaryMetrics


class SprintListResponse(BaseModel):
    items: list[SprintRead]
    total: int


class SprintSnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sprint_id: uuid.UUID
    project_id: uuid.UUID
    snapshot_date: date
    total_points: int
    completed_points: int
    scope_added_points: int
    scope_removed_points: int
    metrics_json: dict[str, Any]
    created_at: datetime


class SprintCompleteResponse(BaseModel):
    sprint: SprintRead
    snapshot: SprintSnapshotRead
    rolled_over_ticket_count: int
    rolled_over_ticket_keys: list[str]
    rollover_destination: RolloverDestination
    target_sprint_id: uuid.UUID | None


class SprintScopeEventRead(BaseModel):
    id: uuid.UUID
    sprint_id: uuid.UUID
    project_id: uuid.UUID
    ticket_id: uuid.UUID
    ticket_key: str | None
    change_type: str
    story_points_at_change: int | None
    actor_id: uuid.UUID | None
    created_at: datetime


class SprintScopeEventListResponse(BaseModel):
    items: list[SprintScopeEventRead]
