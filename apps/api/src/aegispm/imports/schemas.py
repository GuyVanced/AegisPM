"""Pydantic schemas for CSV, Jira CSV, and Trello JSON backlog importer."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ImportFormat = Literal["aegis-csv", "jira-csv", "trello-json"]


class ImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: ImportFormat
    content: str = Field(min_length=1, max_length=2_000_000)
    status_map: dict[str, str] = Field(default_factory=dict)
    default_type: Literal["EPIC", "STORY", "TASK", "BUG", "DESIGN", "OPS"] = "TASK"


class ImportRowError(BaseModel):
    row_number: int
    field: str
    message: str
    external_ref: str | None = None


class ImportRowPreview(BaseModel):
    row_number: int
    external_ref: str | None
    title: str
    type: str
    status_key: str
    priority: str
    assignee_email: str | None
    story_points: int | None
    due_date: date | None
    action: Literal["CREATE", "SKIP_DUPLICATE", "ERROR"]


class ImportDryRunResponse(BaseModel):
    project_key: str
    format: ImportFormat
    total_rows: int
    valid_count: int
    duplicate_count: int
    error_count: int
    unmapped_assignees: list[str]
    errors: list[ImportRowError]
    preview: list[ImportRowPreview]


class ImportExecuteResponse(BaseModel):
    project_key: str
    format: ImportFormat
    created_count: int
    skipped_duplicate_count: int
    error_count: int
    created_keys: list[str]
    errors: list[ImportRowError]
    slack_suppressed: bool = True
