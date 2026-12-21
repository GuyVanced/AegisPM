"""M2 schema: tickets, counters, labels, links, watchers, comments, saved views, attachments, notifications, idempotency.

Revision ID: 0003_m2_tickets_attachments
Revises: 0002_m1_identity_rbac_projects
Create Date: 2026-12-18 18:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_m2_tickets_attachments"
down_revision: str | None = "0002_m1_identity_rbac_projects"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "idx_audit_events_project_resource",
        "audit_events",
        ["project_id", "resource_type", "resource_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "project_counters",
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("last_ticket_number", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("project_id"),
    )
    op.execute(
        """
        INSERT INTO project_counters (project_id, last_ticket_number)
        SELECT id, 0 FROM projects
        ON CONFLICT (project_id) DO NOTHING
        """
    )

    op.create_table(
        "tickets",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_number", sa.BigInteger(), nullable=False),
        sa.Column("key", sa.String(length=24), nullable=False),
        sa.Column("type", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("description_md", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("status_key", sa.String(length=32), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("assignee_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reporter_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("epic_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("parent_ticket_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("story_points", sa.Integer(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("rank", sa.Text(collation="C"), nullable=False),
        sa.Column("blocker_reason", sa.Text(), nullable=True),
        sa.Column("resolution", sa.String(length=64), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("blocked_since", sa.DateTime(timezone=True), nullable=True),
        sa.Column("blocked_duration_sec", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("search_tsv", postgresql.TSVECTOR(), nullable=True),
        sa.CheckConstraint(
            "type IN ('EPIC','STORY','TASK','BUG','DESIGN','OPS')",
            name="ck_tickets_type",
        ),
        sa.CheckConstraint(
            "priority IN ('URGENT','HIGH','MEDIUM','LOW')",
            name="ck_tickets_priority",
        ),
        sa.CheckConstraint(
            "story_points IS NULL OR story_points >= 0",
            name="ck_tickets_story_points_nonneg",
        ),
        sa.CheckConstraint("version >= 1", name="ck_tickets_version_pos"),
        sa.CheckConstraint("blocked_duration_sec >= 0", name="ck_tickets_blocked_dur_nonneg"),
        sa.CheckConstraint(
            "parent_ticket_id IS NULL OR parent_ticket_id <> id",
            name="ck_tickets_no_self_parent",
        ),
        sa.CheckConstraint("epic_id IS NULL OR epic_id <> id", name="ck_tickets_no_self_epic"),
        sa.ForeignKeyConstraint(["assignee_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["epic_id"], ["tickets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["parent_ticket_id"], ["tickets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reporter_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("org_id", "key", name="uq_tickets_org_key"),
        sa.UniqueConstraint("project_id", "ticket_number", name="uq_tickets_project_number"),
    )
    op.create_index(
        "idx_tickets_project_status_rank",
        "tickets",
        ["project_id", "status_key", "rank"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "idx_tickets_assignee_active",
        "tickets",
        ["assignee_id", "priority", "due_date"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "idx_tickets_parent",
        "tickets",
        ["parent_ticket_id"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "idx_tickets_epic",
        "tickets",
        ["epic_id"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "idx_tickets_search_tsv",
        "tickets",
        ["search_tsv"],
        unique=False,
        postgresql_using="gin",
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "idx_tickets_key_trgm",
        "tickets",
        ["key"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"key": "gin_trgm_ops"},
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "idx_tickets_title_trgm",
        "tickets",
        ["title"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"title": "gin_trgm_ops"},
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION update_ticket_search_tsv()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.search_tsv :=
                setweight(to_tsvector('english', coalesce(NEW.key, '') || ' ' || coalesce(NEW.title, '')), 'A')
                || setweight(to_tsvector('english', coalesce(NEW.description_md, '')), 'B');
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_tickets_search_tsv
        BEFORE INSERT OR UPDATE OF key, title, description_md ON tickets
        FOR EACH ROW
        EXECUTE FUNCTION update_ticket_search_tsv();
        """
    )

    op.create_table(
        "ticket_labels",
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("label_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["label_id"], ["labels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("ticket_id", "label_id"),
    )
    op.create_index("idx_ticket_labels_label", "ticket_labels", ["label_id"], unique=False)

    op.create_table(
        "ticket_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("link_type", sa.String(length=24), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("source_ticket_id <> target_ticket_id", name="ck_ticket_links_no_self"),
        sa.CheckConstraint("link_type IN ('BLOCKS','RELATES_TO','DUPLICATES')", name="ck_ticket_links_type"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_ticket_id", "target_ticket_id", "link_type", name="uq_ticket_links_edge"
        ),
    )
    op.create_index("idx_ticket_links_target", "ticket_links", ["target_ticket_id"], unique=False)

    op.create_table(
        "ticket_watchers",
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("ticket_id", "user_id"),
    )
    op.create_index("idx_ticket_watchers_user", "ticket_watchers", ["user_id"], unique=False)

    op.create_table(
        "comments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("body_md", sa.Text(), nullable=False),
        sa.Column(
            "mentioned_user_ids_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_comments_ticket_created",
        "comments",
        ["ticket_id", "created_at"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "file_blobs",
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("storage_path", sa.String(length=255), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("ref_count", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("size_bytes > 0 AND size_bytes <= 26214400", name="ck_file_blobs_size_limit"),
        sa.CheckConstraint("ref_count >= 0", name="ck_file_blobs_ref_count_nonneg"),
        sa.PrimaryKeyConstraint("sha256"),
    )

    op.create_table(
        "attachments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("comment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("blob_sha256", sa.String(length=64), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["blob_sha256"], ["file_blobs.sha256"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["comment_id"], ["comments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_attachments_ticket",
        "attachments",
        ["ticket_id"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "saved_views",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("scope", sa.String(length=16), nullable=False),
        sa.Column(
            "query_params_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("scope IN ('PERSONAL','PROJECT')", name="ck_saved_views_scope"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_saved_views_project_scope",
        "saved_views",
        ["project_id", "scope", "owner_user_id"],
        unique=False,
    )

    op.create_table(
        "in_app_notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_in_app_notifications_user_unread",
        "in_app_notifications",
        ["user_id", "read_at", "created_at"],
        unique=False,
    )

    op.create_table(
        "idempotency_keys",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("key", sa.String(length=128), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("endpoint", sa.String(length=200), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=False),
        sa.Column("response_body_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key", "actor_id", "endpoint", name="uq_idempotency_key_actor_endpoint"),
    )
    op.create_index("idx_idempotency_keys_expires", "idempotency_keys", ["expires_at"], unique=False)


def downgrade() -> None:
    op.drop_index("idx_idempotency_keys_expires", table_name="idempotency_keys")
    op.drop_table("idempotency_keys")

    op.drop_index("idx_in_app_notifications_user_unread", table_name="in_app_notifications")
    op.drop_table("in_app_notifications")

    op.drop_index("idx_saved_views_project_scope", table_name="saved_views")
    op.drop_table("saved_views")

    op.drop_index("idx_attachments_ticket", table_name="attachments")
    op.drop_table("attachments")

    op.drop_table("file_blobs")

    op.drop_index("idx_comments_ticket_created", table_name="comments")
    op.drop_table("comments")

    op.drop_index("idx_ticket_watchers_user", table_name="ticket_watchers")
    op.drop_table("ticket_watchers")

    op.drop_index("idx_ticket_links_target", table_name="ticket_links")
    op.drop_table("ticket_links")

    op.drop_index("idx_ticket_labels_label", table_name="ticket_labels")
    op.drop_table("ticket_labels")

    op.execute("DROP TRIGGER IF EXISTS trg_tickets_search_tsv ON tickets")
    op.execute("DROP FUNCTION IF EXISTS update_ticket_search_tsv()")
    op.drop_index("idx_tickets_title_trgm", table_name="tickets")
    op.drop_index("idx_tickets_key_trgm", table_name="tickets")
    op.drop_index("idx_tickets_search_tsv", table_name="tickets")
    op.drop_index("idx_tickets_epic", table_name="tickets")
    op.drop_index("idx_tickets_parent", table_name="tickets")
    op.drop_index("idx_tickets_assignee_active", table_name="tickets")
    op.drop_index("idx_tickets_project_status_rank", table_name="tickets")
    op.drop_table("tickets")

    op.drop_table("project_counters")

    op.drop_index("idx_audit_events_project_resource", table_name="audit_events")