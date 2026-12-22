"""Reports (burndown, velocity, cycle-time, workload), portfolio RBAC & sanitized CSV/JSON export tests."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.projects.models import Project
from aegispm.projects.service import create_project
from aegispm.rbac.models import ProjectMembership
from aegispm.reports.export_service import sanitize_csv_cell
from aegispm.reports.models import DailyBurndownPoint, SprintReportSnapshot
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from aegispm.sprints.models import Sprint
from aegispm.tickets.models import Ticket
from tests.conftest import run_async


def _seed_reports_workspace() -> dict[str, str]:
    suffix = uuid.uuid4().hex[:4].upper()
    pw = "ReportStrongPass!2026"
    key_a = f"RP{suffix}"
    key_b = f"RX{suffix}"
    emails = {
        "admin": f"rpadmin.{suffix.lower()}@office.local",
        "lead": f"rplead.{suffix.lower()}@office.local",
        "dev": f"rpdev.{suffix.lower()}@office.local",
        "outsider": f"rpout.{suffix.lower()}@office.local",
        "auditor": f"rpaud.{suffix.lower()}@office.local",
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
                g_role = (
                    "ORG_ADMIN"
                    if role_key == "admin"
                    else ("ORG_AUDITOR" if role_key == "auditor" else "ORG_MEMBER")
                )
                await ensure_user(
                    s,
                    org_id=res.org_id,
                    email=em,
                    display_name=f"Report {role_key}",
                    global_role=g_role,
                    status="ACTIVE",
                    password=pw,
                )
            users = {
                u.email: u
                for u in (await s.scalars(select(User).where(User.email.in_(list(emails.values()))))).all()
            }
            p_a = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users[emails["lead"]].id,
                key=key_a,
                name="Reports Primary Scrum",
                description=None,
                template_type="SOFTWARE_SCRUM",
                auditor_visible=True,
            )
            await create_project(
                s,
                org_id=res.org_id,
                creator_id=users[emails["outsider"]].id,
                key=key_b,
                name="Secret Non-Auditor Project",
                description=None,
                template_type="SOFTWARE_KANBAN",
                auditor_visible=False,
            )
            s.add(
                ProjectMembership(
                    project_id=p_a.id,
                    user_id=users[emails["dev"]].id,
                    role="CONTRIBUTOR",
                )
            )
            await s.commit()

    run_async(_seed())
    return {"pw": pw, "key_a": key_a, "key_b": key_b, **emails}


def _login(client: TestClient, email: str, pw: str) -> dict[str, str]:
    login_ip_limiter.reset()
    r = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    return {"X-CSRF-Token": csrf}


def test_sanitize_csv_cell_neutralizes_formula_prefixes() -> None:
    assert sanitize_csv_cell("=1+1") == "'=1+1"
    assert sanitize_csv_cell("+cmd|' /C calc'!A0") == "'+cmd|' /C calc'!A0"
    assert sanitize_csv_cell("-2+3") == "'-2+3"
    assert sanitize_csv_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert sanitize_csv_cell("\t=1+1") == "'\t=1+1"
    assert sanitize_csv_cell("  =HYPERLINK()") == "'  =HYPERLINK()"
    assert sanitize_csv_cell("Normal ticket title") == "Normal ticket title"
    assert sanitize_csv_cell(None) == ""


def test_reports_burndown_velocity_cycle_workload_portfolio_and_export(client: TestClient) -> None:
    ws = _seed_reports_workspace()
    headers = _login(client, ws["lead"], ws["pw"])

    # Create tickets including one with formula injection payload in title
    t_keys: list[str] = []
    titles = [
        "=1+1 Formula Injection Title",
        "Completed Fast Ticket",
        "Aging Blocked Ticket",
        "Workload Item 1",
        "Workload Item 2",
    ]
    for idx, title in enumerate(titles):
        resp = client.post(
            f"/api/v1/projects/{ws['key_a']}/tickets",
            headers=headers,
            json={
                "type": "STORY",
                "title": title,
                "priority": "HIGH" if idx == 2 else "MEDIUM",
                "story_points": 5,
            },
        )
        assert resp.status_code == 201, resp.text
        t_keys.append(resp.json()["key"])

    # Seed historical completed sprint snapshot, active sprint with burndown, completed & aging tickets
    async def _enrich() -> str:
        async with get_session_factory()() as s:
            proj = await s.scalar(select(Project).where(Project.key == ws["key_a"]))
            dev = await s.scalar(select(User).where(User.email == ws["dev"]))
            assert proj is not None and dev is not None
            today = datetime.now(UTC).date()
            past_sprint = Sprint(
                project_id=proj.id,
                name="Sprint 11",
                status="COMPLETED",
                start_date=today - timedelta(days=20),
                end_date=today - timedelta(days=7),
                committed_points=20,
                started_at=datetime.now(UTC) - timedelta(days=20),
                completed_at=datetime.now(UTC) - timedelta(days=7),
            )
            active_sprint = Sprint(
                project_id=proj.id,
                name="Sprint 12",
                status="ACTIVE",
                start_date=today - timedelta(days=3),
                end_date=today + timedelta(days=10),
                committed_points=25,
                started_at=datetime.now(UTC) - timedelta(days=3),
            )
            s.add_all([past_sprint, active_sprint])
            await s.flush()

            s.add(
                SprintReportSnapshot(
                    sprint_id=past_sprint.id,
                    project_id=proj.id,
                    snapshot_date=today - timedelta(days=7),
                    total_points=20,
                    completed_points=18,
                    scope_added_points=3,
                    scope_removed_points=1,
                    metrics_json={"rolled_over_tickets": 1},
                )
            )
            s.add(
                DailyBurndownPoint(
                    sprint_id=active_sprint.id,
                    project_id=proj.id,
                    point_date=today - timedelta(days=2),
                    total_points=25,
                    remaining_points=25,
                    completed_points=0,
                    total_tickets=5,
                    remaining_tickets=5,
                )
            )

            now = datetime.now(UTC)
            await s.execute(
                update(Ticket)
                .where(Ticket.project_id == proj.id)
                .values(sprint_id=active_sprint.id, assignee_id=dev.id)
            )
            # Mark second ticket DONE with 2-day cycle time
            await s.execute(
                update(Ticket)
                .where(Ticket.key == t_keys[1])
                .values(
                    status_key="DONE",
                    started_at=now - timedelta(days=3),
                    completed_at=now - timedelta(days=1),
                )
            )
            # Mark third ticket BLOCKED for 5 days (aging > 3 days)
            await s.execute(
                update(Ticket)
                .where(Ticket.key == t_keys[2])
                .values(
                    status_key="BLOCKED",
                    blocker_reason="Waiting on vendor",
                    blocked_since=now - timedelta(days=5),
                    updated_at=now - timedelta(days=5),
                )
            )
            await s.commit()
            return str(active_sprint.id)

    active_sprint_id = run_async(_enrich())

    # 1. Burndown
    r_burn = client.get(f"/api/v1/projects/{ws['key_a']}/reports/burndown?sprint_id={active_sprint_id}")
    assert r_burn.status_code == 200, r_burn.text
    burn = r_burn.json()
    assert burn["sprint_name"] == "Sprint 12"
    assert burn["committed_points"] == 25
    assert len(burn["points"]) >= 2
    assert burn["points"][-1]["remaining_points"] == 20

    # 2. Velocity
    r_vel = client.get(f"/api/v1/projects/{ws['key_a']}/reports/velocity")
    assert r_vel.status_code == 200, r_vel.text
    vel = r_vel.json()
    assert len(vel["sprints"]) == 1
    assert vel["sprints"][0]["completed_points"] == 18
    assert vel["completion_rate_pct"] == 90.0

    # 3. Cycle-Time & Aging
    r_ct = client.get(f"/api/v1/projects/{ws['key_a']}/reports/cycle-time?days=30&aging_threshold_days=3")
    assert r_ct.status_code == 200, r_ct.text
    ct = r_ct.json()
    assert ct["sample_size"] == 1
    assert 1.9 <= ct["median_days"] <= 2.1
    assert any(t["key"] == t_keys[2] and t["is_blocked"] for t in ct["stuck_tickets"])

    # 4. Workload (dev has 4 active tickets * 5 pts = 20 pts > 13 -> overloaded)
    r_wl = client.get(f"/api/v1/projects/{ws['key_a']}/reports/workload")
    assert r_wl.status_code == 200, r_wl.text
    wl = r_wl.json()
    dev_row = next(m for m in wl["members"] if m["email"] == ws["dev"])
    assert dev_row["active_tickets"] == 4
    assert dev_row["story_points"] == 20
    assert dev_row["overloaded"] is True

    # 5. CSV & JSON exports with BOM + formula sanitization
    r_csv = client.get(f"/api/v1/projects/{ws['key_a']}/export/tickets?format=csv")
    assert r_csv.status_code == 200
    assert r_csv.content.startswith(b"\xef\xbb\xbf")
    parsed = list(csv.reader(io.StringIO(r_csv.content.decode("utf-8-sig"))))
    titles_exported = [row[2] for row in parsed[1:]]
    assert "'=1+1 Formula Injection Title" in titles_exported

    r_json = client.get(f"/api/v1/projects/{ws['key_a']}/reports/export?report=velocity&format=json")
    assert r_json.status_code == 200
    assert r_json.json()["project_key"] == ws["key_a"]

    # 6. Portfolio RBAC isolation & 404 invisibility
    r_port_lead = client.get("/api/v1/portfolio")
    assert r_port_lead.status_code == 200
    lead_keys = [p["project_key"] for p in r_port_lead.json()["projects"]]
    assert ws["key_a"] in lead_keys
    assert ws["key_b"] not in lead_keys

    # Outsider gets 404 on project A reports and sees only key_b in portfolio
    _login(client, ws["outsider"], ws["pw"])
    assert client.get(f"/api/v1/projects/{ws['key_a']}/reports/velocity").status_code == 404
    assert client.get(f"/api/v1/projects/{ws['key_a']}/export/tickets?format=csv").status_code == 404
    out_keys = [p["project_key"] for p in client.get("/api/v1/portfolio").json()["projects"]]
    assert ws["key_b"] in out_keys
    assert ws["key_a"] not in out_keys

    # Auditor sees auditor_visible project A, NOT private project B
    _login(client, ws["auditor"], ws["pw"])
    aud_keys = [p["project_key"] for p in client.get("/api/v1/portfolio").json()["projects"]]
    assert ws["key_a"] in aud_keys
    assert ws["key_b"] not in aud_keys
