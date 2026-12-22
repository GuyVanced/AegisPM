"""Tests for Aegis CSV, Jira CSV, and Trello JSON importer API & CLI (TASK-040)."""

from __future__ import annotations

import json
import pathlib
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from typer.testing import CliRunner

from aegispm.cli import app as cli_app
from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.notifications.models import NotificationOutbox, ProjectSlackBinding
from aegispm.projects.models import Project
from aegispm.projects.service import create_project
from aegispm.rbac.models import ProjectMembership
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def _seed_import_workspace() -> dict[str, str]:
    suffix = uuid.uuid4().hex[:4].upper()
    pw = "ImportStrongPass!2026"
    key = f"IM{suffix}"
    emails = {
        "lead": f"imlead.{suffix.lower()}@office.local",
        "dev": f"imdev.{suffix.lower()}@office.local",
        "outsider": f"imout.{suffix.lower()}@office.local",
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
            for role_key, em in emails.items():
                await ensure_user(
                    s,
                    org_id=res.org_id,
                    email=em,
                    display_name=f"Import {role_key}",
                    global_role="ORG_MEMBER",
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
                creator_id=users[emails["lead"]].id,
                key=key,
                name="Import Target Project",
                description=None,
                template_type="SOFTWARE_SCRUM",
            )
            s.add(
                ProjectMembership(
                    project_id=proj.id,
                    user_id=users[emails["dev"]].id,
                    role="CONTRIBUTOR",
                )
            )
            # Active Slack binding to verify imports suppress Slack outbox floods
            s.add(
                ProjectSlackBinding(
                    project_id=proj.id,
                    slack_channel_id=f"C_IMP_{suffix}",
                    slack_channel_name=f"proj-imp-{suffix.lower()}",
                    is_private=True,
                    status="ACTIVE",
                    created_by=users[emails["lead"]].id,
                )
            )
            await s.commit()

    run_async(_seed())
    return {"pw": pw, "key": key, **emails}


def _login(client: TestClient, email: str, pw: str) -> dict[str, str]:
    login_ip_limiter.reset()
    r = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    return {"X-CSRF-Token": csrf}


def test_jira_csv_dry_run_errors_and_idempotent_execute_suppresses_slack(client: TestClient) -> None:
    ws = _seed_import_workspace()
    headers = _login(client, ws["lead"], ws["pw"])

    bad_csv = (
        "Issue key,Summary,Issue Type,Status,Priority,Assignee,Story Points,Due Date\n"
        f"JIRA-1,Valid imported story,Story,To Do,Highest,{ws['dev']},5,2026-12-30\n"
        "JIRA-2,,Bug,UnknownStatus,InvalidPrio,ghost@office.local,abc,not-a-date\n"
    )
    r_bad = client.post(
        f"/api/v1/projects/{ws['key']}/imports/dry-run",
        headers=headers,
        json={"format": "jira-csv", "content": bad_csv},
    )
    assert r_bad.status_code == 200, r_bad.text
    d_bad = r_bad.json()
    assert d_bad["valid_count"] == 1
    assert d_bad["error_count"] >= 5
    assert "ghost@office.local" in d_bad["unmapped_assignees"]
    assert all(e["row_number"] == 3 for e in d_bad["errors"])

    # Execute with errors fails 422 cleanly
    r_fail = client.post(
        f"/api/v1/projects/{ws['key']}/imports/execute",
        headers=headers,
        json={"format": "jira-csv", "content": bad_csv},
    )
    assert r_fail.status_code == 422

    # Valid Jira CSV with custom status mapping + unmapped assignee
    good_csv = (
        "Issue key,Summary,Description,Issue Type,Status,Priority,Assignee,Story Points,Due Date\n"
        f"JIRA-10,Migrate auth billing,Detailed notes,Story,Backlog Queue,Highest,{ws['dev']},5,2026-12-30\n"
        "JIRA-11,Fix invoice rounding,Rounding bug,Bug,In Progress,High,unmapped@office.local,3,\n"
    )
    status_map = {"Backlog Queue": "TODO"}

    r_dry = client.post(
        f"/api/v1/projects/{ws['key']}/imports/dry-run",
        headers=headers,
        json={"format": "jira-csv", "content": good_csv, "status_map": status_map},
    )
    assert r_dry.status_code == 200
    assert r_dry.json()["valid_count"] == 2
    assert r_dry.json()["error_count"] == 0
    assert r_dry.json()["unmapped_assignees"] == ["unmapped@office.local"]

    # Execute run 1
    r_exec1 = client.post(
        f"/api/v1/projects/{ws['key']}/imports/execute",
        headers=headers,
        json={"format": "jira-csv", "content": good_csv, "status_map": status_map},
    )
    assert r_exec1.status_code == 201, r_exec1.text
    ex1 = r_exec1.json()
    assert ex1["created_count"] == 2
    assert ex1["skipped_duplicate_count"] == 0
    assert ex1["slack_suppressed"] is True

    # Execute run 2 (idempotent deduplication -> 0 created, 2 skipped)
    r_exec2 = client.post(
        f"/api/v1/projects/{ws['key']}/imports/execute",
        headers=headers,
        json={"format": "jira-csv", "content": good_csv, "status_map": status_map},
    )
    assert r_exec2.status_code == 201
    ex2 = r_exec2.json()
    assert ex2["created_count"] == 0
    assert ex2["skipped_duplicate_count"] == 2

    # Verify zero Slack outbox messages created for this project
    async def _outbox_count() -> int:
        async with get_session_factory()() as s:
            proj = await s.scalar(select(Project).where(Project.key == ws["key"]))
            assert proj is not None
            c = await s.scalar(
                select(func.count()).select_from(NotificationOutbox).where(
                    NotificationOutbox.project_id == proj.id
                )
            )
            return int(c or 0)

    assert run_async(_outbox_count()) == 0

    # RBAC: contributor forbidden (403), outsider invisible (404)
    h_dev = _login(client, ws["dev"], ws["pw"])
    assert (
        client.post(
            f"/api/v1/projects/{ws['key']}/imports/dry-run",
            headers=h_dev,
            json={"format": "jira-csv", "content": good_csv, "status_map": status_map},
        ).status_code
        == 403
    )
    h_out = _login(client, ws["outsider"], ws["pw"])
    assert (
        client.post(
            f"/api/v1/projects/{ws['key']}/imports/dry-run",
            headers=h_out,
            json={"format": "jira-csv", "content": good_csv, "status_map": status_map},
        ).status_code
        == 404
    )


def test_trello_json_and_cli_import(client: TestClient, tmp_path: pathlib.Path) -> None:
    ws = _seed_import_workspace()
    headers = _login(client, ws["lead"], ws["pw"])

    trello_board = {
        "lists": [{"id": "l1", "name": "To Do"}, {"id": "l2", "name": "Doing"}],
        "cards": [
            {
                "id": "card_001",
                "name": "Design dashboard cards",
                "desc": "Industrial slate layout",
                "idList": "l1",
                "due": "2026-12-28T00:00:00.000Z",
                "labels": [{"name": "High"}],
                "closed": False,
            },
            {
                "id": "card_002",
                "name": "Archived card should skip",
                "desc": "",
                "idList": "l1",
                "closed": True,
            },
        ],
    }
    r_tr = client.post(
        f"/api/v1/projects/{ws['key']}/imports/execute",
        headers=headers,
        json={"format": "trello-json", "content": json.dumps(trello_board)},
    )
    assert r_tr.status_code == 201, r_tr.text
    assert r_tr.json()["created_count"] == 1

    # CLI test (`aegis-cli import --dry-run` & `--execute`)
    csv_file = tmp_path / "aegis_import.csv"
    csv_file.write_text(
        "external_ref,title,type,status,priority,story_points\n"
        "CLI-1,CLI imported task,TASK,TODO,MEDIUM,2\n",
        encoding="utf-8",
    )
    runner = CliRunner()
    res_dry = runner.invoke(
        cli_app,
        ["import", "--project", ws["key"], "--format", "aegis-csv", "--file", str(csv_file), "--dry-run"],
    )
    assert res_dry.exit_code == 0, res_dry.output
    assert '"valid_count": 1' in res_dry.output

    res_exec = runner.invoke(
        cli_app,
        ["import", "--project", ws["key"], "--format", "aegis-csv", "--file", str(csv_file), "--execute"],
    )
    assert res_exec.exit_code == 0, res_exec.output
    assert '"created_count": 1' in res_exec.output

    # Re-run CLI execute -> 0 created, 1 skipped
    res_exec2 = runner.invoke(
        cli_app,
        ["import", "--project", ws["key"], "--format", "aegis-csv", "--file", str(csv_file), "--execute"],
    )
    assert res_exec2.exit_code == 0, res_exec2.output
    assert '"created_count": 0' in res_exec2.output
    assert '"skipped_duplicate_count": 1' in res_exec2.output
