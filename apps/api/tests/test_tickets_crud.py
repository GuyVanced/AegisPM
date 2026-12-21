"""Tickets CRUD, atomic PROJ-123 keys, optimistic concurrency, subtasks, labels, LexoRank & RBAC tests."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from aegispm.audit.models import AuditEvent
from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.projects.models import Label
from aegispm.projects.service import create_project
from aegispm.rbac.models import ProjectMembership
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from aegispm.tickets.models import Ticket
from tests.conftest import run_async


def _seed_ticket_workspace() -> dict[str, str]:
    suffix = uuid.uuid4().hex[:4].upper()
    pw = "TicketStrongPass!2026"
    key_a = f"TA{suffix}"
    key_b = f"TB{suffix}"

    emails = {
        "padmin": f"tadmin.{suffix.lower()}@office.local",
        "lead": f"tlead.{suffix.lower()}@office.local",
        "qa": f"tqa.{suffix.lower()}@office.local",
        "contrib1": f"tdev1.{suffix.lower()}@office.local",
        "contrib2": f"tdev2.{suffix.lower()}@office.local",
        "viewer": f"tview.{suffix.lower()}@office.local",
        "outsider": f"tout.{suffix.lower()}@office.local",
        "deactivated": f"tdead.{suffix.lower()}@office.local",
    }
    ids: dict[str, str] = {
        "pw": pw,
        "key_a": key_a,
        "key_b": key_b,
        **{f"email_{k}": v for k, v in emails.items()},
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
                status = "DEACTIVATED" if k == "deactivated" else "ACTIVE"
                await ensure_user(
                    s,
                    org_id=res.org_id,
                    email=em,
                    display_name=f"User {k}",
                    global_role="ORG_MEMBER",
                    status=status,
                    password=pw,
                )
            await s.flush()

            users: dict[str, User] = {}
            for k, em in emails.items():
                u = await s.scalar(select(User).where(User.email == em.lower()))
                assert u is not None
                users[k] = u
                ids[f"id_{k}"] = str(u.id)

            proj_a = await create_project(
                s,
                org_id=res.org_id,
                creator_id=res.admin_user_id,
                key=key_a,
                name="Tickets Alpha",
                description="Scrum project for ticket CRUD tests",
                template_type="SOFTWARE_SCRUM",
            )
            proj_b = await create_project(
                s,
                org_id=res.org_id,
                creator_id=res.admin_user_id,
                key=key_b,
                name=f"ConfidentialProject-{suffix}",
                description="Hidden isolated project",
                template_type="DESIGN_REVIEW",
            )
            ids["proj_a_id"] = str(proj_a.id)
            ids["proj_b_id"] = str(proj_b.id)

            memberships = [
                (proj_a.id, users["padmin"].id, "PROJECT_ADMIN"),
                (proj_a.id, users["lead"].id, "PROJECT_LEAD"),
                (proj_a.id, users["qa"].id, "QA_REVIEWER"),
                (proj_a.id, users["contrib1"].id, "CONTRIBUTOR"),
                (proj_a.id, users["contrib2"].id, "CONTRIBUTOR"),
                (proj_a.id, users["viewer"].id, "VIEWER"),
                (proj_a.id, users["deactivated"].id, "CONTRIBUTOR"),
                (proj_b.id, users["outsider"].id, "PROJECT_ADMIN"),
            ]
            for pid, uid, role in memberships:
                s.add(ProjectMembership(project_id=pid, user_id=uid, role=role))

            lbl_a1 = Label(project_id=proj_a.id, name="backend", color_token="cobalt")
            lbl_a2 = Label(project_id=proj_a.id, name="api", color_token="amber")
            lbl_b1 = Label(project_id=proj_b.id, name="secret-lbl", color_token="slate")
            s.add_all([lbl_a1, lbl_a2, lbl_b1])
            await s.flush()
            ids["lbl_a1"] = str(lbl_a1.id)
            ids["lbl_a2"] = str(lbl_a2.id)
            ids["lbl_b1"] = str(lbl_b1.id)
            await s.commit()

    run_async(_seed())
    return ids


def _login(client: TestClient, email: str, password: str) -> str:
    login_ip_limiter.reset()
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return str(resp.json()["csrf_token"])


def test_ticket_create_atomic_keys_defaults_idempotency_and_validation(client: TestClient) -> None:
    env = _seed_ticket_workspace()
    csrf = _login(client, env["email_lead"], env["pw"])
    key_a = env["key_a"]

    # AC 1: Fast ticket creation with only title
    r1 = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "  Ship billing webhook  "},
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "create-ticket-1"},
    )
    assert r1.status_code == 201, r1.text
    assert r1.headers.get("ETag") == 'W/"1"'
    t1 = r1.json()
    assert t1["key"] == f"{key_a}-1"
    assert t1["ticket_number"] == 1
    assert t1["title"] == "Ship billing webhook"
    assert t1["type"] == "TASK"
    assert t1["priority"] == "MEDIUM"
    assert t1["status_key"] == "BACKLOG"
    assert t1["version"] == 1
    assert t1["watcher_count"] == 1
    assert t1["is_watching"] is True
    assert t1["labels"] == []
    assert t1["subtask_summary"] == {
        "total": 0,
        "completed": 0,
        "in_progress": 0,
        "blocked": 0,
        "percent_complete": 0,
    }

    # Idempotency replay with same key & payload returns identical ticket without incrementing counter
    r1_replay = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "  Ship billing webhook  "},
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "create-ticket-1"},
    )
    assert r1_replay.status_code == 201
    assert r1_replay.headers.get("ETag") == 'W/"1"'
    assert r1_replay.json()["id"] == t1["id"]
    assert r1_replay.json()["key"] == f"{key_a}-1"

    # Idempotency conflict with different payload returns 409
    r1_conflict = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Different payload"},
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "create-ticket-1"},
    )
    assert r1_conflict.status_code == 409
    assert r1_conflict.json()["error_code"] == "IDEMPOTENCY_KEY_CONFLICT"

    # Second ticket gets monotonic PROJ-2 with full attributes + labels + assignee auto-watch
    r_epic = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Q1 Billing Overhaul", "type": "EPIC", "priority": "HIGH"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_epic.status_code == 201
    epic = r_epic.json()
    assert epic["key"] == f"{key_a}-2"

    r3 = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={
            "title": "Add ledger retry job",
            "description_md": "Retries failed invoices",
            "type": "STORY",
            "priority": "URGENT",
            "status_key": "TODO",
            "assignee_id": env["id_contrib1"],
            "epic_id": epic["id"],
            "story_points": 5,
            "due_date": "2027-01-15",
            "label_ids": [env["lbl_a1"], env["lbl_a2"], env["lbl_a1"]],
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert r3.status_code == 201, r3.text
    t3 = r3.json()
    assert t3["key"] == f"{key_a}-3"
    assert t3["status_key"] == "TODO"
    assert t3["assignee_id"] == env["id_contrib1"]
    assert t3["epic_id"] == epic["id"]
    assert t3["story_points"] == 5
    assert t3["due_date"] == "2027-01-15"
    assert [lb["name"] for lb in t3["labels"]] == ["api", "backend"]
    assert t3["watcher_count"] == 2  # reporter + assignee auto-watch

    # Validation checks
    # 1) Disabled ticket type for SOFTWARE_SCRUM template
    bad_type = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Ops task", "type": "OPS"},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_type.status_code == 422
    assert bad_type.json()["error_code"] == "INVALID_TICKET_TYPE"

    # 2) Non-TODO initial status rejected
    bad_status = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Skip workflow", "status_key": "DONE"},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_status.status_code == 422
    assert bad_status.json()["error_code"] == "INVALID_INITIAL_STATUS"

    # 3) Non-member or deactivated assignee rejected
    for bad_uid in (env["id_outsider"], env["id_deactivated"]):
        bad_asgn = client.post(
            f"/api/v1/projects/{key_a}/tickets",
            json={"title": "Bad assignee", "assignee_id": bad_uid},
            headers={"X-CSRF-Token": csrf},
        )
        assert bad_asgn.status_code == 422
        assert bad_asgn.json()["error_code"] == "INVALID_ASSIGNEE"

    # 4) Cross-project label rejected
    bad_lbl = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Foreign label", "label_ids": [env["lbl_b1"]]},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_lbl.status_code == 422
    assert bad_lbl.json()["error_code"] == "INVALID_LABELS"

    # 5) Blank title rejected
    blank_title = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "    "},
        headers={"X-CSRF-Token": csrf},
    )
    assert blank_title.status_code == 422


def test_optimistic_concurrency_conflict_preserves_server_state(client: TestClient) -> None:
    env = _seed_ticket_workspace()
    csrf_lead = _login(client, env["email_lead"], env["pw"])
    key_a = env["key_a"]

    created = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Initial title", "label_ids": [env["lbl_a1"]]},
        headers={"X-CSRF-Token": csrf_lead},
    ).json()
    tkey = created["key"]

    # Missing both If-Match and version -> 400
    no_ver = client.patch(
        f"/api/v1/tickets/{tkey}",
        json={"title": "No version"},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert no_ver.status_code == 400
    assert no_ver.json()["error_code"] == "VERSION_REQUIRED"

    # Conflicting If-Match vs body version -> 400
    mismatch = client.patch(
        f"/api/v1/tickets/{tkey}",
        json={"version": 1, "title": "Mismatch"},
        headers={"X-CSRF-Token": csrf_lead, "If-Match": 'W/"2"'},
    )
    assert mismatch.status_code == 400
    assert mismatch.json()["error_code"] == "VERSION_MISMATCH"

    # Direct status_key edit on PATCH rejected (must go through FSM)
    bad_status_patch = client.patch(
        f"/api/v1/tickets/{tkey}",
        json={"version": 1, "status_key": "DONE"},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert bad_status_patch.status_code == 422

    # User A updates using If-Match W/"1" -> version 2
    r_v2 = client.patch(
        f"/api/v1/tickets/{tkey}",
        json={"title": "Server v2 title", "priority": "HIGH"},
        headers={"X-CSRF-Token": csrf_lead, "If-Match": 'W/"1"'},
    )
    assert r_v2.status_code == 200, r_v2.text
    assert r_v2.headers.get("ETag") == 'W/"2"'
    assert r_v2.json()["version"] == 2
    assert r_v2.json()["title"] == "Server v2 title"

    # User B sends stale version=1 (both body and If-Match) -> 409 Conflict with latest_server_state
    csrf_dev = _login(client, env["email_contrib1"], env["pw"])
    stale = client.patch(
        f"/api/v1/tickets/{tkey}",
        json={"version": 1, "title": "Stale overwrite", "label_ids": [env["lbl_a2"]]},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert stale.status_code == 409, stale.text
    body = stale.json()
    assert body["error_code"] == "VERSION_CONFLICT"
    assert "latest_server_state" in body
    latest = body["latest_server_state"]
    assert latest["version"] == 2
    assert latest["title"] == "Server v2 title"
    assert [lb["id"] for lb in latest["labels"]] == [env["lbl_a1"]]

    # Verify server state and labels remained completely preserved
    fetched = client.get(f"/api/v1/tickets/{tkey}")
    assert fetched.status_code == 200
    assert fetched.headers.get("ETag") == 'W/"2"'
    assert fetched.json()["title"] == "Server v2 title"
    assert [lb["id"] for lb in fetched.json()["labels"]] == [env["lbl_a1"]]

    # Force-save with latest version=2 succeeds -> version 3
    r_v3 = client.patch(
        f"/api/v1/tickets/{tkey}",
        json={"version": 2, "title": "Merged v3 title", "label_ids": [env["lbl_a2"]]},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_v3.status_code == 200
    assert r_v3.headers.get("ETag") == 'W/"3"'
    assert r_v3.json()["version"] == 3
    assert [lb["id"] for lb in r_v3.json()["labels"]] == [env["lbl_a2"]]

    # Explicit null for non-nullable core fields rejected with 422 and does NOT bump version
    for null_field in ("title", "description_md", "type", "priority"):
        bad_null = client.patch(
            f"/api/v1/tickets/{tkey}",
            json={"version": 3, null_field: None},
            headers={"X-CSRF-Token": csrf_dev},
        )
        assert bad_null.status_code == 422
        assert bad_null.json()["error_code"] == "INVALID_FIELD_VALUE"
    assert client.get(f"/api/v1/tickets/{tkey}").json()["version"] == 3

    # DELETE with stale If-Match returns 409 VERSION_CONFLICT with latest_server_state
    csrf_lead_again = _login(client, env["email_lead"], env["pw"])
    stale_del = client.delete(
        f"/api/v1/tickets/{tkey}",
        headers={"X-CSRF-Token": csrf_lead_again, "If-Match": 'W/"1"'},
    )
    assert stale_del.status_code == 409
    assert stale_del.json()["error_code"] == "VERSION_CONFLICT"
    assert stale_del.json()["latest_server_state"]["version"] == 3


def test_subtasks_1_level_limit_and_progress_rollup(client: TestClient) -> None:
    env = _seed_ticket_workspace()
    csrf = _login(client, env["email_lead"], env["pw"])
    key_a = env["key_a"]

    epic = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Platform Epic", "type": "EPIC"},
        headers={"X-CSRF-Token": csrf},
    ).json()
    story = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Checkout Story", "type": "STORY", "epic_id": epic["id"]},
        headers={"X-CSRF-Token": csrf},
    ).json()

    # AC 3: Nesting under EPIC rejected
    under_epic = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Illegal under epic", "parent_ticket_id": epic["id"]},
        headers={"X-CSRF-Token": csrf},
    )
    assert under_epic.status_code == 422
    assert under_epic.json()["error_code"] == "SUBTASK_PARENT_CANNOT_BE_EPIC"

    # Creating subtask via parent_ticket_id on POST /projects/{key}/tickets succeeds
    sub1_resp = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Subtask 1", "parent_ticket_id": story["id"]},
        headers={"X-CSRF-Token": csrf},
    )
    assert sub1_resp.status_code == 201, sub1_resp.text
    sub1 = sub1_resp.json()
    assert sub1["parent_ticket_id"] == story["id"]

    # Creating subtask via POST /tickets/{ticket_key}/subtasks also succeeds
    sub2_resp = client.post(
        f"/api/v1/tickets/{story['key']}/subtasks",
        json={"title": "Subtask 2", "priority": "HIGH"},
        headers={"X-CSRF-Token": csrf},
    )
    assert sub2_resp.status_code == 201, sub2_resp.text
    sub2 = sub2_resp.json()
    assert sub2["parent_ticket_id"] == story["id"]

    # AC 3: Nesting a subtask under a subtask returns 422 (both endpoints)
    nested_a = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Grandchild", "parent_ticket_id": sub1["id"]},
        headers={"X-CSRF-Token": csrf},
    )
    assert nested_a.status_code == 422
    assert nested_a.json()["error_code"] == "SUBTASK_MAX_DEPTH_EXCEEDED"

    nested_b = client.post(
        f"/api/v1/tickets/{sub1['key']}/subtasks",
        json={"title": "Grandchild 2"},
        headers={"X-CSRF-Token": csrf},
    )
    assert nested_b.status_code == 422
    assert nested_b.json()["error_code"] == "SUBTASK_MAX_DEPTH_EXCEEDED"

    # Creating an EPIC as a subtask rejected
    epic_sub = client.post(
        f"/api/v1/tickets/{story['key']}/subtasks",
        json={"title": "Epic child", "type": "EPIC"},
        headers={"X-CSRF-Token": csrf},
    )
    assert epic_sub.status_code == 422
    assert epic_sub.json()["error_code"] == "EPIC_CANNOT_BE_SUBTASK"

    # Cannot convert a parent that already has subtasks into a subtask of another ticket
    other_story = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Another Story", "type": "STORY"},
        headers={"X-CSRF-Token": csrf},
    ).json()
    demote_parent = client.patch(
        f"/api/v1/tickets/{story['key']}",
        json={"version": 1, "parent_ticket_id": other_story["id"]},
        headers={"X-CSRF-Token": csrf},
    )
    assert demote_parent.status_code == 422
    assert demote_parent.json()["error_code"] == "SUBTASK_MAX_DEPTH_EXCEEDED"

    # Verify progress roll-up when sub1 is DONE and sub2 is IN_PROGRESS
    async def _advance_subtasks() -> None:
        async with get_session_factory()() as s:
            await s.execute(
                update(Ticket).where(Ticket.id == uuid.UUID(sub1["id"])).values(status_key="DONE")
            )
            await s.execute(
                update(Ticket).where(Ticket.id == uuid.UUID(sub2["id"])).values(status_key="IN_PROGRESS")
            )
            await s.commit()

    run_async(_advance_subtasks())

    detail = client.get(f"/api/v1/tickets/{story['key']}").json()
    assert detail["subtask_summary"] == {
        "total": 2,
        "completed": 1,
        "in_progress": 1,
        "blocked": 0,
        "percent_complete": 50,
    }
    assert [st["key"] for st in detail["subtasks"]] == [sub1["key"], sub2["key"]]

    # GET /tickets/{ticket_key}/subtasks returns paginated subtask list
    sub_list = client.get(f"/api/v1/tickets/{story['key']}/subtasks")
    assert sub_list.status_code == 200
    assert sub_list.json()["total_count"] == 2
    assert [it["key"] for it in sub_list.json()["items"]] == [sub1["key"], sub2["key"]]

    # Soft-deleting sub2 updates progress roll-up to 1/1 (100%)
    assert client.delete(f"/api/v1/tickets/{sub2['key']}", headers={"X-CSRF-Token": csrf}).status_code == 204
    after_sub_del = client.get(f"/api/v1/tickets/{story['key']}").json()
    assert after_sub_del["subtask_summary"] == {
        "total": 1,
        "completed": 1,
        "in_progress": 0,
        "blocked": 0,
        "percent_complete": 100,
    }

    # Soft-deleting parent story detaches remaining active subtask so it stays visible & editable
    assert client.delete(f"/api/v1/tickets/{story['key']}", headers={"X-CSRF-Token": csrf}).status_code == 204
    sub1_after = client.get(f"/api/v1/tickets/{sub1['key']}").json()
    assert sub1_after["parent_ticket_id"] is None
    top_level = client.get(f"/api/v1/projects/{key_a}/tickets", params={"top_level_only": True}).json()
    assert sub1["key"] in [it["key"] for it in top_level["items"]]
    retyped = client.patch(
        f"/api/v1/tickets/{sub1['key']}",
        json={"version": sub1_after["version"], "type": "BUG"},
        headers={"X-CSRF-Token": csrf},
    )
    assert retyped.status_code == 200
    assert retyped.json()["type"] == "BUG"


def test_lexorank_reorder_filtering_pagination_and_soft_delete(client: TestClient) -> None:
    env = _seed_ticket_workspace()
    csrf = _login(client, env["email_lead"], env["pw"])
    key_a = env["key_a"]

    t1 = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "First item", "priority": "LOW", "story_points": 2, "label_ids": [env["lbl_a1"]]},
        headers={"X-CSRF-Token": csrf},
    ).json()
    t2 = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Second item", "priority": "URGENT", "story_points": 3},
        headers={"X-CSRF-Token": csrf},
    ).json()
    t3 = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={
            "title": "Third item",
            "priority": "HIGH",
            "story_points": 5,
            "assignee_id": env["id_contrib1"],
        },
        headers={"X-CSRF-Token": csrf},
    ).json()
    assert t1["rank"] < t2["rank"] < t3["rank"]

    # Reorder t3 between t1 and t2
    moved = client.patch(
        f"/api/v1/tickets/{t3['key']}",
        json={"version": 1, "after_ticket_key": t1["key"], "before_ticket_key": t2["key"]},
        headers={"X-CSRF-Token": csrf},
    )
    assert moved.status_code == 200, moved.text
    new_rank = moved.json()["rank"]
    assert t1["rank"] < new_rank < t2["rank"]

    # Default rank sort reflects [t1, t3, t2]
    listed = client.get(f"/api/v1/projects/{key_a}/tickets").json()
    assert listed["total_count"] == 3
    assert listed["total_estimate"] == 10
    assert [it["key"] for it in listed["items"]] == [t1["key"], t3["key"], t2["key"]]

    # Invalid bounds (after > before) -> 422
    bad_bounds = client.patch(
        f"/api/v1/tickets/{t3['key']}",
        json={"version": 2, "after_ticket_key": t2["key"], "before_ticket_key": t1["key"]},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_bounds.status_code == 422
    assert bad_bounds.json()["error_code"] == "INVALID_RANK_BOUNDS"

    # Filtering & pagination
    by_label = client.get(f"/api/v1/projects/{key_a}/tickets", params={"label_id": env["lbl_a1"]}).json()
    assert [it["key"] for it in by_label["items"]] == [t1["key"]]

    by_prio = client.get(
        f"/api/v1/projects/{key_a}/tickets",
        params={"sort": "priority", "order": "asc"},
    ).json()
    assert [it["key"] for it in by_prio["items"]] == [t2["key"], t3["key"], t1["key"]]

    page1 = client.get(f"/api/v1/projects/{key_a}/tickets", params={"limit": 2}).json()
    assert len(page1["items"]) == 2
    assert page1["next_cursor"] is not None
    page2 = client.get(
        f"/api/v1/projects/{key_a}/tickets",
        params={"limit": 2, "cursor": page1["next_cursor"]},
    ).json()
    assert len(page2["items"]) == 1
    assert page2["next_cursor"] is None
    assert [it["key"] for it in page1["items"] + page2["items"]] == [t1["key"], t3["key"], t2["key"]]

    # Soft delete removes from queries and preserves key sequence
    del_resp = client.delete(f"/api/v1/tickets/{t2['key']}", headers={"X-CSRF-Token": csrf})
    assert del_resp.status_code == 204
    assert client.get(f"/api/v1/tickets/{t2['key']}").status_code == 404

    t4 = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Fourth after delete"},
        headers={"X-CSRF-Token": csrf},
    ).json()
    assert t4["key"] == f"{key_a}-4"

    # Verify audit events recorded
    async def _check_audit() -> list[str]:
        async with get_session_factory()() as s:
            rows = (
                await s.scalars(
                    select(AuditEvent.action).where(AuditEvent.project_id == uuid.UUID(env["proj_a_id"]))
                )
            ).all()
            return list(rows)

    actions = run_async(_check_audit())
    assert "ticket.created" in actions
    assert "ticket.updated" in actions
    assert "ticket.soft_deleted" in actions


def test_rbac_assignment_guard_cross_project_404_and_archived_freeze(client: TestClient) -> None:
    env = _seed_ticket_workspace()
    key_a = env["key_a"]
    key_b = env["key_b"]

    # Outsider creates a confidential ticket in Project B
    csrf_out = _login(client, env["email_outsider"], env["pw"])
    secret_title = f"TopSecretBlueprint-{uuid.uuid4().hex[:6]}"
    secret_ticket = client.post(
        f"/api/v1/projects/{key_b}/tickets",
        json={"title": secret_title},
        headers={"X-CSRF-Token": csrf_out},
    )
    assert secret_ticket.status_code == 201
    secret_key = secret_ticket.json()["key"]

    # Lead in Project A creates a ticket assigned to contrib2 and an unassigned ticket
    csrf_lead = _login(client, env["email_lead"], env["pw"])
    owned_by_c2 = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Owned by contrib2", "assignee_id": env["id_contrib2"]},
        headers={"X-CSRF-Token": csrf_lead},
    ).json()
    unassigned = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Unassigned work"},
        headers={"X-CSRF-Token": csrf_lead},
    ).json()

    # Cross-project zero leakage: Lead in A gets 404 for everything in B (including DELETE project)
    secret_id = secret_ticket.json()["id"]
    for resp in (
        client.get(f"/api/v1/projects/{key_b}/tickets"),
        client.post(
            f"/api/v1/projects/{key_b}/tickets",
            json={"title": "Probe"},
            headers={"X-CSRF-Token": csrf_lead},
        ),
        client.get(f"/api/v1/tickets/{secret_key}"),
        client.patch(
            f"/api/v1/tickets/{secret_key}",
            json={"version": 1, "title": "Hijack"},
            headers={"X-CSRF-Token": csrf_lead},
        ),
        client.delete(f"/api/v1/tickets/{secret_key}", headers={"X-CSRF-Token": csrf_lead}),
        client.get(f"/api/v1/tickets/{secret_key}/subtasks"),
        client.post(
            f"/api/v1/tickets/{secret_key}/subtasks",
            json={"title": "Probe sub"},
            headers={"X-CSRF-Token": csrf_lead},
        ),
        client.delete(f"/api/v1/projects/{key_b}", headers={"X-CSRF-Token": csrf_lead}),
    ):
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text}"
        assert secret_title not in resp.text
        assert secret_key not in resp.text

    # Cross-project references inside Project A create/update return uniform 422 without leaking existence
    for bad_payload, expected_code in (
        ({"title": "Foreign parent", "parent_ticket_id": secret_id}, "INVALID_PARENT_TICKET"),
        ({"title": "Foreign epic", "epic_id": secret_id}, "INVALID_EPIC"),
        ({"title": "Foreign anchor", "before_ticket_key": secret_key}, "INVALID_RANK_ANCHOR"),
    ):
        probe_resp = client.post(
            f"/api/v1/projects/{key_a}/tickets",
            json=bad_payload,
            headers={"X-CSRF-Token": csrf_lead},
        )
        assert probe_resp.status_code == 422
        assert probe_resp.json()["error_code"] == expected_code
        assert secret_title not in probe_resp.text

    # CONTRIBUTOR field-level assignment guard (create + subtask + update) & soft-delete denial
    csrf_c1 = _login(client, env["email_contrib1"], env["pw"])
    # Cannot dump new ticket or subtask onto another member during creation
    dump_create = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Dump on create", "assignee_id": env["id_contrib2"]},
        headers={"X-CSRF-Token": csrf_c1},
    )
    assert dump_create.status_code == 403
    assert dump_create.json()["error_code"] == "ASSIGNEE_CHANGE_FORBIDDEN"

    dump_subtask = client.post(
        f"/api/v1/tickets/{unassigned['key']}/subtasks",
        json={"title": "Dump subtask on create", "assignee_id": env["id_contrib2"]},
        headers={"X-CSRF-Token": csrf_c1},
    )
    assert dump_subtask.status_code == 403
    assert dump_subtask.json()["error_code"] == "ASSIGNEE_CHANGE_FORBIDDEN"

    # CAN self-assign on create
    self_create = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Self-assigned create", "assignee_id": env["id_contrib1"]},
        headers={"X-CSRF-Token": csrf_c1},
    )
    assert self_create.status_code == 201
    assert self_create.json()["assignee_id"] == env["id_contrib1"]

    # Cannot reassign ticket owned by contrib2
    steal = client.patch(
        f"/api/v1/tickets/{owned_by_c2['key']}",
        json={"version": 1, "assignee_id": env["id_contrib1"]},
        headers={"X-CSRF-Token": csrf_c1},
    )
    assert steal.status_code == 403
    assert steal.json()["error_code"] == "ASSIGNEE_CHANGE_FORBIDDEN"

    # Cannot dump unassigned ticket onto another contributor
    dump = client.patch(
        f"/api/v1/tickets/{unassigned['key']}",
        json={"version": 1, "assignee_id": env["id_contrib2"]},
        headers={"X-CSRF-Token": csrf_c1},
    )
    assert dump.status_code == 403
    assert dump.json()["error_code"] == "ASSIGNEE_CHANGE_FORBIDDEN"

    # CAN claim unassigned ticket for self
    claim = client.patch(
        f"/api/v1/tickets/{unassigned['key']}",
        json={"version": 1, "assignee_id": env["id_contrib1"]},
        headers={"X-CSRF-Token": csrf_c1},
    )
    assert claim.status_code == 200
    assert claim.json()["assignee_id"] == env["id_contrib1"]

    # CAN reassign own ticket to teammate
    handoff = client.patch(
        f"/api/v1/tickets/{unassigned['key']}",
        json={"version": 2, "assignee_id": env["id_contrib2"]},
        headers={"X-CSRF-Token": csrf_c1},
    )
    assert handoff.status_code == 200
    assert handoff.json()["assignee_id"] == env["id_contrib2"]

    # CONTRIBUTOR cannot soft-delete tickets -> 403
    assert (
        client.delete(f"/api/v1/tickets/{unassigned['key']}", headers={"X-CSRF-Token": csrf_c1}).status_code
        == 403
    )

    # QA_REVIEWER cannot soft-delete tickets -> 403
    csrf_qa = _login(client, env["email_qa"], env["pw"])
    assert (
        client.delete(f"/api/v1/tickets/{unassigned['key']}", headers={"X-CSRF-Token": csrf_qa}).status_code
        == 403
    )

    # VIEWER can read, cannot create/edit/delete
    csrf_v = _login(client, env["email_viewer"], env["pw"])
    assert client.get(f"/api/v1/projects/{key_a}/tickets").status_code == 200
    assert client.get(f"/api/v1/tickets/{unassigned['key']}").status_code == 200
    assert (
        client.post(
            f"/api/v1/projects/{key_a}/tickets",
            json={"title": "Viewer create"},
            headers={"X-CSRF-Token": csrf_v},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/tickets/{unassigned['key']}",
            json={"version": 3, "title": "Viewer edit"},
            headers={"X-CSRF-Token": csrf_v},
        ).status_code
        == 403
    )
    assert (
        client.delete(f"/api/v1/tickets/{unassigned['key']}", headers={"X-CSRF-Token": csrf_v}).status_code
        == 403
    )

    # Archived project freezes all ticket mutations with 409 PROJECT_ARCHIVED while allowing reads
    csrf_admin = _login(client, env["email_padmin"], env["pw"])
    arch_resp = client.post(f"/api/v1/projects/{key_a}/archive", headers={"X-CSRF-Token": csrf_admin})
    assert arch_resp.status_code == 200

    assert client.get(f"/api/v1/projects/{key_a}/tickets").status_code == 200
    assert client.get(f"/api/v1/tickets/{unassigned['key']}").status_code == 200

    for mut_resp in (
        client.post(
            f"/api/v1/projects/{key_a}/tickets",
            json={"title": "Frozen create"},
            headers={"X-CSRF-Token": csrf_admin},
        ),
        client.patch(
            f"/api/v1/tickets/{unassigned['key']}",
            json={"version": 3, "title": "Frozen edit"},
            headers={"X-CSRF-Token": csrf_admin},
        ),
        client.delete(f"/api/v1/tickets/{unassigned['key']}", headers={"X-CSRF-Token": csrf_admin}),
    ):
        assert mut_resp.status_code == 409
        assert mut_resp.json()["error_code"] == "PROJECT_ARCHIVED"
