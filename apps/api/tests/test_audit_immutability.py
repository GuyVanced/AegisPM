"""Database integration test verifying NFR-013 append-only audit_events trigger."""

from __future__ import annotations

import os
import uuid

import psycopg
import pytest


def _sync_dsn() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        raise RuntimeError("DATABASE_URL must be set to run DB integration tests")
    return url.replace("postgresql+psycopg://", "postgresql://")


def test_audit_events_update_and_delete_blocked_by_trigger() -> None:
    dsn = _sync_dsn()
    org_id = uuid.uuid4()
    audit_id = uuid.uuid4()

    with psycopg.connect(dsn, autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO organizations (id, name, slug, default_timezone)
                VALUES (%s, %s, %s, %s)
                """,
                (org_id, "Audit Test Org", f"audit-test-{org_id.hex[:8]}", "UTC"),
            )
            cur.execute(
                """
                INSERT INTO audit_events (id, org_id, action, resource_type, resource_id, override_flag)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (audit_id, org_id, "test.created", "organization", str(org_id), False),
            )
            cur.execute("SAVEPOINT sp_update")
            with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
                cur.execute("UPDATE audit_events SET action = 'tampered' WHERE id = %s", (audit_id,))
            cur.execute("ROLLBACK TO SAVEPOINT sp_update")

            cur.execute("SAVEPOINT sp_delete")
            with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
                cur.execute("DELETE FROM audit_events WHERE id = %s", (audit_id,))
            cur.execute("ROLLBACK TO SAVEPOINT sp_delete")
        # Roll back the synthetic org + audit row so dev DB stays clean
        conn.rollback()
