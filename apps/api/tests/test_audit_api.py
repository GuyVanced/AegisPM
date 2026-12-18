"""Audit log query and formula-injection safe CSV export tests (REQ-017, REQ-075)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from aegispm.audit.service import record_audit_event
from aegispm.identity.service import ensure_org_and_admin
from aegispm.shared.csv_sanitize import sanitize_csv_cell
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def test_audit_log_query_and_csv_formula_neutralization(client: TestClient) -> None:
    login_ip_limiter.reset()
    admin_pw = "AdminStrongPassword!2026"
    assert sanitize_csv_cell("=1+1") == "'=1+1"
    assert sanitize_csv_cell("+cmd") == "'+cmd"
    assert sanitize_csv_cell("-2+3") == "'-2+3"
    assert sanitize_csv_cell("@SUM(A1)") == "'@SUM(A1)"

    async def _seed() -> None:
        async with get_session_factory()() as s:
            res = await ensure_org_and_admin(
                s,
                org_name="Test Org",
                org_slug="office-engineering",
                timezone="UTC",
                admin_email="admin.auth@office.local",
                admin_name="Auth Admin",
                admin_password=admin_pw,
            )
            await record_audit_event(
                s,
                org_id=res.org_id,
                actor_id=res.admin_user_id,
                action="=HYPERLINK(1)",
                resource_type="test",
                resource_id=str(uuid.uuid4()),
            )
            await s.commit()

    run_async(_seed())
    client.post("/api/v1/auth/login", json={"email": "admin.auth@office.local", "password": admin_pw})

    listing = client.get("/api/v1/admin/audit-events", params={"limit": 10})
    assert listing.status_code == 200
    assert len(listing.json()) >= 1

    csv_resp = client.get("/api/v1/admin/audit-events/export", params={"format": "csv"})
    assert csv_resp.status_code == 200
    assert "'=HYPERLINK(1)" in csv_resp.text
