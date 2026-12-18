"""Projects Pydantic schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TemplateType = Literal["SOFTWARE_SCRUM", "SOFTWARE_KANBAN", "DESIGN_REVIEW", "GENERAL_OPS"]
LabelColorToken = Literal["slate", "cobalt", "amber", "crimson", "emerald", "sky"]


class ProjectCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=r"^[A-Z][A-Z0-9]{1,7}$")
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    template_type: TemplateType = "SOFTWARE_SCRUM"
    auditor_visible: bool = False
    is_demo: bool = False


class ProjectSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    sprints_enabled: bool | None = None
    qa_gate_enabled: bool | None = None
    auditor_visible: bool | None = None
    default_assignee_id: uuid.UUID | None = None


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    key: str
    name: str
    description: str | None
    template_type: str
    visibility: str
    status: str
    sprints_enabled: bool
    qa_gate_enabled: bool
    auditor_visible: bool
    is_demo: bool
    default_assignee_id: uuid.UUID | None
    lead_user_id: uuid.UUID | None
    created_at: datetime
    archived_at: datetime | None


class WorkflowStatusRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status_key: str
    display_name: str
    category: str
    position: int
    wip_limit: int | None


class LabelCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    color_token: LabelColorToken = "slate"  # noqa: S105


class LabelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    color_token: str
    created_at: datetime


class ProjectOverviewResponse(BaseModel):
    project: ProjectRead
    permissions: dict[str, bool]
    statuses: list[WorkflowStatusRead]
    member_count: int
    labels: list[LabelRead]
    my_role: str | None
