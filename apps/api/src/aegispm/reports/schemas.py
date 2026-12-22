"""Pydantic schemas for M4 Reports, Portfolio, and Exports."""

from __future__ import annotations

import uuid
from datetime import date

from pydantic import BaseModel


class BurndownPointRead(BaseModel):
    point_date: date
    ideal_points: float
    remaining_points: int
    completed_points: int
    total_points: int
    remaining_tickets: int
    total_tickets: int
    scope_added_points: int
    scope_removed_points: int


class BurndownScopeMarker(BaseModel):
    event_date: date
    change_type: str
    ticket_key: str
    story_points: int


class SprintBurndownResponse(BaseModel):
    project_key: str
    sprint_id: uuid.UUID | None
    sprint_name: str | None
    sprint_status: str | None
    start_date: date | None
    end_date: date | None
    committed_points: int
    points: list[BurndownPointRead]
    scope_markers: list[BurndownScopeMarker]


class VelocitySprintBar(BaseModel):
    sprint_id: uuid.UUID
    sprint_name: str
    snapshot_date: date
    committed_points: int
    completed_points: int
    scope_added_points: int
    scope_removed_points: int
    rollover_count: int


class SprintVelocityResponse(BaseModel):
    project_key: str
    sprints: list[VelocitySprintBar]
    average_committed_points: float
    average_completed_points: float
    completion_rate_pct: float


class AgingTicketRead(BaseModel):
    ticket_id: uuid.UUID
    key: str
    title: str
    status_key: str
    priority: str
    assignee_name: str | None
    days_in_status: float
    is_blocked: bool


class StatusAgingBucket(BaseModel):
    status_key: str
    ticket_count: int
    avg_days: float
    max_days: float


class CycleTimeReportResponse(BaseModel):
    project_key: str
    window_days: int
    aging_threshold_days: int
    sample_size: int
    median_days: float
    p85_days: float
    status_buckets: list[StatusAgingBucket]
    stuck_tickets: list[AgingTicketRead]


class WorkloadMemberRow(BaseModel):
    user_id: uuid.UUID | None
    display_name: str
    email: str | None
    role: str | None
    active_tickets: int
    in_progress_tickets: int
    blocked_tickets: int
    story_points: int
    overloaded: bool


class WorkloadReportResponse(BaseModel):
    project_key: str
    overload_ticket_threshold: int
    overload_points_threshold: int
    members: list[WorkloadMemberRow]


class PortfolioProjectSummary(BaseModel):
    project_id: uuid.UUID
    project_key: str
    project_name: str
    template_type: str
    sprints_enabled: bool
    total_active_tickets: int
    todo_count: int
    in_progress_count: int
    blocked_count: int
    in_review_count: int
    done_count: int
    overdue_count: int
    active_sprint_name: str | None
    active_sprint_progress_pct: float | None
    slack_status: str


class PortfolioResponse(BaseModel):
    projects: list[PortfolioProjectSummary]
    total_projects: int
    total_active_tickets: int
    total_blocked_tickets: int
    total_overdue_tickets: int
