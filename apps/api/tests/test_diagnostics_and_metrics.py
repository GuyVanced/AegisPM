"""Tests for Admin Diagnostics API, worker heartbeat, redacted error capture & /metrics (TASK-041)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from typer.testing import CliRunner

from aegispm.cli import app as cli_app
from aegispm.diagnostics.service import record_app_error, upsert_worker_heartbeat
from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.notifications.models import ProjectSlackBinding
from aegispm.projects.service import create_project
from aegispm.shared.db import get_session_factory
from aegispm.shared.metrics import redact_error_message
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def _seed_diag_workspace() -> dict[str, str]:
    suffix = uuid.uuid4().hex[:4].upper()
    pw = "DiagStrongPass!2026"
    key = f"DG{suffix}"
    emails = {
        "admin": f"dgadmin.{suffix.lower()}@office.local",
        "auditor": f"dgaud.{suffix.lower()}@office.local",
        "member": f"dgmem.{suffix.lower()}@office.local",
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
            for rk, em in emails.items():
                g_role = (
                    "ORG_ADMIN" if rk == "admin" else ("ORG_AUDITOR" if rk == "auditor" else "ORG_MEMBER")
                )
                await ensure_user(
                    s,
                    org_id=res.org_id,
                    email=em,
                    display_name=f"Diag {rk}",
                    global_role=g_role,
                    status="ACTIVE",
                    password=pw,
                )
            users = {
                u.email: u
                for u in (await s.scalars(select(User).where(User.email.in_(list(emails.values()))))).all()
            }
            proj = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users[emails["admin"]].id,
                key=key,
                name="Diag Slack Degraded Project",
                description=None,
                template_type="SOFTWARE_KANBAN",
            )
            s.add(
                ProjectSlackBinding(
                    project_id=proj.id,
                    slack_channel_id=f"C_DG_{suffix}",
                    slack_channel_name=f"proj-dg-{suffix.lower()}",
                    is_private=True,
                    status="DEGRADED",
                    created_by=users[emails["admin"]].id,
                )
            )
            await upsert_worker_heartbeat(s, details={"slack_mode": "fake"})
            fake_bot = "xoxb" + "-123456-secret"
            fake_bot_2 = "xoxb" + "-999999-secret"
            await record_app_error(
                s,
                route="/api/v1/test-err",
                error_type="RuntimeError",
                message=f"Failure with token={fake_bot} and Bearer eyJhbGciOi",
                request_id="req_test_1",
            )
            await record_app_error(
                s,
                route="/api/v1/test-err",
                error_type="RuntimeError",
                message=f"Failure with token={fake_bot_2} and Bearer eyJhbGciOi",
                request_id="req_test_2",
            )
            await s.commit()

    run_async(_seed())
    return {"pw": pw, "key": key, **emails}


def _login(client: TestClient, email: str, pw: str) -> None:
    login_ip_limiter.reset()
    r = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text


def test_error_redaction_strips_tokens_and_passwords() -> None:
    bot_tok = "xoxb" + "-111-222"
    app_tok = "xapp" + "-1-aaa"
    raw = f"Auth fail Bearer abc.def.ghi {bot_tok} {app_tok} aegis_pat_secret123 password=MySecret!"
    redacted = redact_error_message(raw)
    assert "abc.def.ghi" not in redacted
    assert bot_tok not in redacted
    assert app_tok not in redacted
    assert "aegis_pat_secret123" not in redacted
    assert "MySecret!" not in redacted


def test_diagnostics_rbac_payload_maintenance_cli_and_metrics(client: TestClient) -> None:
    ws = _seed_diag_workspace()

    # Record backup & restore verification via CLI
    runner = CliRunner()
    r_bk = runner.invoke(
        cli_app,
        [
            "record-maintenance",
            "--type",
            "BACKUP",
            "--status",
            "SUCCESS",
            "--label",
            "nightly-test",
            "--size-bytes",
            "4096",
        ],
    )
    assert r_bk.exit_code == 0, r_bk.output

    r_rv = runner.invoke(
        cli_app,
        [
            "record-maintenance",
            "--type",
            "RESTORE_VERIFY",
            "--status",
            "SUCCESS",
            "--label",
            "drill-test",
        ],
    )
    assert r_rv.exit_code == 0, r_rv.output

    # Unauthenticated -> 401
    assert client.get("/api/v1/admin/diagnostics").status_code == 401

    # ORG_MEMBER -> 403
    _login(client, ws["member"], ws["pw"])
    assert client.get("/api/v1/admin/diagnostics").status_code == 403

    # ORG_AUDITOR -> 200
    _login(client, ws["auditor"], ws["pw"])
    assert client.get("/api/v1/admin/diagnostics").status_code == 200

    # ORG_ADMIN -> 200 with full live diagnostics payload
    _login(client, ws["admin"], ws["pw"])
    resp = client.get("/api/v1/admin/diagnostics")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["db_status"] == "ok"
    assert body["worker"]["status"] == "healthy"
    assert body["storage"]["total_bytes"] > 0
    assert body["backup_stale"] is False
    assert body["last_backup"]["status"] == "SUCCESS"
    assert body["last_restore_verify"]["status"] == "SUCCESS"
    assert any(b["project_key"] == ws["key"] for b in body["degraded_bindings"])
    assert any(
        e["route"] == "/api/v1/test-err" and e["occurrences"] >= 2 and "xoxb-" not in e["message_redacted"]
        for e in body["recent_errors"]
    )

    # /metrics returns live Prometheus exposition text
    m = client.get("/metrics")
    assert m.status_code == 200
    assert "aegis_up 1" in m.text
    assert "aegis_outbox_queue_depth" in m.text
    assert "aegis_http_requests_total" in m.text
