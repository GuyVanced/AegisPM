"""Exhaustive 300+ cell RBAC matrix and live Postgres HTTP isolation suite (REQ-012, REQ-019)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.projects.service import create_project
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.pdp import authorize_global, authorize_project
from aegispm.rbac.policy_matrix import GLOBAL_MATRIX, GLOBAL_ROLES, PROJECT_MATRIX, PROJECT_ROLES
from aegispm.rbac.schemas import Actor, ProjectContext
from aegispm.shared.db import get_session_factory
from aegispm.shared.errors import AegisError
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async

_GLOBAL_CELLS = [
    (role, action, decision)
    for action, roles in GLOBAL_MATRIX.items()
    for role in GLOBAL_ROLES
    for decision in [roles[role]]
]

_PROJECT_CELLS = [
    (role, action, override, decision)
    for action, roles in PROJECT_MATRIX.items()
    for role in PROJECT_ROLES
    for override in (False, True)
    for decision in [roles[role]]
]


@pytest.mark.parametrize(("role", "action", "expected"), _GLOBAL_CELLS)
def test_global_pdp_matrix_cells(role: str, action: str, expected: str) -> None:
    actor = Actor(
        user_id=uuid.uuid4(),
        org_id=uuid.uuid4(),
        email="matrix@office.local",
        display_name="Matrix",
        global_role=role,
        auth_method="session",
    )
    if expected == "ALLOW":
        authorize_global(actor, action)
    elif expected == "OWN":
        authorize_global(actor, action, target_user_id=actor.user_id)
        with pytest.raises(AegisError) as exc_other:
            authorize_global(actor, action, target_user_id=uuid.uuid4())
        assert exc_other.value.status == 403
    else:
        with pytest.raises(AegisError) as exc:
            authorize_global(actor, action)
        assert exc.value.status == 403


@pytest.mark.parametrize(("role", "action", "override", "expected"), _PROJECT_CELLS)
def test_project_pdp_matrix_cells(role: str, action: str, override: bool, expected: str) -> None:
    org_id = uuid.uuid4()
    actor = Actor(
        user_id=uuid.uuid4(),
        org_id=org_id,
        email="matrix@office.local",
        display_name="Matrix",
        global_role="ORG_ADMIN" if (override and role == "NON_MEMBER") else "ORG_MEMBER",
        auth_method="session",
    )
    proj = ProjectContext(
        id=uuid.uuid4(),
        org_id=org_id,
        key="MAT",
        status="ACTIVE",
        sprints_enabled=True,
        qa_gate_enabled=True,
        auditor_visible=False,
    )
    mem_role = None if role == "NON_MEMBER" else role

    if expected == "ALLOW":
        assert authorize_project(actor, action, proj, mem_role, override=override) is False
    elif expected == "OVERRIDE":
        if override and actor.global_role == "ORG_ADMIN":
            assert authorize_project(actor, action, proj, mem_role, override=True) is True
        else:
            with pytest.raises(AegisError) as exc:
                authorize_project(actor, action, proj, mem_role, override=override)
            assert exc.value.status == (403 if action == "project:unarchive" else 404)
    else:
        with pytest.raises(AegisError) as exc:
            authorize_project(actor, action, proj, mem_role, override=override)
        assert exc.value.status == (404 if mem_role is None else 403)


def test_live_http_rbac_isolation_across_projects(client: TestClient) -> None:
    login_ip_limiter.reset()
    pw = "MatrixStrongPass!2026"
    suffix = uuid.uuid4().hex[:4].upper()
    key_a = f"MA{suffix}"
    key_b = f"MB{suffix}"
    secret_name_b = f"SecretNDAProjectB-{suffix}"

    personas = {
        "p_admin": f"padmin.{suffix}@office.local",
        "p_lead": f"plead.{suffix}@office.local",
        "p_qa": f"pqa.{suffix}@office.local",
        "p_contrib": f"pcontrib.{suffix}@office.local",
        "p_viewer": f"pviewer.{suffix}@office.local",
        "auditor": f"auditor.{suffix}@office.local",
        "outsider": f"outsider.{suffix}@office.local",
    }

    async def _seed() -> None:
        async with get_session_factory()() as s:
            res = await ensure_org_and_admin(
                s,
                org_name="Test Org",
                org_slug="office-engineering",
                timezone="UTC",
                admin_email="admin.auth@office.local",
                admin_name="Auth Admin",
                admin_password=pw,
            )
            for k, em in personas.items():
                g_role = "ORG_AUDITOR" if k == "auditor" else "ORG_MEMBER"
                await ensure_user(
                    s,
                    org_id=res.org_id,
                    email=em,
                    display_name=k,
                    global_role=g_role,
                    status="ACTIVE",
                    password=pw,
                )
            await s.flush()

            users = {
                k: await s.scalar(select(User).where(User.email == em.lower())) for k, em in personas.items()
            }
            p_a = await create_project(
                s,
                org_id=res.org_id,
                creator_id=res.admin_user_id,
                key=key_a,
                name="Matrix Alpha",
                description="Public internal",
                template_type="SOFTWARE_SCRUM",
            )
            await create_project(
                s,
                org_id=res.org_id,
                creator_id=res.admin_user_id,
                key=key_b,
                name=secret_name_b,
                description="Confidential",
                template_type="DESIGN_REVIEW",
                auditor_visible=False,
            )
            role_map = {
                "p_admin": "PROJECT_ADMIN",
                "p_lead": "PROJECT_LEAD",
                "p_qa": "QA_REVIEWER",
                "p_contrib": "CONTRIBUTOR",
                "p_viewer": "VIEWER",
            }
            for k, rname in role_map.items():
                u = users[k]
                assert u is not None
                s.add(ProjectMembership(project_id=p_a.id, user_id=u.id, role=rname))
            await s.commit()

    run_async(_seed())

    def _login(em: str) -> str:
        r = client.post("/api/v1/auth/login", json={"email": em, "password": pw})
        assert r.status_code == 200
        return str(r.json()["csrf_token"])

    # Every non-member targeting PROJ_B gets 404 with zero secret leakage
    for persona in ("p_admin", "p_lead", "p_qa", "p_contrib", "p_viewer", "auditor", "outsider"):
        csrf = _login(personas[persona])
        for resp in (
            client.get(f"/api/v1/projects/{key_b}"),
            client.get(f"/api/v1/projects/{key_b}/overview"),
            client.get(f"/api/v1/projects/{key_b}/members"),
            client.patch(
                f"/api/v1/projects/{key_b}/settings",
                json={"name": "Hijack"},
                headers={"X-CSRF-Token": csrf},
            ),
        ):
            assert resp.status_code == 404, f"{persona} got {resp.status_code} on {key_b}"
            assert secret_name_b not in resp.text
            assert key_b not in resp.text

    # Role-specific allow/deny checks on PROJ_A
    csrf_lead = _login(personas["p_lead"])
    assert (
        client.post(
            f"/api/v1/projects/{key_a}/labels",
            json={"name": f"lbl-{suffix}", "color_token": "cobalt"},
            headers={"X-CSRF-Token": csrf_lead},
        ).status_code
        == 201
    )
    assert (
        client.patch(
            f"/api/v1/projects/{key_a}/settings",
            json={"name": "Renamed"},
            headers={"X-CSRF-Token": csrf_lead},
        ).status_code
        == 403
    )

    csrf_viewer = _login(personas["p_viewer"])
    assert client.get(f"/api/v1/projects/{key_a}/overview").status_code == 200
    assert (
        client.post(
            f"/api/v1/projects/{key_a}/labels",
            json={"name": "nope", "color_token": "amber"},
            headers={"X-CSRF-Token": csrf_viewer},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/admin/audit-events").status_code == 403
