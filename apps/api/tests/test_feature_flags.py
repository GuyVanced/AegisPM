"""Feature flag registry tests (REQ-085)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from aegispm.identity.service import ensure_org_and_admin
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def test_feature_flags_upsert_and_list(client: TestClient) -> None:
    login_ip_limiter.reset()
    admin_pw = "AdminStrongPassword!2026"

    async def _seed() -> None:
        async with get_session_factory()() as s:
            await ensure_org_and_admin(
                s,
                org_name="Test Org",
                org_slug="office-engineering",
                timezone="UTC",
                admin_email="admin.auth@office.local",
                admin_name="Auth Admin",
                admin_password=admin_pw,
            )
            await s.commit()

    run_async(_seed())
    login = client.post("/api/v1/auth/login", json={"email": "admin.auth@office.local", "password": admin_pw})
    csrf = login.json()["csrf_token"]

    fk = f"ff_{uuid.uuid4().hex[:6]}"
    up = client.patch(
        f"/api/v1/admin/feature-flags/{fk}",
        json={"description": "Test v1 flag", "enabled_globally": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert up.status_code == 200
    assert up.json()["enabled_globally"] is True

    listing = client.get("/api/v1/admin/feature-flags")
    assert listing.status_code == 200
    assert any(f["key"] == fk for f in listing.json())
