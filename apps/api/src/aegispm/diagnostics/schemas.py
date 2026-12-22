"""Pydantic schemas for Admin Diagnostics (`REQ-079`)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class WorkerHealthRead(BaseModel):
    status: str  # healthy | stale | unknown
    last_heartbeat_at: datetime | None
    age_seconds: float | None
    details: dict[str, Any]


class SlackGlobalHealthRead(BaseModel):
    mode: str
    bot_token_configured: bool
    app_token_configured: bool
    active_bindings: int
    degraded_bindings_count: int


class OutboxQueueHealthRead(BaseModel):
    pending: int
    retrying: int
    dlq: int
    config_error: int
    sent_last_24h: int


class DegradedBindingRead(BaseModel):
    project_id: uuid.UUID
    project_key: str
    project_name: str
    slack_channel_id: str
    slack_channel_name: str
    status: str
    last_error: str | None


class StorageTelemetryRead(BaseModel):
    path: str
    total_bytes: int
    used_bytes: int
    free_bytes: int
    used_pct: float
    status: str  # ok | warning | critical


class MaintenanceRunRead(BaseModel):
    id: uuid.UUID
    run_type: str
    status: str
    label: str | None
    artifact_path: str | None
    size_bytes: int | None
    started_at: datetime
    completed_at: datetime | None
    details_json: dict[str, Any]


class AppErrorRead(BaseModel):
    id: uuid.UUID
    fingerprint: str
    route: str
    error_type: str
    message_redacted: str
    occurrences: int
    last_request_id: str | None
    first_seen_at: datetime
    last_seen_at: datetime


class DiagnosticsResponse(BaseModel):
    app_version: str
    git_sha: str
    uptime_seconds: float
    db_status: str
    db_latency_ms: float
    schema_revision: str | None
    worker: WorkerHealthRead
    slack: SlackGlobalHealthRead
    outbox: OutboxQueueHealthRead
    degraded_bindings: list[DegradedBindingRead]
    storage: StorageTelemetryRead
    last_backup: MaintenanceRunRead | None
    last_restore_verify: MaintenanceRunRead | None
    backup_stale: bool
    recent_errors: list[AppErrorRead]
