"""User profile preferences tests (REQ-006)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from aegispm.identity.service import ensure_org_and_admin
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def test_profile_preferences_update(client: TestClient) -> None:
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

    bad_tz = client.patch(
        "/api/v1/users/me/preferences",
        json={"timezone": "Mars/Olympus"},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_tz.status_code == 422

    ok = client.patch(
        "/api/v1/users/me/preferences",
        json={"timezone": "Asia/Kathmandu", "theme": "dark", "density": "compact", "slack_user_id": "U_ADM"},
        headers={"X-CSRF-Token": csrf},
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data["timezone"] == "Asia/Kathmandu"
    assert data["preferences_json"]["theme"] == "dark"
    assert data["preferences_json"]["density"] == "compact"
    assert data["slack_user_id"] == "U_ADM"
