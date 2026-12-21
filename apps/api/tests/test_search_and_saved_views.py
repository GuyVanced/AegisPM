"""Tests for TASK-022: PostgreSQL FTS + pg_trgm Search, Saved Views, and My Work API."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.notifications.models import InAppNotification
from aegispm.projects.service import create_project
from aegispm.rbac.models import ProjectMembership
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def _seed_search_workspace() -> dict[str, Any]:
    suffix = uuid.uuid4().hex[:4].upper()
    pw = "SearchStrongPass!2026"
    key_alpha = f"SA{suffix}"
    key_secret = f"SB{suffix}"
    token = f"quantumflux{suffix.lower()}"

    emails = {
        "lead": f"slead.{suffix.lower()}@office.local",
        "contrib": f"sdev.{suffix.lower()}@office.local",
        "viewer": f"sview.{suffix.lower()}@office.local",
        "outsider": f"sout.{suffix.lower()}@office.local",
        "org_admin": f"sadmin.{suffix.lower()}@office.local",
    }
    ctx: dict[str, Any] = {
        "pw": pw,
        "key_alpha": key_alpha,
        "key_secret": key_secret,
        "token": token,
        "admin_email": emails["org_admin"],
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
                await ensure_user(
                    s,
                    org_id=res.org_id,
                    email=em,
                    display_name=f"Search {k}",
                    global_role="ORG_ADMIN" if k == "org_admin" else "ORG_MEMBER",
                    status="ACTIVE",
                    password=pw,
                )
            await s.flush()

            users: dict[str, User] = {}
            for k, em in emails.items():
                u = await s.scalar(select(User).where(User.email == em.lower()))
                assert u is not None
                users[k] = u
                ctx[f"id_{k}"] = str(u.id)

            proj_alpha = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users["lead"].id,
                key=key_alpha,
                name="Search Alpha",
                description="Primary search project",
                template_type="SOFTWARE_SCRUM",
            )
            proj_secret = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users["outsider"].id,
                key=key_secret,
                name="Search Secret",
                description="Private isolated project",
                template_type="SOFTWARE_SCRUM",
            )
            ctx["proj_alpha_id"] = str(proj_alpha.id)
            ctx["proj_secret_id"] = str(proj_secret.id)

            for pid, uid, role in (
                (proj_alpha.id, users["contrib"].id, "CONTRIBUTOR"),
                (proj_alpha.id, users["viewer"].id, "VIEWER"),
            ):
                s.add(ProjectMembership(project_id=pid, user_id=uid, role=role))
            await s.commit()

    run_async(_seed())
    return ctx


def _login(client: TestClient, email: str, password: str) -> str:
    login_ip_limiter.reset()
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return str(resp.json()["csrf_token"])


def _create_ticket(
    client: TestClient,
    csrf: str,
    project_key: str,
    *,
    title: str,
    description_md: str = "",
    priority: str = "MEDIUM",
    ticket_type: str = "TASK",
    assignee_id: str | None = None,
    due_date: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "title": title,
        "description_md": description_md,
        "priority": priority,
        "type": ticket_type,
    }
    if assignee_id is not None:
        body["assignee_id"] = assignee_id
    if due_date is not None:
        body["due_date"] = due_date
    resp = client.post(
        f"/api/v1/projects/{project_key}/tickets",
        json=body,
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 201, resp.text
    return dict(resp.json())


def test_search_fts_trgm_exact_key_and_membership_isolation(client: TestClient) -> None:
    ctx = _seed_search_workspace()
    token = ctx["token"]

    # Outsider creates a secret ticket with the same shared token
    csrf_out = _login(client, ctx["email_outsider"], ctx["pw"])
    secret_t = _create_ticket(
        client,
        csrf_out,
        ctx["key_secret"],
        title=f"Classified {token} vault rotation",
        description_md=f"Secret runbook referencing {token} credentials",
        priority="URGENT",
    )

    # Contributor creates searchable tickets in ALPHA
    csrf_dev = _login(client, ctx["email_contrib"], ctx["pw"])
    t1 = _create_ticket(
        client,
        csrf_dev,
        ctx["key_alpha"],
        title=f"Implement {token} telemetry pipeline",
        description_md="Streams structured metrics to local collector.",
        priority="HIGH",
        ticket_type="STORY",
    )
    t2 = _create_ticket(
        client,
        csrf_dev,
        ctx["key_alpha"],
        title="PostgreSQL Vacuum Scheduler",
        description_md=f"Handles background {token} compaction jobs cleanly.",
        priority="LOW",
        ticket_type="BUG",
    )
    t3 = _create_ticket(
        client,
        csrf_dev,
        ctx["key_alpha"],
        title="Comment-only searchable ticket",
        description_md="Unrelated body.",
        priority="MEDIUM",
    )
    comment_resp = client.post(
        f"/api/v1/tickets/{t3['key']}/comments",
        json={"body_md": f"Investigated {token} edge case in worker pool."},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert comment_resp.status_code == 201, comment_resp.text

    # Create and soft-delete a ticket (as PROJECT_ADMIN) to verify deleted tickets never surface
    t_del = _create_ticket(
        client,
        csrf_dev,
        ctx["key_alpha"],
        title=f"Obsolete {token} draft",
    )
    csrf_lead = _login(client, ctx["email_lead"], ctx["pw"])
    del_resp = client.delete(
        f"/api/v1/tickets/{t_del['key']}",
        headers={"X-CSRF-Token": csrf_lead, "If-Match": f'W/"{t_del["version"]}"'},
    )
    assert del_resp.status_code == 204, del_resp.text
    csrf_dev = _login(client, ctx["email_contrib"], ctx["pw"])

    # 1. Global search by shared token: strictly excludes SECRET project in items, total_count, and facets
    res = client.get("/api/v1/search", params={"q": token})
    assert res.status_code == 200, res.text
    data = res.json()
    found_keys = [item["key"] for item in data["items"]]
    assert secret_t["key"] not in found_keys
    assert t_del["key"] not in found_keys
    assert set(found_keys) == {t1["key"], t2["key"], t3["key"]}
    assert data["total_count"] == 3
    assert ctx["key_secret"] not in data["facets"]["by_project"]
    assert data["facets"]["by_project"] == {ctx["key_alpha"]: 3}
    assert data["facets"]["by_priority"]["HIGH"] == 1

    # 2. Explicit project_key pointing to non-member project leaks nothing
    res_secret = client.get("/api/v1/search", params={"q": token, "project_key": ctx["key_secret"]})
    assert res_secret.status_code == 200
    assert res_secret.json()["items"] == []
    assert res_secret.json()["total_count"] == 0
    assert res_secret.json()["facets"]["by_project"] == {}

    # 3. Exact key lookup ranks #1
    res_key = client.get("/api/v1/search", params={"q": t2["key"].lower()})
    assert res_key.status_code == 200
    assert res_key.json()["items"][0]["key"] == t2["key"]

    # 4. Fuzzy pg_trgm typo match ("Vacum Schedler" -> "PostgreSQL Vacuum Scheduler")
    res_fuzzy = client.get(
        "/api/v1/search",
        params={"q": "PostgreSQL Vacum Schedler", "project_key": ctx["key_alpha"]},
    )
    assert res_fuzzy.status_code == 200
    assert any(item["key"] == t2["key"] for item in res_fuzzy.json()["items"])

    # 5. Facet filter (priority=BUG/HIGH) + cursor pagination
    res_page1 = client.get("/api/v1/search", params={"q": token, "limit": 2})
    assert res_page1.status_code == 200
    p1 = res_page1.json()
    assert len(p1["items"]) == 2
    assert p1["next_cursor"] is not None
    res_page2 = client.get("/api/v1/search", params={"q": token, "limit": 2, "cursor": p1["next_cursor"]})
    assert res_page2.status_code == 200
    p2 = res_page2.json()
    assert len(p2["items"]) == 1
    assert p2["next_cursor"] is None
    assert len({i["key"] for i in p1["items"] + p2["items"]}) == 3

    # 6. Blank query rejected with 422
    res_blank = client.get("/api/v1/search", params={"q": "   "})
    assert res_blank.status_code == 422

    # 7. Even ORG_ADMIN without membership in SECRET sees zero SECRET results in search
    _login(client, ctx["admin_email"], ctx["pw"])
    res_admin = client.get("/api/v1/search", params={"q": token})
    assert res_admin.status_code == 200
    assert res_admin.json()["total_count"] == 0
    assert res_admin.json()["items"] == []


def test_saved_views_crud_visibility_and_rbac(client: TestClient) -> None:
    ctx = _seed_search_workspace()
    key_alpha = ctx["key_alpha"]

    # VIEWER creates a PERSONAL saved view
    csrf_view = _login(client, ctx["email_viewer"], ctx["pw"])
    create_personal = client.post(
        f"/api/v1/projects/{key_alpha}/saved-views",
        json={
            "name": "My High Priority Bugs",
            "scope": "PERSONAL",
            "query_params": {
                "priority": ["URGENT", "HIGH"],
                "type": ["BUG"],
                "sort": "priority",
                "order": "asc",
            },
        },
        headers={"X-CSRF-Token": csrf_view},
    )
    assert create_personal.status_code == 201, create_personal.text
    personal_view = create_personal.json()
    assert personal_view["scope"] == "PERSONAL"
    assert personal_view["query_params"]["type"] == ["BUG"]

    # VIEWER cannot create a PROJECT-shared view (403)
    forbidden_proj = client.post(
        f"/api/v1/projects/{key_alpha}/saved-views",
        json={"name": "Shared QA", "scope": "PROJECT", "query_params": {"status": ["QA_READY"]}},
        headers={"X-CSRF-Token": csrf_view},
    )
    assert forbidden_proj.status_code == 403

    # Invalid query param key rejected with 422
    invalid_param = client.post(
        f"/api/v1/projects/{key_alpha}/saved-views",
        json={"name": "Bad View", "scope": "PERSONAL", "query_params": {"sql_inject": "1=1"}},
        headers={"X-CSRF-Token": csrf_view},
    )
    assert invalid_param.status_code == 422

    # PROJECT_ADMIN (lead) creates a PROJECT-shared view
    csrf_lead = _login(client, ctx["email_lead"], ctx["pw"])
    create_shared = client.post(
        f"/api/v1/projects/{key_alpha}/saved-views",
        json={
            "name": "QA Queue",
            "scope": "PROJECT",
            "query_params": {"status": ["QA_READY"], "sort": "updated_at", "order": "desc"},
        },
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert create_shared.status_code == 201, create_shared.text
    shared_view = create_shared.json()

    # CONTRIBUTOR sees the PROJECT view, does NOT see VIEWER's PERSONAL view
    csrf_dev = _login(client, ctx["email_contrib"], ctx["pw"])
    dev_list = client.get(f"/api/v1/projects/{key_alpha}/saved-views")
    assert dev_list.status_code == 200
    dev_ids = {v["id"] for v in dev_list.json()["items"]}
    assert shared_view["id"] in dev_ids
    assert personal_view["id"] not in dev_ids

    # CONTRIBUTOR deleting VIEWER's PERSONAL view returns 404 (no existence leak)
    del_other_personal = client.delete(
        f"/api/v1/projects/{key_alpha}/saved-views/{personal_view['id']}",
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert del_other_personal.status_code == 404

    # CONTRIBUTOR cannot delete PROJECT view (403)
    del_shared_forbidden = client.delete(
        f"/api/v1/projects/{key_alpha}/saved-views/{shared_view['id']}",
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert del_shared_forbidden.status_code == 403

    # Outsider gets 404 on project saved-views
    csrf_out = _login(client, ctx["email_outsider"], ctx["pw"])
    assert client.get(f"/api/v1/projects/{key_alpha}/saved-views").status_code == 404
    assert (
        client.post(
            f"/api/v1/projects/{key_alpha}/saved-views",
            json={"name": "Probe", "scope": "PERSONAL", "query_params": {}},
            headers={"X-CSRF-Token": csrf_out},
        ).status_code
        == 404
    )

    # VIEWER deletes own PERSONAL view; PROJECT_ADMIN deletes PROJECT view
    csrf_view = _login(client, ctx["email_viewer"], ctx["pw"])
    assert (
        client.delete(
            f"/api/v1/projects/{key_alpha}/saved-views/{personal_view['id']}",
            headers={"X-CSRF-Token": csrf_view},
        ).status_code
        == 204
    )
    csrf_lead = _login(client, ctx["email_lead"], ctx["pw"])
    assert (
        client.delete(
            f"/api/v1/projects/{key_alpha}/saved-views/{shared_view['id']}",
            headers={"X-CSRF-Token": csrf_lead},
        ).status_code
        == 204
    )


def test_my_work_sections_and_membership_revocation_isolation(client: TestClient) -> None:
    ctx = _seed_search_workspace()
    key_alpha = ctx["key_alpha"]
    dev_id = ctx["id_contrib"]
    yesterday = (datetime.now(UTC).date() - timedelta(days=1)).isoformat()
    next_week = (datetime.now(UTC).date() + timedelta(days=7)).isoformat()

    csrf_lead = _login(client, ctx["email_lead"], ctx["pw"])
    t_urgent = _create_ticket(
        client,
        csrf_lead,
        key_alpha,
        title="Urgent production outage",
        priority="URGENT",
        assignee_id=dev_id,
    )
    t_overdue = _create_ticket(
        client,
        csrf_lead,
        key_alpha,
        title="Overdue migration check",
        priority="MEDIUM",
        assignee_id=dev_id,
        due_date=yesterday,
    )
    t_normal = _create_ticket(
        client,
        csrf_lead,
        key_alpha,
        title="Upcoming feature polish",
        priority="LOW",
        assignee_id=dev_id,
        due_date=next_week,
    )
    t_watched_blocked = _create_ticket(
        client,
        csrf_lead,
        key_alpha,
        title="Blocked API dependency",
        priority="HIGH",
    )
    # Transition watched ticket to IN_PROGRESS -> BLOCKED
    tr1 = client.post(
        f"/api/v1/tickets/{t_watched_blocked['key']}/transition",
        json={"to_status": "IN_PROGRESS"},
        headers={"X-CSRF-Token": csrf_lead, "If-Match": f'W/"{t_watched_blocked["version"]}"'},
    )
    assert tr1.status_code == 200, tr1.text
    tr2 = client.post(
        f"/api/v1/tickets/{t_watched_blocked['key']}/transition",
        json={"to_status": "BLOCKED", "blocker_reason": "Waiting on upstream firewall rule"},
        headers={"X-CSRF-Token": csrf_lead, "If-Match": tr1.headers["etag"]},
    )
    assert tr2.status_code == 200, tr2.text

    # Create a CANCELLED ticket assigned to dev -> must NOT appear in My Work
    t_cancelled = _create_ticket(
        client,
        csrf_lead,
        key_alpha,
        title="Cancelled work item",
        priority="URGENT",
        assignee_id=dev_id,
    )
    tr_cancel = client.post(
        f"/api/v1/tickets/{t_cancelled['key']}/transition",
        json={"to_status": "CANCELLED", "resolution": "WONT_DO"},
        headers={"X-CSRF-Token": csrf_lead, "If-Match": f'W/"{t_cancelled["version"]}"'},
    )
    assert tr_cancel.status_code == 200, tr_cancel.text

    # Dev watches the blocked ticket
    csrf_dev = _login(client, ctx["email_contrib"], ctx["pw"])
    watch_resp = client.post(
        f"/api/v1/tickets/{t_watched_blocked['key']}/watch",
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert watch_resp.status_code == 200, watch_resp.text

    # Seed unread in-app notifications (1 mention in ALPHA, 1 general in ALPHA, 1 in non-member SECRET)
    async def _seed_notifs() -> None:
        async with get_session_factory()() as s:
            s.add_all(
                [
                    InAppNotification(
                        user_id=uuid.UUID(dev_id),
                        project_id=uuid.UUID(ctx["proj_alpha_id"]),
                        ticket_id=uuid.UUID(t_urgent["id"]),
                        event_type="mention",
                        title="Mentioned you",
                        body="Please check this outage",
                    ),
                    InAppNotification(
                        user_id=uuid.UUID(dev_id),
                        project_id=uuid.UUID(ctx["proj_alpha_id"]),
                        ticket_id=uuid.UUID(t_normal["id"]),
                        event_type="assigned",
                        title="Assigned to you",
                        body="Feature polish",
                    ),
                    InAppNotification(
                        user_id=uuid.UUID(dev_id),
                        project_id=uuid.UUID(ctx["proj_secret_id"]),
                        ticket_id=None,
                        event_type="mention",
                        title="Should never count",
                        body="Non-member project notification",
                    ),
                ]
            )
            await s.commit()

    run_async(_seed_notifs())

    res = client.get("/api/v1/my-work")
    assert res.status_code == 200, res.text
    mw = res.json()

    assigned_keys = [i["key"] for i in mw["assigned_active"]]
    watched_keys = [i["key"] for i in mw["watched"]]
    urgent_keys = [i["key"] for i in mw["urgent_or_blocked"]]

    assert assigned_keys == [t_urgent["key"], t_overdue["key"], t_normal["key"]]
    assert t_cancelled["key"] not in assigned_keys
    assert t_watched_blocked["key"] in watched_keys
    assert set(urgent_keys) == {t_watched_blocked["key"], t_urgent["key"], t_overdue["key"]}
    # Blocked ticket ranks first in urgent_or_blocked
    assert urgent_keys[0] == t_watched_blocked["key"]
    assert mw["summary"]["urgent_or_blocked_count"] == 3
    assert mw["summary"]["assigned_active_count"] == 3
    assert mw["summary"]["overdue_count"] == 1
    assert mw["summary"]["unread_mentions_count"] == 1
    # 4 auto-emitted assignments + 1 watched cancel + 2 seeded in ALPHA (SECRET excluded)
    assert mw["summary"]["unread_notifications_count"] == 7
    assert date.fromisoformat(t_overdue["due_date"]) < datetime.now(UTC).date()

    # Remove dev's project membership -> My Work immediately returns empty sections & 0 notifications
    async def _revoke_membership() -> None:
        async with get_session_factory()() as s:
            await s.execute(
                delete(ProjectMembership).where(
                    ProjectMembership.project_id == uuid.UUID(ctx["proj_alpha_id"]),
                    ProjectMembership.user_id == uuid.UUID(dev_id),
                )
            )
            await s.commit()

    run_async(_revoke_membership())

    res_after = client.get("/api/v1/my-work")
    assert res_after.status_code == 200
    after = res_after.json()
    assert after["urgent_or_blocked"] == []
    assert after["assigned_active"] == []
    assert after["watched"] == []
    assert after["summary"]["unread_notifications_count"] == 0
    assert after["summary"]["unread_mentions_count"] == 0
