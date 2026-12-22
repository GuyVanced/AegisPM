"""Admin Diagnostics, DB worker heartbeat, maintenance run, and redacted error services."""

from __future__ import annotations

import hashlib
import shutil
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.diagnostics.schemas import (
    AppErrorRead,
    DegradedBindingRead,
    DiagnosticsResponse,
    MaintenanceRunRead,
    OutboxQueueHealthRead,
    SlackGlobalHealthRead,
    StorageTelemetryRead,
    WorkerHealthRead,
)
from aegispm.notifications.models import NotificationOutbox, ProjectSlackBinding
from aegispm.projects.models import Project
from aegispm.shared.config import get_settings
from aegispm.shared.metrics import process_uptime_seconds, redact_error_message
from aegispm.shared.models import AppError, SystemMaintenanceRun


async def record_app_error(
    session: AsyncSession,
    *,
    route: str,
    error_type: str,
    message: str,
    request_id: str | None = None,
) -> AppError:
    """Record or increment a deduplicated, secret-redacted application error."""
    redacted = redact_error_message(message)
    fp_raw = f"{route}|{error_type}|{redacted[:120]}".encode()
    fingerprint = hashlib.sha256(fp_raw).hexdigest()
    now = datetime.now(UTC)

    existing = await session.scalar(select(AppError).where(AppError.fingerprint == fingerprint))
    if existing is not None:
        existing.occurrences += 1
        existing.last_seen_at = now
        existing.last_request_id = request_id
        existing.message_redacted = redacted
        await session.flush()
        return existing

    err = AppError(
        fingerprint=fingerprint,
        route=route[:255],
        error_type=error_type[:120],
        message_redacted=redacted,
        occurrences=1,
        last_request_id=request_id,
        first_seen_at=now,
        last_seen_at=now,
    )
    session.add(err)
    await session.flush()
    return err


async def upsert_worker_heartbeat(
    session: AsyncSession,
    *,
    worker_id: str = "primary-worker",
    details: dict[str, Any] | None = None,
) -> SystemMaintenanceRun:
    """Update the persistent DB heartbeat row so the API sees live worker health."""
    now = datetime.now(UTC)
    existing = await session.scalar(
        select(SystemMaintenanceRun)
        .where(
            SystemMaintenanceRun.run_type == "WORKER_HEARTBEAT",
            SystemMaintenanceRun.label == worker_id,
        )
        .order_by(SystemMaintenanceRun.started_at.desc())
        .limit(1)
    )
    if existing is None:
        existing = SystemMaintenanceRun(
            run_type="WORKER_HEARTBEAT",
            status="SUCCESS",
            label=worker_id,
            details_json=details or {},
            started_at=now,
            completed_at=now,
        )
        session.add(existing)
    else:
        existing.status = "SUCCESS"
        existing.completed_at = now
        existing.started_at = now
        existing.details_json = details or {}
    await session.flush()
    return existing


async def record_maintenance_run(
    session: AsyncSession,
    *,
    run_type: str,
    status: str,
    label: str | None = None,
    artifact_path: str | None = None,
    size_bytes: int | None = None,
    details: dict[str, Any] | None = None,
) -> SystemMaintenanceRun:
    now = datetime.now(UTC)
    run = SystemMaintenanceRun(
        run_type=run_type,
        status=status,
        label=label,
        artifact_path=artifact_path,
        size_bytes=size_bytes,
        details_json=details or {},
        started_at=now,
        completed_at=now if status in {"SUCCESS", "FAILED"} else None,
    )
    session.add(run)
    await session.flush()
    return run


def _read_storage_telemetry(target_path: str) -> StorageTelemetryRead:
    import pathlib

    p = pathlib.Path(target_path)
    probe = p if p.exists() else p.parent
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    usage = shutil.disk_usage(str(probe))
    pct = round((usage.used / usage.total) * 100.0, 1) if usage.total > 0 else 0.0
    status = "critical" if pct >= 85.0 else ("warning" if pct >= 75.0 else "ok")
    return StorageTelemetryRead(
        path=target_path,
        total_bytes=usage.total,
        used_bytes=usage.used,
        free_bytes=usage.free,
        used_pct=pct,
        status=status,
    )


async def get_outbox_counts(session: AsyncSession) -> tuple[dict[str, int], int]:
    rows = (
        await session.execute(
            select(NotificationOutbox.status, func.count()).group_by(NotificationOutbox.status)
        )
    ).all()
    counts = {str(st).lower(): int(cnt) for st, cnt in rows}
    cutoff_24h = datetime.now(UTC) - timedelta(hours=24)
    sent_24h = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(NotificationOutbox)
                .where(NotificationOutbox.status == "SENT", NotificationOutbox.updated_at >= cutoff_24h)
            )
        )
        or 0
    )
    return counts, sent_24h


