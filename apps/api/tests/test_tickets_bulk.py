"""Bulk ticket mutations, per-ticket RBAC/FSM partial failures, and sprint assignment tests (TASK-030)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from aegispm.audit.models import AuditEvent
from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.projects.models import Label, Project
from aegispm.projects.service import create_project
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from aegispm.tickets.bulk_service import bulk_mutate_tickets
from aegispm.tickets.schemas import TicketBulkMutateRequest
from tests.conftest import run_async


def _seed_bulk_workspace() -> dict[str, str]:
    suffix = uuid.uuid4().hex[:4].upper()
    pw = "BulkStrongPass!2026"
    key_main = f"BK{suffix}"
    key_other = f"BO{suffix}"
    emails = {
        "padmin": f"bkadmin.{suffix.lower()}@office.local",
        "lead": f"bklead.{suffix.lower()}@office.local",
        "qa": f"bkqa.{suffix.lower()}@office.local",
        "contrib": f"bkdev.{suffix.lower()}@office.local",
        "viewer": f"bkview.{suffix.lower()}@office.local",
    }

    ids: dict[str, str] = {}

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
                    display_name=f"Bulk {k}",
                    global_role="ORG_MEMBER",
                    status="ACTIVE",
                    password=pw,
                )
            users = {
                u.email: u
                for u in (await s.scalars(select(User).where(User.email.in_(list(emails.values()))))).all()
            }
            p_main = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users[emails["padmin"]].id,
                key=key_main,
                name="Bulk Scrum Project",
                description=None,
                template_type="SOFTWARE_SCRUM",
            )
            p_main.qa_gate_enabled = True
            p_other = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users[emails["padmin"]].id,
                key=key_other,
                name="Other Scrum Project",
                description=None,
                template_type="SOFTWARE_SCRUM",
            )
            s.add_all(
                [
                    ProjectMembership(
                        project_id=p_main.id,
                        user_id=users[emails["lead"]].id,
                        role="PROJECT_LEAD",
                    ),
                    ProjectMembership(
                        project_id=p_main.id,
                        user_id=users[emails["qa"]].id,
                        role="QA_REVIEWER",
                    ),
                    ProjectMembership(
                        project_id=p_main.id,
                        user_id=users[emails["contrib"]].id,
                        role="CONTRIBUTOR",
                    ),
                    ProjectMembership(
                        project_id=p_main.id,
                        user_id=users[emails["viewer"]].id,
                        role="VIEWER",
                    ),
                    ProjectMembership(
                        project_id=p_other.id,
                        user_id=users[emails["lead"]].id,
                        role="PROJECT_LEAD",
                    ),
                ]
            )
            lbl_a = Label(project_id=p_main.id, name="backend", color_token="blue")
            lbl_b = Label(project_id=p_main.id, name="urgent-fix", color_token="red")
            s.add_all([lbl_a, lbl_b])
            await s.flush()
            ids["org_id"] = str(res.org_id)
            ids["project_id"] = str(p_main.id)
            ids["contrib_id"] = str(users[emails["contrib"]].id)
            ids["lead_id"] = str(users[emails["lead"]].id)
            ids["label_a"] = str(lbl_a.id)
            ids["label_b"] = str(lbl_b.id)
            await s.commit()

    run_async(_seed())
    return {
        "pw": pw,
        "key_main": key_main,
        "key_other": key_other,
        **ids,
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
    *,
    story_points: int = 3,
    priority: str = "MEDIUM",
) -> dict[str, Any]:
    resp = client.post(
        f"/api/v1/projects/{project_key}/tickets",
        headers={"X-CSRF-Token": csrf},
        json={"title": title, "type": "STORY", "priority": priority, "story_points": story_points},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()  # type: ignore[no-any-return]


def _transition(
    client: TestClient,
    csrf: str,
    ticket_key: str,
    version: int,
    to_status: str,
) -> dict[str, Any]:
    resp = client.post(
        f"/api/v1/tickets/{ticket_key}/transition",
        headers={"X-CSRF-Token": csrf, "If-Match": f'W/"{version}"'},
        json={"to_status": to_status},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()  # type: ignore[no-any-return]


def test_bulk_mutate_rbac_enforced(client: TestClient) -> None:
    ws = _seed_bulk_workspace()
    lead_csrf = _login(client, ws["email_lead"], ws["pw"])
    t1 = _create_ticket(client, lead_csrf, ws["key_main"], "RBAC target ticket")

    for role_key in ("email_contrib", "email_qa", "email_viewer"):
        csrf = _login(client, ws[role_key], ws["pw"])
        denied = client.post(
            f"/api/v1/projects/{ws['key_main']}/tickets/bulk",
            headers={"X-CSRF-Token": csrf},
            json={"ticket_keys": [t1["key"]], "priority": "HIGH"},
        )
        assert denied.status_code == 403, (
            f"Expected 403 for {role_key}, got {denied.status_code}: {denied.text}"
        )

    # PROJECT_LEAD and PROJECT_ADMIN succeed
    lead_csrf = _login(client, ws["email_lead"], ws["pw"])
    ok_lead = client.post(
        f"/api/v1/projects/{ws['key_main']}/tickets/bulk",
        headers={"X-CSRF-Token": lead_csrf},
        json={"ticket_keys": [t1["key"]], "priority": "HIGH"},
    )
    assert ok_lead.status_code == 200, ok_lead.text
    assert ok_lead.json()["succeeded_count"] == 1

    admin_csrf = _login(client, ws["email_padmin"], ws["pw"])
    ok_admin = client.post(
        f"/api/v1/projects/{ws['key_main']}/tickets/bulk",
        headers={"X-CSRF-Token": admin_csrf},
        json={"ticket_keys": [t1["key"]], "priority": "URGENT"},
    )
    assert ok_admin.status_code == 200, ok_admin.text
    assert ok_admin.json()["succeeded"][0]["priority"] == "URGENT"


def test_bulk_partial_failures_fsm_guards_and_audit(client: TestClient) -> None:
    ws = _seed_bulk_workspace()
    csrf = _login(client, ws["email_lead"], ws["pw"])

    t_ready = _create_ticket(client, csrf, ws["key_main"], "In progress ticket")
    t_ready = _transition(client, csrf, str(t_ready["key"]), int(t_ready["version"]), "IN_PROGRESS")
    t_backlog = _create_ticket(client, csrf, ws["key_main"], "Still in backlog")

    # Bulk transition to DONE: t_ready (IN_PROGRESS -> DONE) succeeds for Lead;
    # t_backlog (BACKLOG -> DONE without fast_close) fails FSM guard; missing key fails 404.
    resp = client.post(
        f"/api/v1/projects/{ws['key_main']}/tickets/bulk",
        headers={"X-CSRF-Token": csrf},
        json={
            "ticket_keys": [t_ready["key"], t_backlog["key"], f"{ws['key_main']}-9999"],
            "status_key": "DONE",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total_requested"] == 3
    assert body["succeeded_count"] == 1
    assert body["failed_count"] == 2
    assert body["succeeded_keys"] == [t_ready["key"]]
    assert body["succeeded"][0]["status_key"] == "DONE"
    assert body["succeeded"][0]["version"] == int(t_ready["version"]) + 1

    failures_by_key = {f["ticket_key"]: f for f in body["failures"]}
    assert str(t_backlog["key"]) in failures_by_key
    assert failures_by_key[str(t_backlog["key"])]["code"]
    assert failures_by_key[str(t_backlog["key"])]["reason"]
    assert failures_by_key[f"{ws['key_main']}-9999"]["code"] == "TICKET_NOT_FOUND"

    # Failing ticket must remain untouched in DB (same status & version)
    unchanged = client.get(f"/api/v1/tickets/{t_backlog['key']}")
    assert unchanged.status_code == 200
    assert unchanged.json()["status_key"] == "BACKLOG"
    assert unchanged.json()["version"] == t_backlog["version"]

    # Audit log contains ticket.bulk_updated for t_ready and NOT for t_backlog
    async def _check_audit() -> tuple[int, int]:
        async with get_session_factory()() as s:
            ok_events = list(
                (
                    await s.scalars(
                        select(AuditEvent).where(
                            AuditEvent.action == "ticket.bulk_updated",
                            AuditEvent.resource_id == str(t_ready["id"]),
                        )
                    )
                ).all()
            )
            fail_events = list(
                (
                    await s.scalars(
                        select(AuditEvent).where(
                            AuditEvent.action == "ticket.bulk_updated",
                            AuditEvent.resource_id == str(t_backlog["id"]),
                        )
                    )
                ).all()
            )
            return len(ok_events), len(fail_events)

    ok_cnt, fail_cnt = run_async(_check_audit())
    assert ok_cnt == 1
    assert fail_cnt == 0

    # Missing blocker_reason when transitioning to BLOCKED fails per-ticket FSM guard
    t_ip = _create_ticket(client, csrf, ws["key_main"], "Will try block without reason")
    t_ip = _transition(client, csrf, str(t_ip["key"]), int(t_ip["version"]), "IN_PROGRESS")
    blocked_resp = client.post(
        f"/api/v1/projects/{ws['key_main']}/tickets/bulk",
        headers={"X-CSRF-Token": csrf},
        json={"ticket_keys": [t_ip["key"]], "status_key": "BLOCKED"},
    )
    assert blocked_resp.status_code == 200
    assert blocked_resp.json()["succeeded_count"] == 0
    assert blocked_resp.json()["failures"][0]["code"] == "BLOCKER_REASON_REQUIRED"


def test_bulk_per_ticket_qa_gate_rbac_isolation(client: TestClient) -> None:
    """Verify per-ticket QA approval gate enforcement inside bulk_mutate_tickets."""
    ws = _seed_bulk_workspace()
    csrf = _login(client, ws["email_lead"], ws["pw"])

    t_in_prog = _create_ticket(client, csrf, ws["key_main"], "Blocked by QA gate")
    t_in_prog = _transition(client, csrf, str(t_in_prog["key"]), int(t_in_prog["version"]), "IN_PROGRESS")

    t_already_done = _create_ticket(client, csrf, ws["key_main"], "Already done ticket")
    t_already_done = _transition(
        client,
        csrf,
        str(t_already_done["key"]),
        int(t_already_done["version"]),
        "IN_PROGRESS",
    )
    t_already_done = _transition(
        client,
        csrf,
        str(t_already_done["key"]),
        int(t_already_done["version"]),
        "DONE",
    )

    async def _run_as_contributor() -> dict[str, object]:
        async with get_session_factory()() as s:
            project = await s.scalar(select(Project).where(Project.id == uuid.UUID(ws["project_id"])))
            assert project is not None
            contrib_actor = Actor(
                user_id=uuid.UUID(ws["contrib_id"]),
                org_id=uuid.UUID(ws["org_id"]),
                email=ws["email_contrib"],
                display_name="Bulk contrib",
                global_role="ORG_MEMBER",
                auth_method="session",
                token_scopes=(),
            )
            result = await bulk_mutate_tickets(
                s,
                project=project,
                role="CONTRIBUTOR",
                actor=contrib_actor,
                payload=TicketBulkMutateRequest(
                    ticket_keys=[str(t_in_prog["key"]), str(t_already_done["key"])],
                    status_key="DONE",
                    priority="HIGH",
                ),
            )
            return result.model_dump(mode="json")

    res = run_async(_run_as_contributor())
    assert res["succeeded_keys"] == [t_already_done["key"]]
    failures = res["failures"]
    assert isinstance(failures, list) and len(failures) == 1
    assert failures[0]["ticket_key"] == t_in_prog["key"]
    assert failures[0]["code"] == "QA_GATE_REQUIRED"
    assert failures[0]["status"] == 403


def test_bulk_assignee_priority_and_label_modes(client: TestClient) -> None:
    ws = _seed_bulk_workspace()
    csrf = _login(client, ws["email_lead"], ws["pw"])
    t1 = _create_ticket(client, csrf, ws["key_main"], "Label & assignee target 1")
    t2 = _create_ticket(client, csrf, ws["key_main"], "Label & assignee target 2")

    # Empty bulk mutation rejected with 422
    empty_resp = client.post(
        f"/api/v1/projects/{ws['key_main']}/tickets/bulk",
        headers={"X-CSRF-Token": csrf},
        json={"ticket_keys": [t1["key"]]},
    )
    assert empty_resp.status_code == 422
    assert empty_resp.json()["error_code"] == "EMPTY_BULK_MUTATION"

    # Replace labels + set assignee + set priority
    r1 = client.post(
        f"/api/v1/projects/{ws['key_main']}/tickets/bulk",
        headers={"X-CSRF-Token": csrf},
        json={
            "ticket_keys": [t1["key"], t2["key"]],
            "assignee_id": ws["contrib_id"],
            "priority": "URGENT",
            "label_ids": [ws["label_a"]],
            "label_mode": "replace",
        },
    )
    assert r1.status_code == 200, r1.text
    for item in r1.json()["succeeded"]:
        assert item["assignee_id"] == ws["contrib_id"]
        assert item["priority"] == "URGENT"
        assert [lbl["id"] for lbl in item["labels"]] == [ws["label_a"]]

    # Add label_b
    r2 = client.post(
        f"/api/v1/projects/{ws['key_main']}/tickets/bulk",
        headers={"X-CSRF-Token": csrf},
        json={
            "ticket_keys": [t1["key"]],
            "label_ids": [ws["label_b"]],
            "label_mode": "add",
        },
    )
    assert r2.status_code == 200, r2.text
    assert {lbl["id"] for lbl in r2.json()["succeeded"][0]["labels"]} == {ws["label_a"], ws["label_b"]}

    # Remove label_a and unassign (assignee_id: null)
    r3 = client.post(
        f"/api/v1/projects/{ws['key_main']}/tickets/bulk",
        headers={"X-CSRF-Token": csrf},
        json={
            "ticket_keys": [t1["key"]],
            "assignee_id": None,
            "label_ids": [ws["label_a"]],
            "label_mode": "remove",
        },
    )
    assert r3.status_code == 200, r3.text
    item = r3.json()["succeeded"][0]
    assert item["assignee_id"] is None
    assert [lbl["id"] for lbl in item["labels"]] == [ws["label_b"]]


def test_sprint_assignment_and_scope_events_via_patch_and_bulk(client: TestClient) -> None:
    ws = _seed_bulk_workspace()
    csrf = _login(client, ws["email_lead"], ws["pw"])

    # Create sprints in main project and another project
    s_active = client.post(
        f"/api/v1/projects/{ws['key_main']}/sprints",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": "Sprint Active",
            "capacity_points": 20,
            "start_date": "2026-12-21",
            "end_date": "2027-01-04",
        },
    )
    assert s_active.status_code == 201, s_active.text
    active_id = s_active.json()["id"]
    t_seed = _create_ticket(client, csrf, ws["key_main"], "Planned sprint seed ticket", story_points=3)
    seed_assign = client.patch(
        f"/api/v1/tickets/{t_seed['key']}",
        headers={"X-CSRF-Token": csrf, "If-Match": f'W/"{t_seed["version"]}"'},
        json={"sprint_id": active_id},
    )
    assert seed_assign.status_code == 200, seed_assign.text
    start_resp = client.post(
        f"/api/v1/projects/{ws['key_main']}/sprints/{active_id}/start",
        headers={"X-CSRF-Token": csrf},
    )
    assert start_resp.status_code == 200, start_resp.text

    s_other = client.post(
        f"/api/v1/projects/{ws['key_other']}/sprints",
        headers={"X-CSRF-Token": csrf},
        json={"name": "Foreign Sprint"},
    )
    assert s_other.status_code == 201, s_other.text
    other_sprint_id = s_other.json()["id"]

    t_patch = _create_ticket(client, csrf, ws["key_main"], "Single PATCH sprint ticket", story_points=5)
    t_bulk = _create_ticket(client, csrf, ws["key_main"], "Bulk sprint ticket", story_points=8)
    t_backlog = _create_ticket(client, csrf, ws["key_main"], "Stays in backlog", story_points=2)

    # 1. Cross-project sprint assignment rejected on PATCH and bulk
    bad_patch = client.patch(
        f"/api/v1/tickets/{t_patch['key']}",
        headers={"X-CSRF-Token": csrf, "If-Match": f'W/"{t_patch["version"]}"'},
        json={"sprint_id": other_sprint_id},
    )
    assert bad_patch.status_code == 422
    assert bad_patch.json()["error_code"] == "INVALID_SPRINT"

    bad_bulk = client.post(
        f"/api/v1/projects/{ws['key_main']}/tickets/bulk",
        headers={"X-CSRF-Token": csrf},
        json={"ticket_keys": [t_bulk["key"]], "sprint_id": other_sprint_id},
    )
    assert bad_bulk.status_code == 422
    assert bad_bulk.json()["error_code"] == "INVALID_SPRINT"

    # 2. Single PATCH into ACTIVE sprint records ADDED scope event
    patch_in = client.patch(
        f"/api/v1/tickets/{t_patch['key']}",
        headers={"X-CSRF-Token": csrf, "If-Match": f'W/"{t_patch["version"]}"'},
        json={"sprint_id": active_id},
    )
    assert patch_in.status_code == 200, patch_in.text
    assert patch_in.json()["sprint_id"] == active_id

    # 3. Bulk assign into ACTIVE sprint records ADDED scope event
    bulk_in = client.post(
        f"/api/v1/projects/{ws['key_main']}/tickets/bulk",
        headers={"X-CSRF-Token": csrf},
        json={"ticket_keys": [t_bulk["key"]], "sprint_id": active_id},
    )
    assert bulk_in.status_code == 200, bulk_in.text
    assert bulk_in.json()["succeeded"][0]["sprint_id"] == active_id

    # 4. Query filters: ?sprint_id=... and ?backlog_only=true
    in_sprint_list = client.get(f"/api/v1/projects/{ws['key_main']}/tickets", params={"sprint_id": active_id})
    assert in_sprint_list.status_code == 200
    assert {item["key"] for item in in_sprint_list.json()["items"]} == {
        t_seed["key"],
        t_patch["key"],
        t_bulk["key"],
    }

    backlog_list = client.get(f"/api/v1/projects/{ws['key_main']}/tickets", params={"backlog_only": "true"})
    assert backlog_list.status_code == 200
    assert [item["key"] for item in backlog_list.json()["items"]] == [t_backlog["key"]]

    # 5. Single PATCH out of ACTIVE sprint (sprint_id: null) records REMOVED
    patch_out = client.patch(
        f"/api/v1/tickets/{t_patch['key']}",
        headers={"X-CSRF-Token": csrf, "If-Match": f'W/"{patch_in.json()["version"]}"'},
        json={"sprint_id": None},
    )
    assert patch_out.status_code == 200, patch_out.text
    assert patch_out.json()["sprint_id"] is None

    # 6. Bulk remove out of ACTIVE sprint (sprint_id: null) records REMOVED
    bulk_out = client.post(
        f"/api/v1/projects/{ws['key_main']}/tickets/bulk",
        headers={"X-CSRF-Token": csrf},
        json={"ticket_keys": [t_bulk["key"]], "sprint_id": None},
    )
    assert bulk_out.status_code == 200, bulk_out.text
    assert bulk_out.json()["succeeded"][0]["sprint_id"] is None

    # Verify all 4 scope events (2 ADDED, 2 REMOVED)
    scope_resp = client.get(f"/api/v1/projects/{ws['key_main']}/sprints/{active_id}/scope-events")
    assert scope_resp.status_code == 200, scope_resp.text
    events = [
        (ev["ticket_key"], ev["change_type"], ev["story_points_at_change"])
        for ev in scope_resp.json()["items"]
    ]
    assert events == [
        (t_patch["key"], "ADDED", 5),
        (t_bulk["key"], "ADDED", 8),
        (t_patch["key"], "REMOVED", 5),
        (t_bulk["key"], "REMOVED", 8),
    ]

    # 7. Complete the sprint, then ensure assigning to COMPLETED sprint fails with 409
    complete_resp = client.post(
        f"/api/v1/projects/{ws['key_main']}/sprints/{active_id}/complete",
        headers={"X-CSRF-Token": csrf},
        json={"rollover_destination": "BACKLOG"},
    )
    assert complete_resp.status_code == 200, complete_resp.text

    completed_patch = client.patch(
        f"/api/v1/tickets/{t_patch['key']}",
        headers={"X-CSRF-Token": csrf, "If-Match": f'W/"{patch_out.json()["version"]}"'},
        json={"sprint_id": active_id},
    )
    assert completed_patch.status_code == 409
    assert completed_patch.json()["error_code"] == "INVALID_SPRINT_TRANSITION"

    completed_bulk = client.post(
        f"/api/v1/projects/{ws['key_main']}/tickets/bulk",
        headers={"X-CSRF-Token": csrf},
        json={"ticket_keys": [t_bulk["key"]], "sprint_id": active_id},
    )
    assert completed_bulk.status_code == 409
    assert completed_bulk.json()["error_code"] == "INVALID_SPRINT_TRANSITION"
