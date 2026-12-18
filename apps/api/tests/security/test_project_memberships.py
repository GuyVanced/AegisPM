"""Project membership management and last PROJECT_ADMIN invariant tests (REQ-023)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def test_last_project_admin_cannot_be_removed_or_demoted(client: TestClient) -> None:
    login_ip_limiter.reset()
    admin_pw = "AdminStrongPassword!2026"
    dev_email = f"dev.{uuid.uuid4().hex[:6]}@office.local"

    async def _seed() -> tuple[str, str]:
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
            await ensure_user(
                s,
                org_id=res.org_id,
                email=dev_email,
                display_name="Dev Member",
                global_role="ORG_MEMBER",
                status="ACTIVE",
                password="DevStrongPassword!2026",
            )
            await s.commit()
            u = await s.scalar(select(User).where(User.email == dev_email))
            assert u is not None
            return str(res.admin_user_id), str(u.id)

    admin_id, dev_id = run_async(_seed())
    login = client.post("/api/v1/auth/login", json={"email": "admin.auth@office.local", "password": admin_pw})
    csrf = login.json()["csrf_token"]

    key = f"MB{uuid.uuid4().hex[:4].upper()}"
    assert (
        client.post(
            "/api/v1/projects",
            json={"key": key, "name": "Members Project", "template_type": "SOFTWARE_KANBAN"},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 201
    )

    # Demoting or removing sole PROJECT_ADMIN fails with 409 LAST_PROJECT_ADMIN
    demote = client.patch(
        f"/api/v1/projects/{key}/members/{admin_id}",
        json={"role": "CONTRIBUTOR"},
        headers={"X-CSRF-Token": csrf},
    )
    assert demote.status_code == 409
    assert demote.json()["error_code"] == "LAST_PROJECT_ADMIN"

    rem = client.delete(f"/api/v1/projects/{key}/members/{admin_id}", headers={"X-CSRF-Token": csrf})
    assert rem.status_code == 409
    assert rem.json()["error_code"] == "LAST_PROJECT_ADMIN"

    # Adding a second member succeeds
    add = client.post(
        f"/api/v1/projects/{key}/members",
        json={"user_id": dev_id, "role": "CONTRIBUTOR"},
        headers={"X-CSRF-Token": csrf},
    )
    assert add.status_code == 201
    assert add.json()["role"] == "CONTRIBUTOR"
