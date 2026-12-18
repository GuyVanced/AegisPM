"""Project settings, label palette, archival freeze, and unarchive tests (REQ-024, REQ-026, REQ-030)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from aegispm.identity.service import ensure_org_and_admin
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def test_project_settings_labels_and_archival_freeze(client: TestClient) -> None:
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

    key = f"AR{uuid.uuid4().hex[:4].upper()}"
    assert (
        client.post(
            "/api/v1/projects",
            json={"key": key, "name": "Archive Test", "template_type": "GENERAL_OPS"},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 201
    )

    # Immutable key rejected by extra="forbid"
    bad_patch = client.patch(
        f"/api/v1/projects/{key}/settings",
        json={"key": "NEWKEY"},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_patch.status_code == 422

    # Approved semantic label token works; unapproved fails 422
    assert (
        client.post(
            f"/api/v1/projects/{key}/labels",
            json={"name": "urgent-ops", "color_token": "amber"},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/projects/{key}/labels",
            json={"name": "bad-color", "color_token": "purple"},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 422
    )

    # Archive project -> mutating actions rejected with 409 PROJECT_ARCHIVED
    arch = client.post(f"/api/v1/projects/{key}/archive", headers={"X-CSRF-Token": csrf})
    assert arch.status_code == 200
    assert arch.json()["status"] == "ARCHIVED"

    frozen = client.patch(
        f"/api/v1/projects/{key}/settings",
        json={"name": "Should Fail"},
        headers={"X-CSRF-Token": csrf},
    )
    assert frozen.status_code == 409
    assert frozen.json()["error_code"] == "PROJECT_ARCHIVED"

    # Hard delete blocked with 409
    assert client.delete(f"/api/v1/projects/{key}", headers={"X-CSRF-Token": csrf}).status_code == 409

    # ORG_ADMIN unarchives -> mutations work again
    unarch = client.post(f"/api/v1/projects/{key}/unarchive", headers={"X-CSRF-Token": csrf})
    assert unarch.status_code == 200
    assert unarch.json()["status"] == "ACTIVE"
