"""M4 schema: daily_burndown_points, tickets.external_ref, system_maintenance_runs, app_errors.

Revision ID: 0005_m4_reports_imp_diag
Revises: 0004_m3_sprints_slack_outbox
Create Date: 2026-12-22 12:15:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_m4_reports_imp_diag"
down_revision: str | None = "0004_m3_sprints_slack_outbox"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "daily_burndown_points",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sprint_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("point_date", sa.Date(), nullable=False),
        sa.Column("total_points", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("remaining_points", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("completed_points", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("total_tickets", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("remaining_tickets", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("scope_added_points", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("scope_removed_points", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("total_points >= 0", name="ck_daily_burndown_total_points_nonneg"),
        sa.CheckConstraint("remaining_points >= 0", name="ck_daily_burndown_remaining_points_nonneg"),
        sa.CheckConstraint("completed_points >= 0", name="ck_daily_burndown_completed_points_nonneg"),
        sa.CheckConstraint("total_tickets >= 0", name="ck_daily_burndown_total_tickets_nonneg"),
        sa.CheckConstraint("remaining_tickets >= 0", name="ck_daily_burndown_remaining_tickets_nonneg"),
        sa.CheckConstraint("scope_added_points >= 0", name="ck_daily_burndown_added_nonneg"),
        sa.CheckConstraint("scope_removed_points >= 0", name="ck_daily_burndown_removed_nonneg"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sprint_id"], ["sprints.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sprint_id", "point_date", name="uq_daily_burndown_sprint_date"),
    )
    op.create_index(
        "idx_daily_burndown_project_sprint",
        "daily_burndown_points",
        ["project_id", "sprint_id", "point_date"],
        unique=False,
    )

    op.add_column("tickets", sa.Column("external_ref", sa.String(length=255), nullable=True))
    op.create_index(
        "uq_tickets_project_external_ref",
        "tickets",
        ["project_id", "external_ref"],
        unique=True,
        postgresql_where=sa.text("external_ref IS NOT NULL AND deleted_at IS NULL"),
    )

    op.create_table(
        "system_maintenance_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=True),
        sa.Column("artifact_path", sa.Text(), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column(
            "details_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "run_type IN ('BACKUP','RESTORE_VERIFY','DEPLOY','ROLLBACK','WORKER_HEARTBEAT')",
            name="ck_system_maintenance_runs_type",
        ),
        sa.CheckConstraint(
            "status IN ('RUNNING','SUCCESS','FAILED')",
            name="ck_system_maintenance_runs_status",
        ),
        sa.CheckConstraint(
            "size_bytes IS NULL OR size_bytes >= 0",
            name="ck_system_maintenance_runs_size_nonneg",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_system_maintenance_runs_type_started",
        "system_maintenance_runs",
        ["run_type", "started_at"],
        unique=False,
    )

    op.create_table(
        "app_errors",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("route", sa.String(length=255), nullable=False),
        sa.Column("error_type", sa.String(length=120), nullable=False),
        sa.Column("message_redacted", sa.Text(), nullable=False),
        sa.Column("occurrences", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("last_request_id", sa.String(length=64), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("occurrences >= 1", name="ck_app_errors_occurrences_pos"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("fingerprint", name="uq_app_errors_fingerprint"),
    )
    op.create_index("idx_app_errors_last_seen", "app_errors", ["last_seen_at"], unique=False)


def downgrade() -> None:
    op.drop_index("idx_app_errors_last_seen", table_name="app_errors")
    op.drop_table("app_errors")

    op.drop_index("idx_system_maintenance_runs_type_started", table_name="system_maintenance_runs")
    op.drop_table("system_maintenance_runs")

    op.drop_index("uq_tickets_project_external_ref", table_name="tickets")
    op.drop_column("tickets", "external_ref")

    op.drop_index("idx_daily_burndown_project_sprint", table_name="daily_burndown_points")
    op.drop_table("daily_burndown_points")
