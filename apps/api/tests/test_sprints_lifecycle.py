"""Sprint lifecycle, RBAC, scope-change tagging, and atomic rollover tests (TASK-029)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from aegispm.audit.models import AuditEvent
from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.projects.service import create_project
from aegispm.rbac.models import ProjectMembership
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from aegispm.tickets.models import Ticket
from tests.conftest import run_async


def _seed_sprint_workspace() -> dict[str, str]:
    suffix = uuid.uuid4().hex[:4].upper()
    pw = "SprintStrongPass!2026"
    key_scrum = f"SP{suffix}"
    key_kanban = f"KB{suffix}"
    key_other = f"OT{suffix}"
    emails = {
        "padmin": f"spadmin.{suffix.lower()}@office.local",
        "lead": f"splead.{suffix.lower()}@office.local",
        "contrib": f"spdev.{suffix.lower()}@office.local",
        "outsider": f"spout.{suffix.lower()}@office.local",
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
            for k, em in emails.items():
                await ensure_user(
                    s,
                    org_id=res.org_id,
                    email=em,
                    display_name=f"Sprint {k}",
                    global_role="ORG_MEMBER",
                    status="ACTIVE",
                    password=pw,
                )
            users = {
                u.email: u
                for u in (await s.scalars(select(User).where(User.email.in_(list(emails.values()))))).all()
            }
            p_scrum = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users[emails["padmin"]].id,
                key=key_scrum,
                name="Scrum Sprint Project",
                description=None,
                template_type="SOFTWARE_SCRUM",
            )
            p_kanban = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users[emails["padmin"]].id,
                key=key_kanban,
                name="Kanban No-Sprint Project",
                description=None,
                template_type="SOFTWARE_KANBAN",
            )
            p_other = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users[emails["outsider"]].id,
                key=key_other,
                name="Other Private Project",
                description=None,
                template_type="SOFTWARE_SCRUM",
            )
            s.add_all(
                [
                    ProjectMembership(
                        project_id=p_scrum.id,
                        user_id=users[emails["lead"]].id,
                        role="PROJECT_LEAD",
                    ),
                    ProjectMembership(
                        project_id=p_scrum.id,
                        user_id=users[emails["contrib"]].id,
                        role="CONTRIBUTOR",
                    ),
                    ProjectMembership(
                        project_id=p_kanban.id,
                        user_id=users[emails["lead"]].id,
                        role="PROJECT_LEAD",
                    ),
                    ProjectMembership(
                        project_id=p_other.id,
                        user_id=users[emails["lead"]].id,
                        role="PROJECT_LEAD",
                    ),
                ]
            )
            await s.commit()

    run_async(_seed())
    return {
        "pw": pw,
        "key_scrum": key_scrum,
        "key_kanban": key_kanban,
        "key_other": key_other,
        **{f"email_{k}": v for k, v in emails.items()},
    }


def _login(client: TestClient, email: str, password: str) -> str:
    login_ip_limiter.reset()
    client.cookies.clear()
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return str(resp.json()["csrf_token"])


def _create_ticket(
    client: TestClient,
    csrf: str,
    project_key: str,
    title: str,
    story_points: int = 3,
) -> dict[str, object]:
    resp = client.post(
        f"/api/v1/projects/{project_key}/tickets",
        headers={"X-CSRF-Token": csrf},
        json={"title": title, "type": "STORY", "priority": "MEDIUM", "story_points": story_points},
    )
    assert resp.status_code == 201, resp.text
    data: dict[str, object] = resp.json()
    return data


def _force_ticket_status(ticket_id: str, status_key: str) -> None:
    async def _upd() -> None:
        async with get_session_factory()() as s:
            await s.execute(
                update(Ticket).where(Ticket.id == uuid.UUID(ticket_id)).values(status_key=status_key)
            )
            await s.commit()

    run_async(_upd())


def _get_ticket_row(ticket_id: str) -> Ticket:
    async def _get() -> Ticket:
        async with get_session_factory()() as s:
            row = await s.scalar(select(Ticket).where(Ticket.id == uuid.UUID(ticket_id)))
            assert row is not None
            return row

    return run_async(_get())


def _audit_actions_for(resource_id: str) -> list[str]:
    async def _list() -> list[str]:
        async with get_session_factory()() as s:
            rows = (
                await s.scalars(
                    select(AuditEvent.action)
                    .where(AuditEvent.resource_type == "sprint", AuditEvent.resource_id == resource_id)
                    .order_by(AuditEvent.created_at.asc())
                )
            ).all()
            return list(rows)

    return run_async(_list())


def test_sprint_lifecycle_scope_changes_atomic_rollover_and_rbac(client: TestClient) -> None:
    env = _seed_sprint_workspace()
    key = env["key_scrum"]

    # Contributor cannot manage sprints (403); outsider gets 404 (project invisibility)
    csrf_contrib = _login(client, env["email_contrib"], env["pw"])
    r_deny = client.post(
        f"/api/v1/projects/{key}/sprints",
        headers={"X-CSRF-Token": csrf_contrib},
        json={"name": "Unauthorized Sprint"},
    )
    assert r_deny.status_code == 403

    _login(client, env["email_outsider"], env["pw"])
    assert client.get(f"/api/v1/projects/{key}/sprints").status_code == 404

    # PROJECT_LEAD creates Sprint 1 and Sprint 2
    csrf_lead = _login(client, env["email_lead"], env["pw"])
    r_s1 = client.post(
        f"/api/v1/projects/{key}/sprints",
        headers={"X-CSRF-Token": csrf_lead},
        json={"name": "Sprint 1", "goal": "Ship core auth", "capacity_points": 20},
    )
    assert r_s1.status_code == 201, r_s1.text
    s1_id = r_s1.json()["id"]

    r_s2 = client.post(
        f"/api/v1/projects/{key}/sprints",
        headers={"X-CSRF-Token": csrf_lead},
        json={
            "name": "Sprint 2",
            "start_date": "2026-02-01",
            "end_date": "2026-02-14",
        },
    )
    assert r_s2.status_code == 201, r_s2.text
    s2_id = r_s2.json()["id"]

    # Guards: cannot start without dates, cannot start empty sprint
    r_nodates = client.post(
        f"/api/v1/projects/{key}/sprints/{s1_id}/start",
        headers={"X-CSRF-Token": csrf_lead},
        json={},
    )
    assert r_nodates.status_code == 422
    assert r_nodates.json()["error_code"] == "SPRINT_DATES_REQUIRED"

    r_empty = client.post(
        f"/api/v1/projects/{key}/sprints/{s1_id}/start",
        headers={"X-CSRF-Token": csrf_lead},
        json={"start_date": "2026-01-15", "end_date": "2026-01-29"},
    )
    assert r_empty.status_code == 422
    assert r_empty.json()["error_code"] == "SPRINT_EMPTY"

    # Create tickets and assign t1 (5 pts) & t2 (3 pts) to PLANNED Sprint 1 -> no scope events yet
    t1 = _create_ticket(client, csrf_lead, key, "Done story", story_points=5)
    t2 = _create_ticket(client, csrf_lead, key, "Rollover story", story_points=3)
    t3 = _create_ticket(client, csrf_lead, key, "Mid-sprint added", story_points=8)
    t4 = _create_ticket(client, csrf_lead, key, "Mid-sprint removed", story_points=2)

    r_add_plan = client.post(
        f"/api/v1/projects/{key}/sprints/{s1_id}/tickets",
        headers={"X-CSRF-Token": csrf_lead},
        json={"ticket_ids": [t1["id"], t2["id"], t4["id"]]},
    )
    assert r_add_plan.status_code == 200, r_add_plan.text
    assert r_add_plan.json()["metrics"]["total_tickets"] == 3
    assert r_add_plan.json()["metrics"]["total_points"] == 10

    r_ev_plan = client.get(f"/api/v1/projects/{key}/sprints/{s1_id}/scope-events")
    assert r_ev_plan.status_code == 200
    assert r_ev_plan.json()["items"] == []

    # Start Sprint 1 -> ACTIVE, committed_points == 10
    r_start = client.post(
        f"/api/v1/projects/{key}/sprints/{s1_id}/start",
        headers={"X-CSRF-Token": csrf_lead},
        json={"start_date": "2026-01-15", "end_date": "2026-01-29"},
    )
    assert r_start.status_code == 200, r_start.text
    assert r_start.json()["status"] == "ACTIVE"
    assert r_start.json()["committed_points"] == 10

    # Second ACTIVE sprint in same project rejected (409 ACTIVE_SPRINT_EXISTS)
    r_add_s2 = client.post(
        f"/api/v1/projects/{key}/sprints/{s2_id}/tickets",
        headers={"X-CSRF-Token": csrf_lead},
        json={"ticket_ids": [t3["id"]]},
    )
    assert r_add_s2.status_code == 200
    r_dup_active = client.post(
        f"/api/v1/projects/{key}/sprints/{s2_id}/start",
        headers={"X-CSRF-Token": csrf_lead},
        json={},
    )
    assert r_dup_active.status_code == 409
    assert r_dup_active.json()["error_code"] == "ACTIVE_SPRINT_EXISTS"

    # Mid-sprint scope changes on ACTIVE Sprint 1: add t3 (8 pts) and remove t4 (2 pts)
    r_mid_add = client.post(
        f"/api/v1/projects/{key}/sprints/{s1_id}/tickets",
        headers={"X-CSRF-Token": csrf_lead},
        json={"ticket_ids": [t3["id"]]},
    )
    assert r_mid_add.status_code == 200
    r_mid_rem = client.delete(
        f"/api/v1/projects/{key}/sprints/{s1_id}/tickets/{t4['id']}",
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_mid_rem.status_code == 200

    r_scope = client.get(f"/api/v1/projects/{key}/sprints/{s1_id}/scope-events")
    assert r_scope.status_code == 200
    events = r_scope.json()["items"]
    assert [(e["change_type"], e["story_points_at_change"]) for e in events] == [
        ("ADDED", 8),
        ("REMOVED", 2),
    ]

    # Mark t1 DONE; t2 (3 pts) and t3 (8 pts) remain incomplete -> complete Sprint 1 rolling over to Sprint 2
    _force_ticket_status(str(t1["id"]), "DONE")
    r_complete = client.post(
        f"/api/v1/projects/{key}/sprints/{s1_id}/complete",
        headers={"X-CSRF-Token": csrf_lead},
        json={"rollover_destination": "NEXT_SPRINT", "target_sprint_id": s2_id},
    )
    assert r_complete.status_code == 200, r_complete.text
    comp = r_complete.json()
    assert comp["sprint"]["status"] == "COMPLETED"
    assert comp["rolled_over_ticket_count"] == 2
    assert set(comp["rolled_over_ticket_keys"]) == {str(t2["key"]), str(t3["key"])}
    snap = comp["snapshot"]
    assert snap["total_points"] == 16
    assert snap["completed_points"] == 5
    assert snap["scope_added_points"] == 8
    assert snap["scope_removed_points"] == 2
    assert snap["metrics_json"]["committed_points"] == 10
    assert snap["metrics_json"]["rolled_over_tickets"] == 2

    # Verify DB state: t1 stayed in Sprint 1 (rollover=0); t2 & t3 moved to Sprint 2 (rollover=1)
    row_t1 = _get_ticket_row(str(t1["id"]))
    row_t2 = _get_ticket_row(str(t2["id"]))
    row_t3 = _get_ticket_row(str(t3["id"]))
    assert str(row_t1.sprint_id) == s1_id and row_t1.rollover_count == 0
    assert str(row_t2.sprint_id) == s2_id and row_t2.rollover_count == 1
    assert str(row_t3.sprint_id) == s2_id and row_t3.rollover_count == 1

    # Snapshot readable via GET /snapshot; COMPLETED sprint cannot restart or edit (409)
    r_snap = client.get(f"/api/v1/projects/{key}/sprints/{s1_id}/snapshot")
    assert r_snap.status_code == 200
    assert r_snap.json()["completed_points"] == 5

    assert (
        client.post(
            f"/api/v1/projects/{key}/sprints/{s1_id}/start",
            headers={"X-CSRF-Token": csrf_lead},
            json={},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/projects/{key}/sprints/{s1_id}",
            headers={"X-CSRF-Token": csrf_lead},
            json={"name": "Mutated"},
        ).status_code
        == 409
    )

    # Only PROJECT_ADMIN can archive COMPLETED sprint (PROJECT_LEAD gets 403)
    assert (
        client.post(
            f"/api/v1/projects/{key}/sprints/{s1_id}/archive",
            headers={"X-CSRF-Token": csrf_lead},
        ).status_code
        == 403
    )

    csrf_admin = _login(client, env["email_padmin"], env["pw"])
    r_arch = client.post(
        f"/api/v1/projects/{key}/sprints/{s1_id}/archive",
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert r_arch.status_code == 200
    assert r_arch.json()["status"] == "ARCHIVED"

    # Archived hidden by default in list, visible with include_archived=true
    r_list_default = client.get(f"/api/v1/projects/{key}/sprints")
    assert all(s["id"] != s1_id for s in r_list_default.json()["items"])
    r_list_all = client.get(f"/api/v1/projects/{key}/sprints?include_archived=true")
    assert any(s["id"] == s1_id for s in r_list_all.json()["items"])

    actions = _audit_actions_for(s1_id)
    assert {"sprint.created", "sprint.started", "sprint.completed", "sprint.archived"}.issubset(set(actions))


def test_kanban_disabled_cancel_planned_and_cross_project_isolation(client: TestClient) -> None:
    env = _seed_sprint_workspace()
    csrf_lead = _login(client, env["email_lead"], env["pw"])

    # Kanban project (sprints_enabled=false) rejects sprint creation with 409 SPRINTS_DISABLED
    r_kanban = client.post(
        f"/api/v1/projects/{env['key_kanban']}/sprints",
        headers={"X-CSRF-Token": csrf_lead},
        json={"name": "Forbidden Sprint"},
    )
    assert r_kanban.status_code == 409
    assert r_kanban.json()["error_code"] == "SPRINTS_DISABLED"

    # Cancel planned sprint returns tickets to backlog and archives sprint
    key_a = env["key_scrum"]
    key_b = env["key_other"]
    r_sp = client.post(
        f"/api/v1/projects/{key_a}/sprints",
        headers={"X-CSRF-Token": csrf_lead},
        json={"name": "Cancelled Sprint"},
    )
    assert r_sp.status_code == 201
    sp_a_id = r_sp.json()["id"]

    t_a = _create_ticket(client, csrf_lead, key_a, "Planned ticket", story_points=3)
    t_b = _create_ticket(client, csrf_lead, key_b, "Other project ticket", story_points=5)

    # Cross-project ticket assignment fails with 404
    r_xassign = client.post(
        f"/api/v1/projects/{key_a}/sprints/{sp_a_id}/tickets",
        headers={"X-CSRF-Token": csrf_lead},
        json={"ticket_ids": [t_b["id"]]},
    )
    assert r_xassign.status_code == 404

    # Assign same-project ticket then cancel planned sprint -> ticket returns to backlog
    assert (
        client.post(
            f"/api/v1/projects/{key_a}/sprints/{sp_a_id}/tickets",
            headers={"X-CSRF-Token": csrf_lead},
            json={"ticket_ids": [t_a["id"]]},
        ).status_code
        == 200
    )
    r_cancel = client.post(
        f"/api/v1/projects/{key_a}/sprints/{sp_a_id}/cancel",
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_cancel.status_code == 200
    assert r_cancel.json()["status"] == "ARCHIVED"
    assert _get_ticket_row(str(t_a["id"])).sprint_id is None

    # Cross-project sprint access returns 404
    r_xget = client.get(f"/api/v1/projects/{key_b}/sprints/{sp_a_id}")
    assert r_xget.status_code == 404

    # Cross-project rollover target rejected with 422 INVALID_ROLLOVER_TARGET
    r_sp_b = client.post(
        f"/api/v1/projects/{key_b}/sprints",
        headers={"X-CSRF-Token": csrf_lead},
        json={"name": "Other Planned"},
    )
    sp_b_id = r_sp_b.json()["id"]
    r_sp_a2 = client.post(
        f"/api/v1/projects/{key_a}/sprints",
        headers={"X-CSRF-Token": csrf_lead},
        json={"name": "Active A2", "start_date": "2026-03-01", "end_date": "2026-03-14"},
    )
    sp_a2_id = r_sp_a2.json()["id"]
    client.post(
        f"/api/v1/projects/{key_a}/sprints/{sp_a2_id}/tickets",
        headers={"X-CSRF-Token": csrf_lead},
        json={"ticket_ids": [t_a["id"]]},
    )
    assert (
        client.post(
            f"/api/v1/projects/{key_a}/sprints/{sp_a2_id}/start",
            headers={"X-CSRF-Token": csrf_lead},
            json={},
        ).status_code
        == 200
    )
    r_xroll = client.post(
        f"/api/v1/projects/{key_a}/sprints/{sp_a2_id}/complete",
        headers={"X-CSRF-Token": csrf_lead},
        json={"rollover_destination": "NEXT_SPRINT", "target_sprint_id": sp_b_id},
    )
    assert r_xroll.status_code == 422
    assert r_xroll.json()["error_code"] == "INVALID_ROLLOVER_TARGET"

    # Complete with BACKLOG destination succeeds and sets sprint_id=None, rollover_count=1
    r_backlog = client.post(
        f"/api/v1/projects/{key_a}/sprints/{sp_a2_id}/complete",
        headers={"X-CSRF-Token": csrf_lead},
        json={"rollover_destination": "BACKLOG"},
    )
    assert r_backlog.status_code == 200
    row_ta = _get_ticket_row(str(t_a["id"]))
    assert row_ta.sprint_id is None and row_ta.rollover_count == 1
