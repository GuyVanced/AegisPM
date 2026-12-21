"""Tests for TASK-031: Project-Scoped Real-Time Board SSE Stream (REQ-053)."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from datetime import date, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.projects.events import emit_project_event, stream_project_events
from aegispm.projects.models import Project
from aegispm.projects.service import create_project
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from aegispm.sprints.schemas import SprintCompleteRequest, SprintCreateRequest, SprintStartRequest
from aegispm.sprints.service import complete_sprint, create_sprint, start_sprint
from aegispm.tickets.models import Ticket
from aegispm.tickets.schemas import (
    TicketBulkMutateRequest,
    TicketCreateRequest,
    TicketTransitionRequest,
    TicketUpdateRequest,
)
from aegispm.tickets.service import (
    bulk_mutate_tickets,
    create_ticket,
    soft_delete_ticket,
    transition_ticket,
    update_ticket,
)
from tests.conftest import run_async


def _seed_sse_workspace() -> dict[str, Any]:
    suffix = uuid.uuid4().hex[:4].upper()
    pw = "SseStrongPass!2026"
    key_a = f"SA{suffix}"
    key_b = f"SB{suffix}"

    emails = {
        "lead": f"slead.{suffix.lower()}@office.local",
        "alice": f"salice.{suffix.lower()}@office.local",
        "bob": f"sbob.{suffix.lower()}@office.local",
        "outsider": f"sout.{suffix.lower()}@office.local",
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
            ctx["org_id"] = str(res.org_id)
            for k, em in emails.items():
                await ensure_user(
                    s,
                    org_id=res.org_id,
                    email=em,
                    display_name=f"SSE {k}",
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
                name="SSE Alpha",
                description="Primary board SSE project",
                template_type="SOFTWARE_SCRUM",
            )
            proj_b = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users["outsider"].id,
                key=key_b,
                name="SSE Beta",
                description="Isolated board SSE project",
                template_type="SOFTWARE_SCRUM",
            )
            ctx["proj_a_id"] = str(proj_a.id)
            ctx["proj_b_id"] = str(proj_b.id)

            s.add(ProjectMembership(project_id=proj_a.id, user_id=users["alice"].id, role="CONTRIBUTOR"))
            s.add(ProjectMembership(project_id=proj_a.id, user_id=users["bob"].id, role="CONTRIBUTOR"))
            await s.commit()

    run_async(_seed())
    return ctx


def _login(client: TestClient, email: str, password: str) -> str:
    login_ip_limiter.reset()
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return str(resp.json()["csrf_token"])


def _parse_sse_frame(frame: str) -> tuple[str, dict[str, Any]]:
    event_name = ""
    data_str = "{}"
    for line in frame.splitlines():
        if line.startswith("event: "):
            event_name = line.removeprefix("event: ")
        elif line.startswith("data: "):
            data_str = line.removeprefix("data: ")
    return event_name, json.loads(data_str)


def test_project_sse_auth_and_invisibility(client: TestClient) -> None:
    ctx = _seed_sse_workspace()
    key_a = ctx["key_a"]

    # 1. Unauthenticated caller -> 401
    unauth = client.get(f"/api/v1/projects/{key_a}/events/stream", params={"max_events": 0})
    assert unauth.status_code == 401

    # 2. Non-member caller -> 404 (project invisibility invariant)
    _login(client, ctx["email_outsider"], ctx["pw"])
    outsider_resp = client.get(f"/api/v1/projects/{key_a}/events/stream", params={"max_events": 0})
    assert outsider_resp.status_code == 404
    assert outsider_resp.json()["error_code"] == "PROJECT_NOT_FOUND"

    # 3. Unknown project key -> 404
    missing_resp = client.get("/api/v1/projects/NOPE999/events/stream", params={"max_events": 0})
    assert missing_resp.status_code == 404

    # 4. Authorized member -> 200 text/event-stream + connected frame
    _login(client, ctx["email_alice"], ctx["pw"])
    with client.stream("GET", f"/api/v1/projects/{key_a}/events/stream", params={"max_events": 0}) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        assert resp.headers["cache-control"] == "no-cache"
        assert resp.headers["x-accel-buffering"] == "no"
        body = "".join(resp.iter_text())
        assert "event: connected" in body
        assert ctx["proj_a_id"] in body
        assert key_a in body


def test_project_sse_delivers_ticket_and_sprint_events_isolated_without_pii(
    client: TestClient,
) -> None:
    _ = client
    ctx = _seed_sse_workspace()
    org_id = uuid.UUID(ctx["org_id"])
    proj_a_id = uuid.UUID(ctx["proj_a_id"])
    proj_b_id = uuid.UUID(ctx["proj_b_id"])
    key_a = ctx["key_a"]
    secret_title = "CONFIDENTIAL_BOARD_TITLE_8821"
    secret_desc = "CONFIDENTIAL_BOARD_DESC_9932"

    alice_actor = Actor(
        user_id=uuid.UUID(ctx["id_alice"]),
        org_id=org_id,
        email=ctx["email_alice"],
        display_name="SSE alice",
        global_role="ORG_MEMBER",
        auth_method="session",
    )
    lead_actor = Actor(
        user_id=uuid.UUID(ctx["id_lead"]),
        org_id=org_id,
        email=ctx["email_lead"],
        display_name="SSE lead",
        global_role="ORG_MEMBER",
        auth_method="session",
    )
    outsider_actor = Actor(
        user_id=uuid.UUID(ctx["id_outsider"]),
        org_id=org_id,
        email=ctx["email_outsider"],
        display_name="SSE outsider",
        global_role="ORG_MEMBER",
        auth_method="session",
    )

    async def _run_e2e() -> tuple[list[str], float, str, str]:
        # Pre-create a PLANNED sprint with one seed ticket in Project A before opening the stream
        async with get_session_factory()() as s:
            proj_a = await s.scalar(select(Project).where(Project.id == proj_a_id))
            assert proj_a is not None
            sprint = await create_sprint(
                s,
                project=proj_a,
                actor=lead_actor,
                payload=SprintCreateRequest(
                    name="Sprint 1",
                    start_date=date.today(),
                    end_date=date.today() + timedelta(days=14),
                ),
            )
            sprint_id = sprint.id
            seed_ticket = await create_ticket(
                s,
                project=proj_a,
                role="PROJECT_ADMIN",
                actor=lead_actor,
                payload=TicketCreateRequest(title="Seed sprint ticket"),
            )
            db_seed = await s.scalar(select(Ticket).where(Ticket.id == seed_ticket.id))
            assert db_seed is not None
            db_seed.sprint_id = sprint_id
            await s.commit()

        frames: list[str] = []
        ready = asyncio.Event()

        async def _consumer() -> None:
            async for frame in stream_project_events(
                actor=alice_actor,
                project_id=proj_a_id,
                project_key=key_a,
                heartbeat_seconds=3.0,
                max_events=7,
            ):
                frames.append(frame)
                if "event: connected" in frame:
                    ready.set()

        task = asyncio.create_task(_consumer())
        await asyncio.wait_for(ready.wait(), timeout=5.0)
        started_at = time.monotonic()

        # Cross-project mutation in Project B MUST NOT leak to Project A's stream
        async with get_session_factory()() as s:
            proj_b = await s.scalar(select(Project).where(Project.id == proj_b_id))
            assert proj_b is not None
            await create_ticket(
                s,
                project=proj_b,
                role="PROJECT_ADMIN",
                actor=outsider_actor,
                payload=TicketCreateRequest(title="Other project secret ticket"),
            )
            await s.commit()

        # 1. Ticket created in Project A
        async with get_session_factory()() as s:
            proj_a = await s.scalar(select(Project).where(Project.id == proj_a_id))
            assert proj_a is not None
            created = await create_ticket(
                s,
                project=proj_a,
                role="PROJECT_ADMIN",
                actor=lead_actor,
                payload=TicketCreateRequest(title=secret_title, description_md=secret_desc),
            )
            await s.commit()
            ticket_key = created.key

        # 2. Ticket updated
        async with get_session_factory()() as s:
            proj_a = await s.scalar(select(Project).where(Project.id == proj_a_id))
            ticket = await s.scalar(
                select(Ticket).where(Ticket.project_id == proj_a_id, Ticket.key == ticket_key)
            )
            assert proj_a is not None and ticket is not None
            updated = await update_ticket(
                s,
                ticket=ticket,
                project=proj_a,
                role="PROJECT_ADMIN",
                actor=lead_actor,
                payload=TicketUpdateRequest(priority="HIGH"),
                if_match=f'W/"{ticket.version}"',
            )

        # 3. Ticket transitioned
        async with get_session_factory()() as s:
            proj_a = await s.scalar(select(Project).where(Project.id == proj_a_id))
            ticket = await s.scalar(
                select(Ticket).where(Ticket.project_id == proj_a_id, Ticket.key == ticket_key)
            )
            assert proj_a is not None and ticket is not None
            await transition_ticket(
                s,
                ticket=ticket,
                project=proj_a,
                role="PROJECT_ADMIN",
                actor=lead_actor,
                payload=TicketTransitionRequest(to_status="IN_PROGRESS"),
                if_match=f'W/"{updated.version}"',
            )

        # 4. Bulk mutate
        async with get_session_factory()() as s:
            proj_a = await s.scalar(select(Project).where(Project.id == proj_a_id))
            assert proj_a is not None
            bulk_res = await bulk_mutate_tickets(
                s,
                project=proj_a,
                role="PROJECT_ADMIN",
                actor=lead_actor,
                payload=TicketBulkMutateRequest(ticket_keys=[ticket_key], priority="URGENT"),
            )
            assert len(bulk_res.succeeded) == 1

        # 5. Soft delete
        async with get_session_factory()() as s:
            proj_a = await s.scalar(select(Project).where(Project.id == proj_a_id))
            ticket = await s.scalar(
                select(Ticket).where(Ticket.project_id == proj_a_id, Ticket.key == ticket_key)
            )
            assert proj_a is not None and ticket is not None
            await soft_delete_ticket(
                s,
                ticket=ticket,
                project=proj_a,
                role="PROJECT_ADMIN",
                actor=lead_actor,
                if_match=f'W/"{ticket.version}"',
            )

        # 6. Sprint started
        async with get_session_factory()() as s:
            proj_a = await s.scalar(select(Project).where(Project.id == proj_a_id))
            assert proj_a is not None
            await start_sprint(
                s,
                project=proj_a,
                sprint_id=sprint_id,
                actor=lead_actor,
                payload=SprintStartRequest(),
            )

        # 7. Sprint completed
        async with get_session_factory()() as s:
            proj_a = await s.scalar(select(Project).where(Project.id == proj_a_id))
            assert proj_a is not None
            await complete_sprint(
                s,
                project=proj_a,
                sprint_id=sprint_id,
                actor=lead_actor,
                payload=SprintCompleteRequest(rollover_destination="BACKLOG"),
            )

        await asyncio.wait_for(task, timeout=5.0)
        elapsed = time.monotonic() - started_at
        return frames, elapsed, ticket_key, str(sprint_id)

    frames, elapsed, ticket_key, sprint_id_str = run_async(_run_e2e())
    assert elapsed < 3.0, f"Expected sub-second SSE delivery; total elapsed={elapsed:.3f}s"
    assert len(frames) == 8  # 1 connected + 7 mutation events

    joined = "".join(frames)
    assert secret_title not in joined
    assert secret_desc not in joined
    assert ctx["proj_b_id"] not in joined
    assert ctx["key_b"] not in joined

    parsed = [_parse_sse_frame(f) for f in frames[1:]]
    assert [(ev, data["action"]) for ev, data in parsed] == [
        ("ticket.changed", "created"),
        ("ticket.changed", "updated"),
        ("ticket.changed", "transitioned"),
        ("ticket.changed", "bulk_mutated"),
        ("ticket.changed", "deleted"),
        ("sprint.changed", "started"),
        ("sprint.changed", "completed"),
    ]
    assert parsed[0][1]["ticket_key"] == ticket_key
    assert parsed[0][1]["project_id"] == ctx["proj_a_id"]
    assert parsed[0][1]["actor_id"] == ctx["id_lead"]
    assert parsed[3][1]["ticket_keys"] == [ticket_key]
    assert parsed[5][1]["sprint_id"] == sprint_id_str
    assert parsed[6][1]["sprint_id"] == sprint_id_str


def test_project_sse_disconnects_on_membership_revocation(client: TestClient) -> None:
    ctx = _seed_sse_workspace()
    org_id = uuid.UUID(ctx["org_id"])
    proj_a_id = uuid.UUID(ctx["proj_a_id"])
    key_a = ctx["key_a"]
    alice_id = uuid.UUID(ctx["id_alice"])
    bob_id = uuid.UUID(ctx["id_bob"])

    alice_actor = Actor(
        user_id=alice_id,
        org_id=org_id,
        email=ctx["email_alice"],
        display_name="SSE alice",
        global_role="ORG_MEMBER",
        auth_method="session",
    )
    bob_actor = Actor(
        user_id=bob_id,
        org_id=org_id,
        email=ctx["email_bob"],
        display_name="SSE bob",
        global_role="ORG_MEMBER",
        auth_method="session",
    )

    async def _run_revocation() -> tuple[list[str], list[str]]:
        alice_frames: list[str] = []
        bob_frames: list[str] = []
        alice_ready = asyncio.Event()
        bob_ready = asyncio.Event()

        async def _consume_alice() -> None:
            async for frame in stream_project_events(
                actor=alice_actor,
                project_id=proj_a_id,
                project_key=key_a,
                heartbeat_seconds=10.0,
                max_events=5,
            ):
                alice_frames.append(frame)
                if "event: connected" in frame:
                    alice_ready.set()

        async def _consume_bob() -> None:
            async for frame in stream_project_events(
                actor=bob_actor,
                project_id=proj_a_id,
                project_key=key_a,
                heartbeat_seconds=10.0,
                max_events=1,
            ):
                bob_frames.append(frame)
                if "event: connected" in frame:
                    bob_ready.set()

        t_alice = asyncio.create_task(_consume_alice())
        t_bob = asyncio.create_task(_consume_bob())
        await asyncio.wait_for(asyncio.gather(alice_ready.wait(), bob_ready.wait()), timeout=5.0)

        # Revoke Alice -> Alice disconnects immediately; Bob ignores it and still gets next ticket event
        async with get_session_factory()() as s:
            await emit_project_event(
                s,
                project_id=proj_a_id,
                event="membership.revoked",
                project_key=key_a,
                actor_id=uuid.UUID(ctx["id_lead"]),
                target_user_id=alice_id,
            )
            await s.commit()

        await asyncio.wait_for(t_alice, timeout=3.0)

        async with get_session_factory()() as s:
            await emit_project_event(
                s,
                project_id=proj_a_id,
                event="ticket.changed",
                action="updated",
                project_key=key_a,
                ticket_key=f"{key_a}-1",
                version=2,
                actor_id=uuid.UUID(ctx["id_lead"]),
            )
            await s.commit()

        await asyncio.wait_for(t_bob, timeout=3.0)
        return alice_frames, bob_frames

    alice_frames, bob_frames = run_async(_run_revocation())
    # Alice got only the connected frame and then disconnected cleanly
    assert len(alice_frames) == 1
    assert "event: connected" in alice_frames[0]

    # Bob did NOT receive membership.revoked, and did receive the subsequent ticket.changed event
    assert len(bob_frames) == 2
    assert "membership.revoked" not in "".join(bob_frames)
    ev, data = _parse_sse_frame(bob_frames[1])
    assert ev == "ticket.changed"
    assert data["ticket_key"] == f"{key_a}-1"

    # Also verify HTTP DELETE /members/{user_id} succeeds and immediately blocks SSE with 404
    csrf_lead = _login(client, ctx["email_lead"], ctx["pw"])
    del_resp = client.delete(
        f"/api/v1/projects/{key_a}/members/{ctx['id_alice']}",
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert del_resp.status_code == 204, del_resp.text

    _login(client, ctx["email_alice"], ctx["pw"])
    denied = client.get(f"/api/v1/projects/{key_a}/events/stream", params={"max_events": 0})
    assert denied.status_code == 404
