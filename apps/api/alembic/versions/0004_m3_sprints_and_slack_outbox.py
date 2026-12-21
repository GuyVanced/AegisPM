"""M3 schema: sprints, scope events, sprint snapshots, ticket sprint fields, Slack isolation & outbox.

Revision ID: 0004_m3_sprints_slack_outbox
Revises: 0003_m2_tickets_attachments
Create Date: 2026-12-21 10:30:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_m3_sprints_slack_outbox"
down_revision: str | None = "0003_m2_tickets_attachments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sprints",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("goal", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'PLANNED'"), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("capacity_points", sa.Integer(), nullable=True),
        sa.Column("committed_points", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('PLANNED','ACTIVE','COMPLETED','ARCHIVED')",
            name="ck_sprints_status",
        ),
        sa.CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="ck_sprints_date_range",
        ),
        sa.CheckConstraint(
            "capacity_points IS NULL OR capacity_points >= 0",
            name="ck_sprints_capacity_nonneg",
        ),
        sa.CheckConstraint("committed_points >= 0", name="ck_sprints_committed_nonneg"),
        sa.CheckConstraint("version >= 1", name="ck_sprints_version_pos"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_sprints_one_active_per_project",
        "sprints",
        ["project_id"],
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )
    op.create_index("idx_sprints_project_status", "sprints", ["project_id", "status"], unique=False)

    op.add_column("tickets", sa.Column("sprint_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column(
        "tickets",
        sa.Column("rollover_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.create_foreign_key(
        "fk_tickets_sprint_id_sprints",
        "tickets",
        "sprints",
        ["sprint_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_tickets_rollover_count_nonneg",
        "tickets",
        "rollover_count >= 0",
    )
    op.create_index(
        "idx_tickets_project_sprint_rank",
        "tickets",
        ["project_id", "sprint_id", "rank"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "sprint_scope_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sprint_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("change_type", sa.String(length=16), nullable=False),
        sa.Column("story_points_at_change", sa.Integer(), nullable=True),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "change_type IN ('ADDED','REMOVED')",
            name="ck_sprint_scope_events_type",
        ),
        sa.CheckConstraint(
            "story_points_at_change IS NULL OR story_points_at_change >= 0",
            name="ck_sprint_scope_events_points_nonneg",
        ),
        sa.ForeignKeyConstraint(["sprint_id"], ["sprints.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_sprint_scope_events_sprint_created",
        "sprint_scope_events",
        ["sprint_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "sprint_report_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sprint_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("snapshot_date", sa.Date(), nullable=False),
        sa.Column("total_points", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("completed_points", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("scope_added_points", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("scope_removed_points", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "metrics_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("total_points >= 0", name="ck_sprint_report_snapshots_total_nonneg"),
        sa.CheckConstraint("completed_points >= 0", name="ck_sprint_report_snapshots_completed_nonneg"),
        sa.CheckConstraint("scope_added_points >= 0", name="ck_sprint_report_snapshots_added_nonneg"),
        sa.CheckConstraint("scope_removed_points >= 0", name="ck_sprint_report_snapshots_removed_nonneg"),
        sa.ForeignKeyConstraint(["sprint_id"], ["sprints.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sprint_id", name="uq_sprint_report_snapshots_sprint"),
    )
    op.create_index(
        "idx_sprint_report_snapshots_project_date",
        "sprint_report_snapshots",
        ["project_id", "snapshot_date"],
        unique=False,
    )

    op.create_table(
        "project_slack_bindings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("slack_channel_id", sa.String(length=64), nullable=False),
        sa.Column("slack_channel_name", sa.String(length=120), server_default=sa.text("''"), nullable=False),
        sa.Column("is_private", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("allow_public_channel", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'ACTIVE'"), nullable=False),
        sa.Column("override_bot_token_enc", sa.Text(), nullable=True),
        sa.Column("override_token_fingerprint", sa.String(length=32), nullable=True),
        sa.Column(
            "quiet_hours_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "digest_time_local", sa.String(length=5), server_default=sa.text("'09:15'"), nullable=False
        ),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('ACTIVE','DEGRADED','DISABLED')",
            name="ck_project_slack_bindings_status",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_active_slack_channel",
        "project_slack_bindings",
        ["slack_channel_id"],
        unique=True,
        postgresql_where=sa.text("status <> 'DISABLED'"),
    )
    op.create_index(
        "idx_project_slack_bindings_project",
        "project_slack_bindings",
        ["project_id", "status"],
        unique=False,
    )

    op.create_table(
        "notification_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("binding_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "filter_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "delivery_mode", sa.String(length=16), server_default=sa.text("'REALTIME'"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "delivery_mode IN ('REALTIME','DIGEST')",
            name="ck_notification_rules_delivery_mode",
        ),
        sa.ForeignKeyConstraint(["binding_id"], ["project_slack_bindings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("binding_id", "event_type", name="uq_notification_rules_binding_event"),
    )

    op.create_table(
        "notification_outbox",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("binding_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("channel_type", sa.String(length=16), server_default=sa.text("'slack'"), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("dedupe_key", sa.String(length=255), nullable=False),
        sa.Column("payload_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'PENDING'"), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "next_attempt_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("locked_by", sa.String(length=120), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "channel_type IN ('slack','in_app','email','webhook')",
            name="ck_notification_outbox_channel_type",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING','PROCESSING','SENT','RETRYING','DLQ','CONFIG_ERROR')",
            name="ck_notification_outbox_status",
        ),
        sa.CheckConstraint("attempts >= 0", name="ck_notification_outbox_attempts_nonneg"),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["binding_id"], ["project_slack_bindings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dedupe_key", name="uq_notification_outbox_dedupe_key"),
    )
    op.create_index(
        "idx_notification_outbox_poll",
        "notification_outbox",
        ["next_attempt_at"],
        unique=False,
        postgresql_where=sa.text("status IN ('PENDING', 'RETRYING')"),
    )
    op.create_index(
        "idx_notification_outbox_project_status",
        "notification_outbox",
        ["project_id", "status", "created_at"],
        unique=False,
    )

    op.create_table(
        "notification_deliveries",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("outbox_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("binding_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("provider_message_ts", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("attempt_number >= 1", name="ck_notification_deliveries_attempt_pos"),
        sa.CheckConstraint(
            "status IN ('SENT','RETRYING','DLQ','CONFIG_ERROR')",
            name="ck_notification_deliveries_status",
        ),
        sa.CheckConstraint(
            "latency_ms IS NULL OR latency_ms >= 0",
            name="ck_notification_deliveries_latency_nonneg",
        ),
        sa.ForeignKeyConstraint(["outbox_id"], ["notification_outbox.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["binding_id"], ["project_slack_bindings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_notification_deliveries_project_created",
        "notification_deliveries",
        ["project_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "idx_notification_deliveries_outbox",
        "notification_deliveries",
        ["outbox_id", "attempt_number"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_notification_deliveries_outbox", table_name="notification_deliveries")
    op.drop_index("idx_notification_deliveries_project_created", table_name="notification_deliveries")
    op.drop_table("notification_deliveries")

    op.drop_index("idx_notification_outbox_project_status", table_name="notification_outbox")
    op.drop_index("idx_notification_outbox_poll", table_name="notification_outbox")
    op.drop_table("notification_outbox")

    op.drop_table("notification_rules")

    op.drop_index("idx_project_slack_bindings_project", table_name="project_slack_bindings")
    op.drop_index("uq_active_slack_channel", table_name="project_slack_bindings")
    op.drop_table("project_slack_bindings")

    op.drop_index("idx_sprint_report_snapshots_project_date", table_name="sprint_report_snapshots")
    op.drop_table("sprint_report_snapshots")

    op.drop_index("idx_sprint_scope_events_sprint_created", table_name="sprint_scope_events")
    op.drop_table("sprint_scope_events")

    op.drop_index("idx_tickets_project_sprint_rank", table_name="tickets")
    op.drop_constraint("ck_tickets_rollover_count_nonneg", "tickets", type_="check")
    op.drop_constraint("fk_tickets_sprint_id_sprints", "tickets", type_="foreignkey")
    op.drop_column("tickets", "rollover_count")
    op.drop_column("tickets", "sprint_id")

    op.drop_index("idx_sprints_project_status", table_name="sprints")
    op.drop_index("uq_sprints_one_active_per_project", table_name="sprints")
    op.drop_table("sprints")
