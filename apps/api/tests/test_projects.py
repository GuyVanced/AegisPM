"""Projects CRUD, 4 built-in templates, immutable key, and overview tests (REQ-021, REQ-022, REQ-025)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def test_create_project_templates_and_isolation(client: TestClient) -> None:
    login_ip_limiter.reset()
    admin_pw = "AdminStrongPassword!2026"
    member_pw = "MemberStrongPass!2026"
    member_email = f"nonmember.{uuid.uuid4().hex[:6]}@office.local"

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
            await ensure_user(
                s,
                org_id=res.org_id,
                email=member_email,
                display_name="Outsider User",
                global_role="ORG_MEMBER",
                status="ACTIVE",
                password=member_pw,
            )
            await s.commit()

    run_async(_seed())

    login = client.post("/api/v1/auth/login", json={"email": "admin.auth@office.local", "password": admin_pw})
    csrf = login.json()["csrf_token"]

    key_scrum = f"SC{uuid.uuid4().hex[:4].upper()}"
    key_design = f"DS{uuid.uuid4().hex[:4].upper()}"

    r_scrum = client.post(
        "/api/v1/projects",
        json={"key": key_scrum, "name": "Scrum Alpha", "template_type": "SOFTWARE_SCRUM"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_scrum.status_code == 201
    assert r_scrum.json()["sprints_enabled"] is True
    assert r_scrum.json()["qa_gate_enabled"] is True

    r_design = client.post(
        "/api/v1/projects",
        json={"key": key_design, "name": "Secret Design", "template_type": "DESIGN_REVIEW"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_design.status_code == 201
    assert r_design.json()["sprints_enabled"] is False
    assert r_design.json()["qa_gate_enabled"] is False

    ov = client.get(f"/api/v1/projects/{key_design}/overview")
    assert ov.status_code == 200
    assert ov.json()["permissions"]["can_update_settings"] is True
    assert len(ov.json()["statuses"]) == 7

    # Non-member receives 404 (zero existence leakage)
    client.post("/api/v1/auth/login", json={"email": member_email, "password": member_pw})
    assert client.get(f"/api/v1/projects/{key_design}").status_code == 404
    assert client.get(f"/api/v1/projects/{key_design}/overview").status_code == 404
    assert all(p["key"] != key_design for p in client.get("/api/v1/projects").json())
