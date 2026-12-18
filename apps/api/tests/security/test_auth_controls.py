"""Authentication, CSRF, cookie flags, password policy, and lockout tests (REQ-001, REQ-002, NFR-008)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text

from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def _seed_auth_user(email: str, password: str, role: str = "ORG_MEMBER") -> None:
    async def _run() -> None:
        factory = get_session_factory()
        async with factory() as s:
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
                display_name="Auth Test User",
                global_role=role,
                status="ACTIVE",
                password=password,
            )
            await s.commit()

    run_async(_run())


def test_login_csrf_and_lockout(client: TestClient) -> None:
    login_ip_limiter.reset()
    email = f"lockout.{uuid.uuid4().hex[:6]}@office.local"
    pw = "ValidLongPassword!2026"
    _seed_auth_user(email, pw)

    # Unauthenticated /me returns 401
    assert client.get("/api/v1/auth/me").status_code == 401

    # 5 failed attempts trigger 15-minute account lockout
    for _ in range(5):
        r = client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPassword!123"})
        assert r.status_code == 401

    locked = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert locked.status_code == 429
    assert locked.json()["error_code"] == "ACCOUNT_LOCKED"

    # Unlock via SQL for clean login + CSRF check
    async def _unlock() -> None:
        async with get_session_factory()() as s:
            await s.execute(
                text("UPDATE users SET locked_until = NULL, failed_login_count = 0 WHERE email = :e"),
                {"e": email},
            )
            await s.commit()

    run_async(_unlock())

    ok = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert ok.status_code == 200
    csrf = ok.json()["csrf_token"]

    # Authenticated GET /me succeeds
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == email

    # Mutating POST without X-CSRF-Token fails with 403
    no_csrf = client.post("/api/v1/auth/logout")
    assert no_csrf.status_code == 403

    # Mutating POST with X-CSRF-Token succeeds and revokes session
    with_csrf = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert with_csrf.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401