async def get_admin_diagnostics(session: AsyncSession, *, org_id: uuid.UUID) -> DiagnosticsResponse:
    settings = get_settings()
    now = datetime.now(UTC)

    # DB latency & Alembic revision
    t0 = time.perf_counter()
    await session.execute(text("SELECT 1"))
    db_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    rev_res = await session.execute(text("SELECT version_num FROM alembic_version LIMIT 1"))
    schema_rev = rev_res.scalar_one_or_none()

    # Worker heartbeat (< 30s -> healthy)
    hb = await session.scalar(
        select(SystemMaintenanceRun)
        .where(SystemMaintenanceRun.run_type == "WORKER_HEARTBEAT")
        .order_by(SystemMaintenanceRun.completed_at.desc().nullslast())
        .limit(1)
    )
    if hb is None or hb.completed_at is None:
        worker_health = WorkerHealthRead(
            status="unknown",
            last_heartbeat_at=None,
            age_seconds=None,
            details={},
        )
    else:
        age = round(max(0.0, (now - hb.completed_at).total_seconds()), 1)
        worker_health = WorkerHealthRead(
            status="healthy" if age <= 30.0 else "stale",
            last_heartbeat_at=hb.completed_at,
            age_seconds=age,
            details=hb.details_json or {},
        )

    # Slack bindings & degraded list
    binding_rows = (
        await session.execute(
            select(ProjectSlackBinding, Project)
            .join(Project, Project.id == ProjectSlackBinding.project_id)
            .where(Project.org_id == org_id, ProjectSlackBinding.status != "DISABLED")
            .order_by(Project.key.asc())
        )
    ).all()
    active_bindings = sum(1 for b, _ in binding_rows if b.status == "ACTIVE")
    degraded: list[DegradedBindingRead] = []
    for binding, proj in binding_rows:
        if binding.status == "DEGRADED":
            latest_err = await session.scalar(
                select(NotificationOutbox.last_error)
                .where(
                    NotificationOutbox.binding_id == binding.id,
                    NotificationOutbox.last_error.is_not(None),
                )
                .order_by(NotificationOutbox.updated_at.desc())
                .limit(1)
            )
            degraded.append(
                DegradedBindingRead(
                    project_id=proj.id,
                    project_key=proj.key,
                    project_name=proj.name,
                    slack_channel_id=binding.slack_channel_id,
                    slack_channel_name=binding.slack_channel_name,
                    status=binding.status,
                    last_error=latest_err or "Channel verification required",
                )
            )

    slack_health = SlackGlobalHealthRead(
        mode=settings.slack_mode,
        bot_token_configured=bool(settings.slack_bot_token.strip()),
        app_token_configured=bool(settings.slack_app_token.strip()),
        active_bindings=active_bindings,
        degraded_bindings_count=len(degraded),
    )

    outbox_counts, sent_24h = await get_outbox_counts(session)
    outbox = OutboxQueueHealthRead(
        pending=outbox_counts.get("pending", 0),
        retrying=outbox_counts.get("retrying", 0),
        dlq=outbox_counts.get("dlq", 0),
        config_error=outbox_counts.get("config_error", 0),
        sent_last_24h=sent_24h,
    )

    last_backup_row = await session.scalar(
        select(SystemMaintenanceRun)
        .where(SystemMaintenanceRun.run_type == "BACKUP")
        .order_by(SystemMaintenanceRun.started_at.desc())
        .limit(1)
    )
    last_restore_row = await session.scalar(
        select(SystemMaintenanceRun)
        .where(SystemMaintenanceRun.run_type == "RESTORE_VERIFY")
        .order_by(SystemMaintenanceRun.started_at.desc())
        .limit(1)
    )

    def _to_run(row: SystemMaintenanceRun | None) -> MaintenanceRunRead | None:
        if row is None:
            return None
        return MaintenanceRunRead(
            id=row.id,
            run_type=row.run_type,
            status=row.status,
            label=row.label,
            artifact_path=row.artifact_path,
            size_bytes=row.size_bytes,
            started_at=row.started_at,
            completed_at=row.completed_at,
            details_json=row.details_json or {},
        )

    backup_stale = True
    if last_backup_row and last_backup_row.status == "SUCCESS" and last_backup_row.completed_at:
        backup_stale = (now - last_backup_row.completed_at) > timedelta(hours=26)

    err_rows = (
        await session.scalars(select(AppError).order_by(AppError.last_seen_at.desc()).limit(10))
    ).all()
    recent_errors = [
        AppErrorRead(
            id=e.id,
            fingerprint=e.fingerprint,
            route=e.route,
            error_type=e.error_type,
            message_redacted=e.message_redacted,
            occurrences=e.occurrences,
            last_request_id=e.last_request_id,
            first_seen_at=e.first_seen_at,
            last_seen_at=e.last_seen_at,
        )
        for e in err_rows
    ]

    return DiagnosticsResponse(
        app_version=settings.app_version,
        git_sha=settings.app_git_sha,
        uptime_seconds=process_uptime_seconds(),
        db_status="ok",
        db_latency_ms=db_ms,
        schema_revision=str(schema_rev) if schema_rev else None,
        worker=worker_health,
        slack=slack_health,
        outbox=outbox,
        degraded_bindings=degraded,
        storage=_read_storage_telemetry(str(settings.blob_storage_dir)),
        last_backup=_to_run(last_backup_row),
        last_restore_verify=_to_run(last_restore_row),
        backup_stale=backup_stale,
        recent_errors=recent_errors,
    )
