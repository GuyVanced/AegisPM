"""Tests for TASK-023: In-App Notifications Inbox API & Postgres LISTEN/NOTIFY SSE Stream."""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.notifications.service import create_in_app_notification
from aegispm.notifications.sse import stream_user_notifications
from aegispm.projects.service import create_project
from aegispm.rbac.models import ProjectMembership
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def _seed_notifications_workspace() -> dict[str, Any]:
    suffix = uuid.uuid4().hex[:4].upper()
    pw = "NotifStrongPass!2026"
    key_a = f"NA{suffix}"
    key_b = f"NB{suffix}"

    emails = {
        "lead": f"nlead.{suffix.lower()}@office.local",
        "alice": f"nalice.{suffix.lower()}@office.local",
        "bob": f"nbob.{suffix.lower()}@office.local",
        "outsider": f"nout.{suffix.lower()}@office.local",
    }
    ctx: dict[str, Any] = {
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
                await ensure_user(
                    s,
                    org_id=res.org_id,
                    email=em,
                    display_name=f"Notif {k}",
                    global_role="ORG_MEMBER",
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

            proj_a = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users["lead"].id,
                key=key_a,
                name="Notif Alpha",
                description="Primary notifications project",
                template_type="SOFTWARE_SCRUM",
            )
            proj_b = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users["outsider"].id,
                key=key_b,
                name="Notif Beta",
                description="Isolated notifications project",
                template_type="SOFTWARE_SCRUM",
            )
            ctx["proj_a_id"] = str(proj_a.id)
            ctx["proj_b_id"] = str(proj_b.id)

            for pid, uid, role in (
                (proj_a.id, users["alice"].id, "CONTRIBUTOR"),
                (proj_a.id, users["bob"].id, "CONTRIBUTOR"),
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


def test_inbox_mention_assign_watch_isolation_and_mark_read(client: TestClient) -> None:
    ctx = _seed_notifications_workspace()
    key_a = ctx["key_a"]

    # 1. Lead creates a ticket assigned to Alice -> Alice receives 'assigned' notification
    csrf_lead = _login(client, ctx["email_lead"], ctx["pw"])
    create_resp = client.post(
        f"/api/v1/projects/{key_a}/tickets",
        json={"title": "Investigate cache invalidation", "assignee_id": ctx["id_alice"]},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert create_resp.status_code == 201, create_resp.text
    ticket = create_resp.json()

    # Bob watches the ticket
    csrf_bob = _login(client, ctx["email_bob"], ctx["pw"])
    watch_resp = client.post(
        f"/api/v1/tickets/{ticket['key']}/watch",
        headers={"X-CSRF-Token": csrf_bob},
    )
    assert watch_resp.status_code == 200, watch_resp.text

    # 2. Lead posts comment @mentioning Alice and Outsider -> Alice gets 'mention', Bob gets 'watched_update',
    #    Lead does NOT self-notify, Outsider is not a member so gets nothing.
    csrf_lead = _login(client, ctx["email_lead"], ctx["pw"])
    mention_handle_alice = ctx["email_alice"].split("@")[0]
    mention_handle_out = ctx["email_outsider"].split("@")[0]
    comment_resp = client.post(
        f"/api/v1/tickets/{ticket['key']}/comments",
        json={"body_md": f"Hey @{mention_handle_alice} and @{mention_handle_out}, please inspect."},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert comment_resp.status_code == 201, comment_resp.text

    # 3. Lead transitions ticket to IN_PROGRESS -> Alice & Bob (watchers) get 'watched_update'
    tr_resp = client.post(
        f"/api/v1/tickets/{ticket['key']}/transition",
        json={"to_status": "IN_PROGRESS"},
        headers={"X-CSRF-Token": csrf_lead, "If-Match": f'W/"{ticket["version"]}"'},
    )
    assert tr_resp.status_code == 200, tr_resp.text

    # Lead should have 0 notifications (never self-notified)
    lead_inbox = client.get("/api/v1/notifications")
    assert lead_inbox.status_code == 200
    assert lead_inbox.json()["total_count"] == 0
    assert lead_inbox.json()["unread_count"] == 0

    # Outsider should have 0 notifications
    _login(client, ctx["email_outsider"], ctx["pw"])
    out_inbox = client.get("/api/v1/notifications")
    assert out_inbox.status_code == 200
    assert out_inbox.json()["total_count"] == 0

    # Alice checks inbox: should have assigned, mention, watched_update (3 unread)
    csrf_alice = _login(client, ctx["email_alice"], ctx["pw"])
    alice_inbox = client.get("/api/v1/notifications")
    assert alice_inbox.status_code == 200
    alice_data = alice_inbox.json()
    assert alice_data["unread_count"] == 3
    assert alice_data["total_count"] == 3
    event_types = {item["event_type"] for item in alice_data["items"]}
    assert event_types == {"assigned", "mention", "watched_update"}
    assert all(item["ticket_key"] == ticket["key"] for item in alice_data["items"])

    # Filter by event_type=mention
    mention_only = client.get("/api/v1/notifications", params={"event_type": "mention"})
    assert mention_only.status_code == 200
    assert mention_only.json()["total_count"] == 1
    assert mention_only.json()["unread_count"] == 3
    mention_id = mention_only.json()["items"][0]["id"]

    # Bob cannot mark Alice's notification as read -> 404 (no existence leak)
    csrf_bob = _login(client, ctx["email_bob"], ctx["pw"])
    bob_inbox = client.get("/api/v1/notifications")
    assert bob_inbox.status_code == 200
    assert bob_inbox.json()["unread_count"] == 2
    assert all(i["event_type"] == "watched_update" for i in bob_inbox.json()["items"])
    cross_read = client.post(
        f"/api/v1/notifications/{mention_id}/read",
        headers={"X-CSRF-Token": csrf_bob},
    )
    assert cross_read.status_code == 404

    # Alice marks single notification read -> read_at set, unread_count decrements to 2
    csrf_alice = _login(client, ctx["email_alice"], ctx["pw"])
    mark_one = client.post(
        f"/api/v1/notifications/{mention_id}/read",
        headers={"X-CSRF-Token": csrf_alice},
    )
    assert mark_one.status_code == 200
    assert mark_one.json()["read_at"] is not None

    unread_filtered = client.get("/api/v1/notifications", params={"unread_only": "true"})
    assert unread_filtered.status_code == 200
    assert unread_filtered.json()["unread_count"] == 2
    assert unread_filtered.json()["total_count"] == 2

    # Alice marks all remaining read -> marked_count == 2, unread_count == 0
    mark_all = client.post("/api/v1/notifications/read-all", headers={"X-CSRF-Token": csrf_alice})
    assert mark_all.status_code == 200
    assert mark_all.json() == {"marked_count": 2, "unread_count": 0}

    after_all = client.get("/api/v1/notifications", params={"unread_only": "true"})
    assert after_all.status_code == 200
    assert after_all.json()["unread_count"] == 0
    assert after_all.json()["items"] == []


def test_sse_stream_delivers_minimal_envelopes_via_pg_listen_notify(client: TestClient) -> None:
    ctx = _seed_notifications_workspace()
    alice_id = uuid.UUID(ctx["id_alice"])
    proj_a_id = uuid.UUID(ctx["proj_a_id"])
    secret_body = "TOP_SECRET_PII_BODY_991234"

    # 1. Unauthenticated SSE request rejected with 401
    unauth = client.get("/api/v1/notifications/stream", params={"max_events": 0})
    assert unauth.status_code == 401

    # 2. Authenticated HTTP SSE route returns text/event-stream headers + connected frame
    _login(client, ctx["email_alice"], ctx["pw"])
    with client.stream("GET", "/api/v1/notifications/stream", params={"max_events": 0}) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        assert resp.headers["cache-control"] == "no-cache"
        assert resp.headers["x-accel-buffering"] == "no"
        body = "".join(resp.iter_text())
        assert "event: connected" in body

    # 3. End-to-end Postgres LISTEN/NOTIFY test: minimal invalidation envelope with zero body PII
    async def _run_pg_notify_e2e() -> list[str]:
        frames: list[str] = []
        ready = asyncio.Event()

        async def _consumer() -> None:
            async for frame in stream_user_notifications(
                user_id=alice_id,
                heartbeat_seconds=3.0,
                max_events=1,
            ):
                frames.append(frame)
                if "event: connected" in frame:
                    ready.set()

        task = asyncio.create_task(_consumer())
        await asyncio.wait_for(ready.wait(), timeout=5.0)

        async with get_session_factory()() as s:
            await create_in_app_notification(
                s,
                recipient_user_id=alice_id,
                project_id=proj_a_id,
                ticket_id=None,
                event_type="mention",
                title="Confidential title should not leak",
                body=secret_body,
                actor_id=uuid.UUID(ctx["id_lead"]),
            )
            await s.commit()

        await asyncio.wait_for(task, timeout=5.0)
        return frames

    frames = run_async(_run_pg_notify_e2e())
    assert len(frames) == 2
    assert "event: connected" in frames[0]
    event_frame = frames[1]
    assert "event: notification.created" in event_frame
    assert secret_body not in event_frame
    assert "Confidential title" not in event_frame

    data_line = next(line for line in event_frame.splitlines() if line.startswith("data: "))
    envelope = json.loads(data_line.removeprefix("data: "))
    assert envelope["event"] == "notification.created"
    assert envelope["event_type"] == "mention"
    assert envelope["project_id"] == ctx["proj_a_id"]
    assert "body" not in envelope
    assert "title" not in envelope
