"""Reports ORM models (sprint_report_snapshots)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from aegispm.shared.db import Base
from aegispm.shared.ids import new_uuid7


class SprintReportSnapshot(Base):
    __tablename__ = "sprint_report_snapshots"
    __table_args__ = (
        UniqueConstraint("sprint_id", name="uq_sprint_report_snapshots_sprint"),
        CheckConstraint("total_points >= 0", name="ck_sprint_report_snapshots_total_nonneg"),
        CheckConstraint("completed_points >= 0", name="ck_sprint_report_snapshots_completed_nonneg"),
        CheckConstraint("scope_added_points >= 0", name="ck_sprint_report_snapshots_added_nonneg"),
        CheckConstraint("scope_removed_points >= 0", name="ck_sprint_report_snapshots_removed_nonneg"),
        Index("idx_sprint_report_snapshots_project_date", "project_id", "snapshot_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid7)
    sprint_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sprints.id", ondelete="RESTRICT"), nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    completed_points: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    scope_added_points: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    scope_removed_points: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    metrics_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
