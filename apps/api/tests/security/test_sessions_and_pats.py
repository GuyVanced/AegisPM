"""Session manager and Personal Access Token (PAT) tests (REQ-008, REQ-010)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def test_sessions_and_pat_lifecycle(client: TestClient) -> None:
    login_ip_limiter.reset()
    email = f"pat.{uuid.uuid4().hex[:6]}@office.local"
    pw = "PatStrongPassword!2026"

    async def _seed() -> None:
        async with get_session_factory()() as s:
            res = await ensure_org_and_admin(
                s,
                org_name="Test Org",
                org_slug="office-engineering",
                timezone="UTC",
                admin_email="admin.auth@office.local",
                admin_name="Auth Admin",
                admin_password="AdminStrongPassword!2026",
            )
            await ensure_user(
                s,
                org_id=res.org_id,
                email=email,
                display_name="PAT User",
                global_role="ORG_MEMBER",
                status="ACTIVE",
                password=pw,
            )
            await s.commit()

    run_async(_seed())

    login = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]

    sessions = client.get("/api/v1/auth/sessions")
    assert sessions.status_code == 200
    assert len(sessions.json()) >= 1
    assert any(s["is_current"] for s in sessions.json())

    # Create PAT
    pat_resp = client.post(
        "/api/v1/tokens",
        json={"name": "ci-automation", "scopes": ["api:read"], "expires_days": 30},
        headers={"X-CSRF-Token": csrf},
    )
    assert pat_resp.status_code == 201
    pat_data = pat_resp.json()
    raw_pat = pat_data["plaintext_token"]
    pat_id = pat_data["token"]["id"]
    assert raw_pat.startswith("aegis_pat_")

    # Logout cookie session, then use PAT Bearer without CSRF
    assert client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 204
    me_pat = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {raw_pat}"})
    assert me_pat.status_code == 200
    assert me_pat.json()["email"] == email

    # Revoke PAT -> immediate 401
    rev = client.delete(f"/api/v1/tokens/{pat_id}", headers={"Authorization": f"Bearer {raw_pat}"})
    assert rev.status_code == 204
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {raw_pat}"}).status_code == 401
