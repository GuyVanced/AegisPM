"""M2 schema constraints, triggers, and index integration tests (TASK-016)."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

import psycopg
import pytest


def _sync_dsn(test_database_url: str) -> str:
    return test_database_url.replace("postgresql+psycopg://", "postgresql://")


def test_m2_schema_constraints_and_search_trigger(test_database_url: str) -> None:
    suffix = uuid.uuid4().hex[:8]
    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    proj_id = uuid.uuid4()
    t1_id = uuid.uuid4()
    t2_id = uuid.uuid4()
    blob_ok = "a" * 64
    proj_key = f"M{suffix[:5].upper()}"

    dsn = _sync_dsn(test_database_url)
    with psycopg.connect(dsn) as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO organizations (id, name, slug, default_timezone)
                    VALUES (%s, %s, %s, 'UTC')
                    """,
                    (org_id, f"M2 Org {suffix}", f"m2-org-{suffix}"),
                )
                cur.execute(
                    """
                    INSERT INTO users (
                        id, org_id, email, password_hash, display_name,
                        global_role, status, timezone, failed_login_count
                    )
                    VALUES (%s, %s, %s, 'hash', 'M2 Tester', 'ORG_MEMBER', 'ACTIVE', 'UTC', 0)
                    """,
                    (user_id, org_id, f"m2-{suffix}@office.local"),
                )
                cur.execute(
                    """
                    INSERT INTO projects (
                        id, org_id, key, name, template_type, visibility,
                        status, sprints_enabled, qa_gate_enabled, auditor_visible, is_demo
                    )
                    VALUES (
                        %s, %s, %s, 'M2 Schema Proj', 'SOFTWARE_SCRUM', 'PRIVATE',
                        'ACTIVE', true, true, false, false
                    )
                    """,
                    (proj_id, org_id, proj_key),
                )
                cur.execute(
                    "INSERT INTO project_counters (project_id, last_ticket_number) VALUES (%s, 0)",
                    (proj_id,),
                )
                cur.execute(
                    """
                    UPDATE project_counters
                    SET last_ticket_number = last_ticket_number + 1
                    WHERE project_id = %s
                    RETURNING last_ticket_number
                    """,
                    (proj_id,),
                )
                row = cur.fetchone()
                assert row is not None and row[0] == 1

                t1_key = f"{proj_key}-1"
                t2_key = f"{proj_key}-2"
                cur.execute(
                    """
                    INSERT INTO tickets (
                        id, org_id, project_id, ticket_number, key, type,
                        title, description_md, status_key, priority, reporter_id, rank
                    )
                    VALUES (
                        %s, %s, %s, 1, %s, 'TASK', 'Searchable authentication ticket',
                        'PostgreSQL trigger test', 'TODO', 'MEDIUM', %s, '0|hzzzzz:'
                    )
                    """,
                    (t1_id, org_id, proj_id, t1_key, user_id),
                )
                cur.execute(
                    """
                    INSERT INTO tickets (
                        id, org_id, project_id, ticket_number, key, type,
                        title, description_md, status_key, priority, reporter_id, rank
                    )
                    VALUES (
                        %s, %s, %s, 2, %s, 'BUG', 'Second ticket',
                        '', 'BACKLOG', 'HIGH', %s, '0|i00000:'
                    )
                    """,
                    (t2_id, org_id, proj_id, t2_key, user_id),
                )
                conn.commit()

                # 1. Verify search_tsv trigger on INSERT and UPDATE
                cur.execute(
                    """
                    SELECT id FROM tickets
                    WHERE id = %s AND search_tsv @@ plainto_tsquery('english', 'authentication')
                    """,
                    (t1_id,),
                )
                assert cur.fetchone() is not None

                cur.execute(
                    """
                    UPDATE tickets
                    SET title = 'Updated billing webhook', version = version + 1
                    WHERE id = %s
                    """,
                    (t1_id,),
                )
                conn.commit()
                cur.execute(
                    """
                    SELECT id FROM tickets
                    WHERE id = %s AND search_tsv @@ plainto_tsquery('english', 'billing')
                    """,
                    (t1_id,),
                )
                assert cur.fetchone() is not None

                # 2. Verify CHECK constraints on tickets
                bad_inserts = [
                    (
                        """
                        INSERT INTO tickets (
                            id, org_id, project_id, ticket_number, key, type,
                            title, status_key, priority, reporter_id, rank
                        )
                        VALUES (%s,%s,%s,3,%s,'INVALID','bad','TODO','MEDIUM',%s,'0|z:')
                        """,
                        (uuid.uuid4(), org_id, proj_id, f"{proj_key}-3", user_id),
                    ),
                    (
                        """
                        INSERT INTO tickets (
                            id, org_id, project_id, ticket_number, key, type,
                            title, status_key, priority, reporter_id, rank
                        )
                        VALUES (%s,%s,%s,4,%s,'TASK','bad','TODO','CRITICAL',%s,'0|z:')
                        """,
                        (uuid.uuid4(), org_id, proj_id, f"{proj_key}-4", user_id),
                    ),
                    (
                        """
                        INSERT INTO tickets (
                            id, org_id, project_id, ticket_number, key, type,
                            title, status_key, priority, reporter_id, story_points, rank
                        )
                        VALUES (%s,%s,%s,5,%s,'TASK','bad','TODO','MEDIUM',%s,-1,'0|z:')
                        """,
                        (uuid.uuid4(), org_id, proj_id, f"{proj_key}-5", user_id),
                    ),
                    (
                        """
                        INSERT INTO tickets (
                            id, org_id, project_id, ticket_number, key, type,
                            title, status_key, priority, reporter_id, version, rank
                        )
                        VALUES (%s,%s,%s,6,%s,'TASK','bad','TODO','MEDIUM',%s,0,'0|z:')
                        """,
                        (uuid.uuid4(), org_id, proj_id, f"{proj_key}-6", user_id),
                    ),
                ]
                for bad_sql, params in bad_inserts:
                    with pytest.raises(psycopg.errors.CheckViolation):
                        cur.execute(bad_sql, params)
                    conn.rollback()

                # Self-parent & self-epic rejected
                self_id = uuid.uuid4()
                with pytest.raises(psycopg.errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO tickets (
                            id, org_id, project_id, ticket_number, key, type,
                            title, status_key, priority, reporter_id, parent_ticket_id, rank
                        )
                        VALUES (%s,%s,%s,7,%s,'TASK','self','TODO','MEDIUM',%s,%s,'0|z:')
                        """,
                        (self_id, org_id, proj_id, f"{proj_key}-7", user_id, self_id),
                    )
                conn.rollback()

                with pytest.raises(psycopg.errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO tickets (
                            id, org_id, project_id, ticket_number, key, type,
                            title, status_key, priority, reporter_id, epic_id, rank
                        )
                        VALUES (%s,%s,%s,8,%s,'TASK','self','TODO','MEDIUM',%s,%s,'0|z:')
                        """,
                        (self_id, org_id, proj_id, f"{proj_key}-8", user_id, self_id),
                    )
                conn.rollback()

                # 3. Verify ticket_links no-self and unique edge
                with pytest.raises(psycopg.errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO ticket_links (
                            id, source_ticket_id, target_ticket_id, link_type, created_by
                        )
                        VALUES (%s, %s, %s, 'BLOCKS', %s)
                        """,
                        (uuid.uuid4(), t1_id, t1_id, user_id),
                    )
                conn.rollback()

                cur.execute(
                    """
                    INSERT INTO ticket_links (
                        id, source_ticket_id, target_ticket_id, link_type, created_by
                    )
                    VALUES (%s, %s, %s, 'BLOCKS', %s)
                    """,
                    (uuid.uuid4(), t1_id, t2_id, user_id),
                )
                conn.commit()
                with pytest.raises(psycopg.errors.UniqueViolation):
                    cur.execute(
                        """
                        INSERT INTO ticket_links (
                            id, source_ticket_id, target_ticket_id, link_type, created_by
                        )
                        VALUES (%s, %s, %s, 'BLOCKS', %s)
                        """,
                        (uuid.uuid4(), t1_id, t2_id, user_id),
                    )
                conn.rollback()

                # 4. Verify file_blobs 25 MB limit
                for bad_size in (0, 26_214_401):
                    with pytest.raises(psycopg.errors.CheckViolation):
                        cur.execute(
                            """
                            INSERT INTO file_blobs (sha256, storage_path, size_bytes, mime_type)
                            VALUES (%s, 'aa/aa/test', %s, 'image/png')
                            """,
                            ("b" * 64, bad_size),
                        )
                    conn.rollback()

                cur.execute(
                    """
                    INSERT INTO file_blobs (sha256, storage_path, size_bytes, mime_type)
                    VALUES (%s, 'aa/aa/ok', 26214400, 'image/png')
                    """,
                    (blob_ok,),
                )
                conn.commit()

                # 5. Verify idempotency_keys unique (key, actor_id, endpoint) & saved_views scope
                exp = datetime.now(UTC) + timedelta(hours=24)
                cur.execute(
                    """
                    INSERT INTO idempotency_keys (
                        id, key, actor_id, endpoint, request_hash, response_status, expires_at
                    )
                    VALUES (%s, 'idem-1', %s, '/api/v1/projects/X/tickets', 'h1', 201, %s)
                    """,
                    (uuid.uuid4(), user_id, exp),
                )
                conn.commit()
                with pytest.raises(psycopg.errors.UniqueViolation):
                    cur.execute(
                        """
                        INSERT INTO idempotency_keys (
                            id, key, actor_id, endpoint, request_hash, response_status, expires_at
                        )
                        VALUES (%s, 'idem-1', %s, '/api/v1/projects/X/tickets', 'h2', 201, %s)
                        """,
                        (uuid.uuid4(), user_id, exp),
                    )
                conn.rollback()

                with pytest.raises(psycopg.errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO saved_views (id, project_id, owner_user_id, name, scope)
                        VALUES (%s, %s, %s, 'Bad', 'GLOBAL')
                        """,
                        (uuid.uuid4(), proj_id, user_id),
                    )
                conn.rollback()
        finally:
            conn.rollback()
            with conn.cursor() as cur:
                cur.execute("DELETE FROM file_blobs WHERE sha256 = %s", (blob_ok,))
                cur.execute("DELETE FROM tickets WHERE project_id = %s", (proj_id,))
                cur.execute("DELETE FROM projects WHERE id = %s", (proj_id,))
                cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
                cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
            conn.commit()
            assert os.environ.get("DATABASE_URL") is not None
