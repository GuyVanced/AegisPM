"""M3 schema constraints, partial unique indexes, and FK integration tests (TASK-028)."""

from __future__ import annotations

import uuid
from datetime import date

import psycopg
import pytest


def _sync_dsn(test_database_url: str) -> str:
    return test_database_url.replace("postgresql+psycopg://", "postgresql://")


def test_m3_sprint_and_ticket_constraints(test_database_url: str) -> None:
    suffix = uuid.uuid4().hex[:8]
    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    proj_a = uuid.uuid4()
    proj_b = uuid.uuid4()
    s_active_a1 = uuid.uuid4()
    s_planned_a = uuid.uuid4()
    s_active_b = uuid.uuid4()
    ticket_id = uuid.uuid4()

    dsn = _sync_dsn(test_database_url)
    with psycopg.connect(dsn) as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO organizations (id, name, slug, default_timezone) VALUES (%s, %s, %s, 'UTC')",
                    (org_id, f"M3 Org {suffix}", f"m3-org-{suffix}"),
                )
                cur.execute(
                    """
                    INSERT INTO users (
                        id, org_id, email, password_hash, display_name,
                        global_role, status, timezone, failed_login_count
                    )
                    VALUES (%s, %s, %s, 'hash', 'M3 Tester', 'ORG_MEMBER', 'ACTIVE', 'UTC', 0)
                    """,
                    (user_id, org_id, f"m3-{suffix}@office.local"),
                )
                for pid, pkey in ((proj_a, f"SA{suffix[:4].upper()}"), (proj_b, f"SB{suffix[:4].upper()}")):
                    cur.execute(
                        """
                        INSERT INTO projects (
                            id, org_id, key, name, template_type, visibility,
                            status, sprints_enabled, qa_gate_enabled, auditor_visible, is_demo
                        )
                        VALUES (%s, %s, %s, 'M3 Proj', 'SOFTWARE_SCRUM', 'PRIVATE',
                                'ACTIVE', true, true, false, false)
                        """,
                        (pid, org_id, pkey),
                    )

                # One ACTIVE + one PLANNED in proj_a, and one ACTIVE in proj_b all succeed
                cur.execute(
                    """
                    INSERT INTO sprints (id, project_id, name, status, start_date, end_date, capacity_points)
                    VALUES (%s, %s, 'Sprint 1', 'ACTIVE', %s, %s, 40)
                    """,
                    (s_active_a1, proj_a, date(2026, 1, 1), date(2026, 1, 14)),
                )
                cur.execute(
                    """
                    INSERT INTO sprints (id, project_id, name, status, start_date, end_date)
                    VALUES (%s, %s, 'Sprint 2', 'PLANNED', %s, %s)
                    """,
                    (s_planned_a, proj_a, date(2026, 1, 15), date(2026, 1, 28)),
                )
                cur.execute(
                    """
                    INSERT INTO sprints (id, project_id, name, status)
                    VALUES (%s, %s, 'Proj B Sprint 1', 'ACTIVE')
                    """,
                    (s_active_b, proj_b),
                )
                conn.commit()

                # Second ACTIVE sprint in same project violates uq_sprints_one_active_per_project
                with pytest.raises(psycopg.errors.UniqueViolation):
                    cur.execute(
                        """
                        INSERT INTO sprints (id, project_id, name, status)
                        VALUES (%s, %s, 'Dup Active', 'ACTIVE')
                        """,
                        (uuid.uuid4(), proj_a),
                    )
                conn.rollback()

                # Invalid date range (end_date < start_date) violates ck_sprints_date_range
                with pytest.raises(psycopg.errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO sprints (id, project_id, name, status, start_date, end_date)
                        VALUES (%s, %s, 'Bad Dates', 'PLANNED', %s, %s)
                        """,
                        (uuid.uuid4(), proj_a, date(2026, 2, 10), date(2026, 2, 1)),
                    )
                conn.rollback()

                # Invalid sprint status, negative capacity, version < 1
                with pytest.raises(psycopg.errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO sprints (id, project_id, name, status)
                        VALUES (%s, %s, 'Bad Status', 'INVALID')
                        """,
                        (uuid.uuid4(), proj_a),
                    )
                conn.rollback()

                with pytest.raises(psycopg.errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO sprints (id, project_id, name, capacity_points)
                        VALUES (%s, %s, 'Neg Cap', -1)
                        """,
                        (uuid.uuid4(), proj_a),
                    )
                conn.rollback()

                with pytest.raises(psycopg.errors.CheckViolation):
                    cur.execute(
                        "INSERT INTO sprints (id, project_id, name, version) VALUES (%s, %s, 'Zero Ver', 0)",
                        (uuid.uuid4(), proj_a),
                    )
                conn.rollback()

                # Sprint report snapshot uniqueness per sprint
                cur.execute(
                    """
                    INSERT INTO sprint_report_snapshots (
                        id, sprint_id, project_id, snapshot_date, total_points, completed_points
                    )
                    VALUES (%s, %s, %s, %s, 30, 25)
                    """,
                    (uuid.uuid4(), s_active_a1, proj_a, date(2026, 1, 14)),
                )
                conn.commit()
                with pytest.raises(psycopg.errors.UniqueViolation):
                    cur.execute(
                        """
                        INSERT INTO sprint_report_snapshots (id, sprint_id, project_id, snapshot_date)
                        VALUES (%s, %s, %s, %s)
                        """,
                        (uuid.uuid4(), s_active_a1, proj_a, date(2026, 1, 15)),
                    )
                conn.rollback()

                # Ticket sprint_id FK (ON DELETE SET NULL) & rollover_count non-negative check
                cur.execute(
                    """
                    INSERT INTO tickets (
                        id, org_id, project_id, ticket_number, key, type, title,
                        status_key, priority, reporter_id, sprint_id, rollover_count, rank
                    )
                    VALUES (
                        %s, %s, %s, 1, %s, 'STORY', 'Sprint ticket',
                        'TODO', 'HIGH', %s, %s, 1, '0|hzzzzz:'
                    )
                    """,
                    (ticket_id, org_id, proj_a, f"SA{suffix[:4].upper()}-1", user_id, s_planned_a),
                )
                conn.commit()

                with pytest.raises(psycopg.errors.CheckViolation):
                    cur.execute(
                        "UPDATE tickets SET rollover_count = -1 WHERE id = %s",
                        (ticket_id,),
                    )
                conn.rollback()

                # Scope event check constraint + CASCADE
                cur.execute(
                    """
                    INSERT INTO sprint_scope_events (
                        id, sprint_id, project_id, ticket_id, change_type, story_points_at_change, actor_id
                    )
                    VALUES (%s, %s, %s, %s, 'ADDED', 5, %s)
                    """,
                    (uuid.uuid4(), s_planned_a, proj_a, ticket_id, user_id),
                )
                conn.commit()

                # Deleting planned sprint sets ticket.sprint_id to NULL
                cur.execute("DELETE FROM sprints WHERE id = %s", (s_planned_a,))
                conn.commit()
                cur.execute("SELECT sprint_id FROM tickets WHERE id = %s", (ticket_id,))
                row = cur.fetchone()
                assert row is not None and row[0] is None
        finally:
            conn.rollback()
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM sprint_report_snapshots WHERE project_id IN (%s, %s)",
                    (proj_a, proj_b),
                )
                cur.execute("DELETE FROM tickets WHERE project_id IN (%s, %s)", (proj_a, proj_b))
                cur.execute("DELETE FROM sprints WHERE project_id IN (%s, %s)", (proj_a, proj_b))
                cur.execute("DELETE FROM projects WHERE id IN (%s, %s)", (proj_a, proj_b))
                cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
                cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
                conn.commit()


def test_m3_slack_isolation_and_outbox_constraints(test_database_url: str) -> None:
    suffix = uuid.uuid4().hex[:8]
    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    proj_a = uuid.uuid4()
    proj_b = uuid.uuid4()
    binding_a = uuid.uuid4()
    binding_b = uuid.uuid4()
    outbox_id = uuid.uuid4()
    channel_id = f"C07PRIV{suffix[:6].upper()}"

    dsn = _sync_dsn(test_database_url)
    with psycopg.connect(dsn) as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO organizations (id, name, slug, default_timezone) VALUES (%s, %s, %s, 'UTC')",
                    (org_id, f"M3 Slack Org {suffix}", f"m3-slack-{suffix}"),
                )
                cur.execute(
                    """
                    INSERT INTO users (
                        id, org_id, email, password_hash, display_name,
                        global_role, status, timezone, failed_login_count
                    )
                    VALUES (%s, %s, %s, 'hash', 'M3 Slack Admin', 'ORG_ADMIN', 'ACTIVE', 'UTC', 0)
                    """,
                    (user_id, org_id, f"m3-slack-{suffix}@office.local"),
                )
                for pid, pkey in ((proj_a, f"KA{suffix[:4].upper()}"), (proj_b, f"KB{suffix[:4].upper()}")):
                    cur.execute(
                        """
                        INSERT INTO projects (
                            id, org_id, key, name, template_type, visibility,
                            status, sprints_enabled, qa_gate_enabled, auditor_visible, is_demo
                        )
                        VALUES (%s, %s, %s, 'Slack Proj', 'SOFTWARE_SCRUM', 'PRIVATE',
                                'ACTIVE', true, true, false, false)
                        """,
                        (pid, org_id, pkey),
                    )

                # Bind channel to proj_a (ACTIVE) -> defaults is_private=true, allow_public_channel=false
                cur.execute(
                    """
                    INSERT INTO project_slack_bindings (
                        id, project_id, slack_channel_id, slack_channel_name, created_by
                    )
                    VALUES (%s, %s, %s, 'proj-a-private', %s)
                    RETURNING is_private, allow_public_channel, status
                    """,
                    (binding_a, proj_a, channel_id, user_id),
                )
                defaults = cur.fetchone()
                assert defaults == (True, False, "ACTIVE")
                conn.commit()

                # Binding same channel to proj_b while proj_a is ACTIVE fails (uq_active_slack_channel)
                with pytest.raises(psycopg.errors.UniqueViolation):
                    cur.execute(
                        """
                        INSERT INTO project_slack_bindings (id, project_id, slack_channel_id)
                        VALUES (%s, %s, %s)
                        """,
                        (uuid.uuid4(), proj_b, channel_id),
                    )
                conn.rollback()

                # Still blocked when proj_a binding is DEGRADED
                cur.execute(
                    "UPDATE project_slack_bindings SET status = 'DEGRADED' WHERE id = %s",
                    (binding_a,),
                )
                conn.commit()
                with pytest.raises(psycopg.errors.UniqueViolation):
                    cur.execute(
                        """
                        INSERT INTO project_slack_bindings (id, project_id, slack_channel_id)
                        VALUES (%s, %s, %s)
                        """,
                        (uuid.uuid4(), proj_b, channel_id),
                    )
                conn.rollback()

                # Once proj_a binding is DISABLED, proj_b can actively bind the channel
                cur.execute(
                    "UPDATE project_slack_bindings SET status = 'DISABLED' WHERE id = %s",
                    (binding_a,),
                )
                cur.execute(
                    """
                    INSERT INTO project_slack_bindings (id, project_id, slack_channel_id, status)
                    VALUES (%s, %s, %s, 'ACTIVE')
                    """,
                    (binding_b, proj_b, channel_id),
                )
                conn.commit()

                # NotificationRule uniqueness & delivery_mode check
                cur.execute(
                    """
                    INSERT INTO notification_rules (id, binding_id, event_type, delivery_mode)
                    VALUES (%s, %s, 'ticket.blocked', 'REALTIME')
                    """,
                    (uuid.uuid4(), binding_b),
                )
                conn.commit()
                with pytest.raises(psycopg.errors.UniqueViolation):
                    cur.execute(
                        """
                        INSERT INTO notification_rules (id, binding_id, event_type)
                        VALUES (%s, %s, 'ticket.blocked')
                        """,
                        (uuid.uuid4(), binding_b),
                    )
                conn.rollback()

                with pytest.raises(psycopg.errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO notification_rules (id, binding_id, event_type, delivery_mode)
                        VALUES (%s, %s, 'ticket.assigned', 'INSTANT')
                        """,
                        (uuid.uuid4(), binding_b),
                    )
                conn.rollback()

                # Outbox dedupe_key uniqueness & status check
                dedupe = f"{proj_b}:ticket-1:ticket.blocked:{suffix}"
                cur.execute(
                    """
                    INSERT INTO notification_outbox (
                        id, org_id, project_id, binding_id, event_type, dedupe_key, payload_json
                    )
                    VALUES (%s, %s, %s, %s, 'ticket.blocked', %s, '{"project_id": "test"}'::jsonb)
                    """,
                    (outbox_id, org_id, proj_b, binding_b, dedupe),
                )
                conn.commit()
                with pytest.raises(psycopg.errors.UniqueViolation):
                    cur.execute(
                        """
                        INSERT INTO notification_outbox (
                            id, org_id, project_id, binding_id, event_type, dedupe_key, payload_json
                        )
                        VALUES (%s, %s, %s, %s, 'ticket.blocked', %s, '{}'::jsonb)
                        """,
                        (uuid.uuid4(), org_id, proj_b, binding_b, dedupe),
                    )
                conn.rollback()

                with pytest.raises(psycopg.errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO notification_outbox (
                            id, org_id, project_id, binding_id, event_type, dedupe_key, payload_json, status
                        )
                        VALUES (%s, %s, %s, %s, 'ticket.blocked', %s, '{}'::jsonb, 'BOGUS')
                        """,
                        (uuid.uuid4(), org_id, proj_b, binding_b, f"{dedupe}:bad"),
                    )
                conn.rollback()

                # Delivery attempt_number >= 1 check
                with pytest.raises(psycopg.errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO notification_deliveries (
                            id, outbox_id, project_id, binding_id, attempt_number, status
                        )
                        VALUES (%s, %s, %s, %s, 0, 'SENT')
                        """,
                        (uuid.uuid4(), outbox_id, proj_b, binding_b),
                    )
                conn.rollback()

                cur.execute(
                    """
                    INSERT INTO notification_deliveries (
                        id, outbox_id, project_id, binding_id, attempt_number, status, http_status, latency_ms
                    )
                    VALUES (%s, %s, %s, %s, 1, 'SENT', 200, 42)
                    """,
                    (uuid.uuid4(), outbox_id, proj_b, binding_b),
                )
                conn.commit()
        finally:
            conn.rollback()
            with conn.cursor() as cur:
                cur.execute("DELETE FROM projects WHERE id IN (%s, %s)", (proj_a, proj_b))
                cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
                cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
                conn.commit()
