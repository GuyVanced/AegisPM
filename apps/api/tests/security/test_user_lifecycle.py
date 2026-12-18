"""User provisioning, one-time token redemption, and deactivation revocation tests (REQ-004, REQ-005)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from aegispm.identity.service import ensure_org_and_admin
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def test_admin_user_provision_redeem_and_deactivate(client: TestClient) -> None:
    login_ip_limiter.reset()
    admin_pw = "AdminStrongPassword!2026"

    async def _seed_admin() -> None:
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

    run_async(_seed_admin())

    login = client.post("/api/v1/auth/login", json={"email": "admin.auth@office.local", "password": admin_pw})
    assert login.status_code == 200
    admin_csrf = login.json()["csrf_token"]

    new_email = f"newbie.{uuid.uuid4().hex[:6]}@office.local"
    created = client.post(
        "/api/v1/admin/users",
        json={"email": new_email, "display_name": "New Hire", "global_role": "ORG_MEMBER", "timezone": "UTC"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert created.status_code == 201
    user_id = created.json()["user"]["id"]
    setup_token = created.json()["setup_token"]

    # Weak password rejected on redeem
    weak = client.post(
        "/api/v1/auth/redeem-token", json={"token": setup_token, "new_password": "password1234"}
    )
    assert weak.status_code == 422

    # Valid password redeems token and cannot be reused
    user_pw = "Cobalt#Slate$2026"
    redeemed = client.post("/api/v1/auth/redeem-token", json={"token": setup_token, "new_password": user_pw})
    assert redeemed.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/redeem-token", json={"token": setup_token, "new_password": user_pw}
        ).status_code
        == 400
    )

    # New user logs in and creates PAT
    u_login = client.post("/api/v1/auth/login", json={"email": new_email, "password": user_pw})
    assert u_login.status_code == 200
    u_csrf = u_login.json()["csrf_token"]
    pat = client.post(
        "/api/v1/tokens",
        json={"name": "dev-pat", "scopes": ["api:read"], "expires_days": 7},
        headers={"X-CSRF-Token": u_csrf},
    ).json()["plaintext_token"]

    # Admin deactivates user -> PAT immediately fails with 401
    a_login = client.post(
        "/api/v1/auth/login", json={"email": "admin.auth@office.local", "password": admin_pw}
    )
    a_csrf = a_login.json()["csrf_token"]
    deact = client.post(f"/api/v1/admin/users/{user_id}/deactivate", headers={"X-CSRF-Token": a_csrf})
    assert deact.status_code == 200
    assert deact.json()["status"] == "DEACTIVATED"
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {pat}"}).status_code == 401
