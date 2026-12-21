"""Four-layer Slack isolation guard, bindings, rules, delivery log & RBAC tests (TASK-033)."""

from __future__ import annotations

import json
import uuid
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from aegispm.audit.models import AuditEvent
from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.notifications import isolation_guard
from aegispm.notifications.channels import DomainNotificationEvent, ValidationResult
from aegispm.notifications.crypto import decrypt_slack_token
from aegispm.notifications.isolation_guard import (
    post_slack_test_message,
    resolve_active_project_binding,
    verify_outbox_isolation,
    verify_slack_channel,
)
from aegispm.notifications.models import (
    NotificationDelivery,
    NotificationOutbox,
    ProjectSlackBinding,
)
from aegispm.notifications.outbox_service import enqueue_event
from aegispm.projects.models import Project
from aegispm.projects.service import create_project
from aegispm.rbac.models import ProjectMembership
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    login_ip_limiter.reset()
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    csrf = resp.json()["csrf_token"]
    return {"X-CSRF-Token": csrf}


def _seed_slack_workspace() -> dict[str, Any]:
    suffix = uuid.uuid4().hex[:4].upper()
    pw = "SlackGuardPass!2026"
    key_a = f"SA{suffix}"
    key_b = f"SB{suffix}"
    key_c = f"SC{suffix}"
    name_a = f"Secret Alpha NDA {suffix}"
    emails = {
        "admin_a": f"sla.admina.{suffix.lower()}@office.local",
        "lead_a": f"sla.leada.{suffix.lower()}@office.local",
        "contrib_a": f"sla.deva.{suffix.lower()}@office.local",
        "admin_b": f"sla.adminb.{suffix.lower()}@office.local",
        "outsider": f"sla.out.{suffix.lower()}@office.local",
    }
    ids: dict[str, Any] = {
        "pw": pw,
        "key_a": key_a,
        "key_b": key_b,
        "key_c": key_c,
        "name_a": name_a,
        "emails": emails,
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
                    display_name=f"Slack {k}",
                    global_role="ORG_MEMBER",
                    status="ACTIVE",
                    password=pw,
                )
            users = {
                u.email: u
                for u in (await s.scalars(select(User).where(User.email.in_(list(emails.values()))))).all()
            }
            pa = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users[emails["admin_a"]].id,
                key=key_a,
                name=name_a,
                description=None,
                template_type="SOFTWARE_SCRUM",
            )
            pb = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users[emails["admin_b"]].id,
                key=key_b,
                name=f"Project Beta {suffix}",
                description=None,
                template_type="SOFTWARE_SCRUM",
            )
            pc = await create_project(
                s,
                org_id=res.org_id,
                creator_id=users[emails["admin_a"]].id,
                key=key_c,
                name=f"Unbound Gamma {suffix}",
                description=None,
                template_type="SOFTWARE_KANBAN",
            )
            s.add_all(
                [
                    ProjectMembership(
                        project_id=pa.id,
                        user_id=users[emails["lead_a"]].id,
                        role="PROJECT_LEAD",
                    ),
                    ProjectMembership(
                        project_id=pa.id,
                        user_id=users[emails["contrib_a"]].id,
                        role="CONTRIBUTOR",
                    ),
                ]
            )
            await s.commit()
            ids["org_id"] = res.org_id
            ids["pa_id"] = pa.id
            ids["pb_id"] = pb.id
            ids["pc_id"] = pc.id
            ids["admin_a_id"] = users[emails["admin_a"]].id

    run_async(_seed())
    return ids


def _install_fake_slack_hooks(
    monkeypatch: pytest.MonkeyPatch, channels: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    posted: list[dict[str, Any]] = []

    async def _fake_verify(channel_id: str, *, bot_token: str, **_kwargs: Any) -> ValidationResult:
        ch = channels.get(channel_id)
        if ch is None:
            return ValidationResult(
                ok=False,
                channel_id=channel_id,
                error_code="channel_not_found",
                error_message="channel not found",
            )
        if ch.get("is_archived"):
            return ValidationResult(
                ok=False,
                channel_id=channel_id,
                channel_name=ch["name"],
                is_private=ch["is_private"],
                is_member=ch["is_member"],
                error_code="CHANNEL_ARCHIVED",
                error_message="channel archived",
            )
        return ValidationResult(
            ok=True,
            channel_id=channel_id,
            channel_name=ch["name"],
            is_private=ch["is_private"],
            is_member=ch["is_member"],
        )

    async def _fake_post(channel_id: str, *, project_key: str, bot_token: str, **_kwargs: Any) -> str:
        ts = f"1700000000.{len(posted) + 1:06d}"
        posted.append({"channel_id": channel_id, "project_key": project_key, "ts": ts})
        return ts

    monkeypatch.setattr(isolation_guard, "verify_slack_channel", _fake_verify)
    monkeypatch.setattr(isolation_guard, "post_slack_test_message", _fake_post)
    return posted


def test_http_channel_verifier_and_poster_transport() -> None:
    """Verify conversations.info and chat.postMessage HTTP parsing and error redaction."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if request.url.path.endswith("/conversations.info"):
            cid = body["channel"]
            if cid == "C_PRIV_OK":
                return httpx.Response(
                    200,
                    json={
                        "ok": True,
                        "channel": {
                            "id": "C_PRIV_OK",
                            "name": "proj-alpha-priv",
                            "is_private": True,
                            "is_member": True,
                            "is_archived": False,
                        },
                    },
                )
            if cid == "C_ARCH":
                return httpx.Response(
                    200,
                    json={
                        "ok": True,
                        "channel": {
                            "id": "C_ARCH",
                            "name": "old-chan",
                            "is_private": True,
                            "is_member": True,
                            "is_archived": True,
                        },
                    },
                )
            return httpx.Response(200, json={"ok": False, "error": "channel_not_found"})
        if request.url.path.endswith("/chat.postMessage"):
            return httpx.Response(200, json={"ok": True, "ts": "1700000123.000100"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)

    async def _run() -> None:
        fake_tok = "-".join(("xoxb", "test", "token", "1234"))
        ok_res = await verify_slack_channel(
            "C_PRIV_OK",
            bot_token=fake_tok,
            api_base_url="http://fake-slack.local/api",
            transport=transport,
        )
        assert ok_res.ok is True
        assert ok_res.is_private is True
        assert ok_res.is_member is True
        assert ok_res.channel_name == "proj-alpha-priv"

        arch_res = await verify_slack_channel(
            "C_ARCH",
            bot_token=fake_tok,
            api_base_url="http://fake-slack.local/api",
            transport=transport,
        )
        assert arch_res.ok is False
        assert arch_res.error_code == "CHANNEL_ARCHIVED"

        missing_res = await verify_slack_channel(
            "C_MISSING",
            bot_token=fake_tok,
            api_base_url="http://fake-slack.local/api",
            transport=transport,
        )
        assert missing_res.ok is False
        assert missing_res.error_code == "channel_not_found"

        ts = await post_slack_test_message(
            "C_PRIV_OK",
            project_key="ALPHA",
            bot_token=fake_tok,
            api_base_url="http://fake-slack.local/api",
            transport=transport,
        )
        assert ts == "1700000123.000100"

    run_async(_run())


def test_layers_1_and_2_channel_isolation_and_secret_masking(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Layer 1 unique conflict (zero leak), Layer 2 private/member enforcement, REQ-058 masking."""
    ws = _seed_slack_workspace()
    suffix = ws["key_a"][2:]
    ch_alpha = f"C_ALPHA_{suffix}"
    ch_pub = f"C_PUB_{suffix}"
    ch_nomem = f"C_NOMEM_{suffix}"
    ch_arch = f"C_ARCH_{suffix}"
    channels = {
        ch_alpha: {"name": "proj-alpha-private", "is_private": True, "is_member": True},
        ch_pub: {"name": "general-public", "is_private": False, "is_member": True},
        ch_nomem: {"name": "bot-not-invited", "is_private": True, "is_member": False},
        ch_arch: {
            "name": "archived-priv",
            "is_private": True,
            "is_member": True,
            "is_archived": True,
        },
    }
    _install_fake_slack_hooks(monkeypatch, channels)

    hdr_a = _login(client, ws["emails"]["admin_a"], ws["pw"])

    # Layer 2: public channel rejected when allow_public_channel=false (bind & test)
    r_pub = client.post(
        f"/api/v1/projects/{ws['key_a']}/slack/bindings",
        json={"slack_channel_id": ch_pub, "allow_public_channel": False},
        headers=hdr_a,
    )
    assert r_pub.status_code == 422
    assert r_pub.json()["error_code"] == "PUBLIC_CHANNEL_FORBIDDEN"

    r_pub_test = client.post(
        f"/api/v1/projects/{ws['key_a']}/slack/test",
        json={"slack_channel_id": ch_pub, "allow_public_channel": False},
        headers=hdr_a,
    )
    assert r_pub_test.status_code == 422
    assert r_pub_test.json()["error_code"] == "PUBLIC_CHANNEL_FORBIDDEN"

    # Layer 2: bot not in channel -> 422 BOT_NOT_IN_CHANNEL
    r_nomem = client.post(
        f"/api/v1/projects/{ws['key_a']}/slack/bindings",
        json={"slack_channel_id": ch_nomem},
        headers=hdr_a,
    )
    assert r_nomem.status_code == 422
    assert r_nomem.json()["error_code"] == "BOT_NOT_IN_CHANNEL"

    # Layer 2: archived channel -> 422 CHANNEL_ARCHIVED
    r_arch = client.post(
        f"/api/v1/projects/{ws['key_a']}/slack/bindings",
        json={"slack_channel_id": ch_arch},
        headers=hdr_a,
    )
    assert r_arch.status_code == 422
    assert r_arch.json()["error_code"] == "CHANNEL_ARCHIVED"

    # Valid private channel bind with per-project encrypted override token (REQ-058)
    raw_token = "-".join(("xoxb", "secret", "project", "override", "7f2a"))
    r_ok = client.post(
        f"/api/v1/projects/{ws['key_a']}/slack/bindings",
        json={"slack_channel_id": ch_alpha, "override_bot_token": raw_token},
        headers=hdr_a,
    )
    assert r_ok.status_code == 201, r_ok.text
    body = r_ok.json()
    assert body["slack_channel_id"] == ch_alpha
    assert body["token_configured"] is True
    assert body["token_fingerprint"] == "xoxb-...7f2a"
    assert raw_token not in r_ok.text
    binding_a_id = uuid.UUID(body["id"])

    # Verify ciphertext in DB and absence of raw token in audit_events
    async def _check_secret_storage() -> None:
        async with get_session_factory()() as s:
            row = await s.get(ProjectSlackBinding, binding_a_id)
            assert row is not None
            assert row.override_bot_token_enc is not None
            assert row.override_bot_token_enc.startswith("v1:")
            assert raw_token not in row.override_bot_token_enc
            assert decrypt_slack_token(row.override_bot_token_enc) == raw_token
            ev = await s.scalar(
                select(AuditEvent).where(
                    AuditEvent.action == "slack_binding.created",
                    AuditEvent.resource_id == str(binding_a_id),
                )
            )
            assert ev is not None
            assert raw_token not in json.dumps(ev.after_json or {})

    run_async(_check_secret_storage())

    # Layer 1: Project B cannot bind C_ALPHA -> 409 CHANNEL_ALREADY_BOUND without leaking Project A
    hdr_b = _login(client, ws["emails"]["admin_b"], ws["pw"])
    r_conflict = client.post(
        f"/api/v1/projects/{ws['key_b']}/slack/bindings",
        json={"slack_channel_id": ch_alpha},
        headers=hdr_b,
    )
    assert r_conflict.status_code == 409
    assert r_conflict.json()["error_code"] == "CHANNEL_ALREADY_BOUND"
    assert ws["key_a"] not in r_conflict.text
    assert ws["name_a"] not in r_conflict.text

    # Public channel succeeds when allow_public_channel=true, and cannot flip to false while active
    r_pub_ok = client.post(
        f"/api/v1/projects/{ws['key_b']}/slack/bindings",
        json={"slack_channel_id": ch_pub, "allow_public_channel": True},
        headers=hdr_b,
    )
    assert r_pub_ok.status_code == 201, r_pub_ok.text
    pub_binding_id = r_pub_ok.json()["id"]

    r_flip = client.patch(
        f"/api/v1/projects/{ws['key_b']}/slack/bindings/{pub_binding_id}",
        json={"allow_public_channel": False},
        headers=hdr_b,
    )
    assert r_flip.status_code == 422
    assert r_flip.json()["error_code"] == "PUBLIC_CHANNEL_FORBIDDEN"

    # Disabling Project A's binding frees C_ALPHA for Project B
    hdr_a = _login(client, ws["emails"]["admin_a"], ws["pw"])
    r_del = client.delete(
        f"/api/v1/projects/{ws['key_a']}/slack/bindings/{binding_a_id}",
        headers=hdr_a,
    )
    assert r_del.status_code == 204

    hdr_b = _login(client, ws["emails"]["admin_b"], ws["pw"])
    r_rebind = client.post(
        f"/api/v1/projects/{ws['key_b']}/slack/bindings",
        json={"slack_channel_id": ch_alpha},
        headers=hdr_b,
    )
    assert r_rebind.status_code == 201, r_rebind.text


def test_layers_3_and_4_pre_send_isolation_guard_and_zero_fallback(
    client: TestClient,
) -> None:
    """Layer 3 pre-send guard aborts/audits all tampering cases; Layer 4 has zero fallback."""
    assert client is not None
    ws = _seed_slack_workspace()
    suffix = ws["key_a"][2:]
    ch_a = f"C_L3A_{suffix}"
    ch_b = f"C_L3B_{suffix}"

    async def _run() -> None:
        async with get_session_factory()() as s:
            # Layer 4: unbound project C has no binding and enqueues zero outbox rows
            assert await resolve_active_project_binding(s, ws["pc_id"]) is None
            ev_unbound = DomainNotificationEvent(
                org_id=ws["org_id"],
                project_id=ws["pc_id"],
                project_key=ws["key_c"],
                event_type="ticket.blocked",
                actor_id=ws["admin_a_id"],
                actor_name="Admin",
                ticket_key=f"{ws['key_c']}-1",
                ticket_title="Blocked on unbound project",
                blocker_reason="Waiting",
            )
            assert await enqueue_event(s, ev_unbound) is None

            # Seed bindings for A and B
            ba = ProjectSlackBinding(
                project_id=ws["pa_id"],
                slack_channel_id=ch_a,
                slack_channel_name="priv-a",
                is_private=True,
                status="ACTIVE",
            )
            bb = ProjectSlackBinding(
                project_id=ws["pb_id"],
                slack_channel_id=ch_b,
                slack_channel_name="priv-b",
                is_private=True,
                status="ACTIVE",
            )
            s.add_all([ba, bb])
            await s.flush()

            # Happy path via real enqueue_event (ensures payload_json carries project_id)
            ev_ok = DomainNotificationEvent(
                org_id=ws["org_id"],
                project_id=ws["pa_id"],
                project_key=ws["key_a"],
                event_type="ticket.blocked",
                actor_id=ws["admin_a_id"],
                actor_name="Admin",
                ticket_key=f"{ws['key_a']}-1",
                ticket_title="Legit blocked ticket",
                blocker_reason="Waiting on vendor",
            )
            ob_ok = await enqueue_event(s, ev_ok)
            assert ob_ok is not None
            assert ob_ok.payload_json["project_id"] == str(ws["pa_id"])
            res_ok = await verify_outbox_isolation(s, ob_ok)
            assert res_ok.ok is True
            assert ob_ok.status == "PENDING"

            # Tamper Case 1: outbox.project_id != binding.project_id (cross-project binding hijack)
            ob_mismatch = NotificationOutbox(
                org_id=ws["org_id"],
                project_id=ws["pa_id"],
                binding_id=bb.id,
                channel_type="slack",
                event_type="ticket.blocked",
                dedupe_key=f"tamper-bind-{uuid.uuid4()}",
                payload_json={"project_id": str(ws["pa_id"]), "channel": ch_b, "text": "x"},
                status="PROCESSING",
            )
            s.add(ob_mismatch)
            await s.flush()
            r1 = await verify_outbox_isolation(s, ob_mismatch)
            assert r1.ok is False
            assert r1.reason == "binding_project_mismatch"
            assert ob_mismatch.status == "CONFIG_ERROR"

            # Tamper Case 2: payload_json["project_id"] mismatch
            ob_payload = NotificationOutbox(
                org_id=ws["org_id"],
                project_id=ws["pa_id"],
                binding_id=ba.id,
                channel_type="slack",
                event_type="ticket.blocked",
                dedupe_key=f"tamper-payload-{uuid.uuid4()}",
                payload_json={"project_id": str(ws["pb_id"]), "channel": ch_a, "text": "x"},
                status="PROCESSING",
            )
            s.add(ob_payload)
            await s.flush()
            r2 = await verify_outbox_isolation(s, ob_payload)
            assert r2.ok is False
            assert r2.reason == "payload_project_mismatch"
            assert ob_payload.status == "CONFIG_ERROR"

            # Tamper Case 3: payload_json["channel"] hijacked to another channel
            ob_chan = NotificationOutbox(
                org_id=ws["org_id"],
                project_id=ws["pa_id"],
                binding_id=ba.id,
                channel_type="slack",
                event_type="ticket.blocked",
                dedupe_key=f"tamper-chan-{uuid.uuid4()}",
                payload_json={"project_id": str(ws["pa_id"]), "channel": ch_b, "text": "x"},
                status="PROCESSING",
            )
            s.add(ob_chan)
            await s.flush()
            r3 = await verify_outbox_isolation(s, ob_chan)
            assert r3.ok is False
            assert r3.reason == "payload_channel_mismatch"
            assert ob_chan.status == "CONFIG_ERROR"

            # Tamper Case 4: binding DEGRADED
            bb.status = "DEGRADED"
            ob_deg = NotificationOutbox(
                org_id=ws["org_id"],
                project_id=ws["pb_id"],
                binding_id=bb.id,
                channel_type="slack",
                event_type="ticket.blocked",
                dedupe_key=f"tamper-deg-{uuid.uuid4()}",
                payload_json={"project_id": str(ws["pb_id"]), "channel": ch_b, "text": "x"},
                status="PROCESSING",
            )
            s.add(ob_deg)
            await s.flush()
            r4 = await verify_outbox_isolation(s, ob_deg)
            assert r4.ok is False
            assert r4.reason == "binding_not_active:DEGRADED"
            assert ob_deg.status == "CONFIG_ERROR"

            # Tamper Case 5: archived project never emits Slack alerts
            pa_row = await s.get(Project, ws["pa_id"])
            assert pa_row is not None
            pa_row.status = "ARCHIVED"
            ob_arch = NotificationOutbox(
                org_id=ws["org_id"],
                project_id=ws["pa_id"],
                binding_id=ba.id,
                channel_type="slack",
                event_type="ticket.blocked",
                dedupe_key=f"tamper-arch-{uuid.uuid4()}",
                payload_json={"project_id": str(ws["pa_id"]), "channel": ch_a, "text": "x"},
                status="PROCESSING",
            )
            s.add(ob_arch)
            await s.flush()
            r5 = await verify_outbox_isolation(s, ob_arch)
            assert r5.ok is False
            assert r5.reason == "project_not_active:ARCHIVED"
            assert ob_arch.status == "CONFIG_ERROR"

            # Verify all 5 aborts wrote ISOLATION_GUARD_ABORT audit events
            aborted_ids = {
                str(ob_mismatch.id),
                str(ob_payload.id),
                str(ob_chan.id),
                str(ob_deg.id),
                str(ob_arch.id),
            }
            audits = (
                await s.scalars(
                    select(AuditEvent).where(
                        AuditEvent.action == "ISOLATION_GUARD_ABORT",
                        AuditEvent.resource_id.in_(list(aborted_ids)),
                    )
                )
            ).all()
            assert {a.resource_id for a in audits} == aborted_ids
            await s.commit()

    run_async(_run())


def test_rules_test_deliveries_retry_and_rbac(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify rules CRUD, test recovery, project-scoped deliveries, retry, and RBAC matrix."""
    ws = _seed_slack_workspace()
    suffix = ws["key_a"][2:]
    ch_a = f"C_API_A_{suffix}"
    ch_b = f"C_API_B_{suffix}"
    channels = {
        ch_a: {"name": "proj-a-priv", "is_private": True, "is_member": True},
        ch_b: {"name": "proj-b-priv", "is_private": True, "is_member": True},
    }
    posted = _install_fake_slack_hooks(monkeypatch, channels)

    hdr_a = _login(client, ws["emails"]["admin_a"], ws["pw"])
    r_bind = client.post(
        f"/api/v1/projects/{ws['key_a']}/slack/bindings",
        json={"slack_channel_id": ch_a},
        headers=hdr_a,
    )
    assert r_bind.status_code == 201
    binding_a_id = uuid.UUID(r_bind.json()["id"])

    # GET seeded rules + PUT update + reject ALWAYS_DISABLED event
    r_rules = client.get(f"/api/v1/projects/{ws['key_a']}/slack/rules", headers=hdr_a)
    assert r_rules.status_code == 200
    event_types = {item["event_type"] for item in r_rules.json()["items"]}
    assert "ticket.blocked" in event_types
    assert "ticket.metadata_edited" not in event_types

    r_bad_rule = client.put(
        f"/api/v1/projects/{ws['key_a']}/slack/rules",
        json={
            "rules": [{"event_type": "ticket.metadata_edited", "enabled": True, "delivery_mode": "REALTIME"}]
        },
        headers=hdr_a,
    )
    assert r_bad_rule.status_code == 422
    assert r_bad_rule.json()["error_code"] == "INVALID_EVENT_TYPE"

    r_upd_rules = client.put(
        f"/api/v1/projects/{ws['key_a']}/slack/rules",
        json={
            "rules": [
                {
                    "event_type": "ticket.unblocked",
                    "enabled": True,
                    "delivery_mode": "REALTIME",
                    "filter_json": {},
                }
            ]
        },
        headers=hdr_a,
    )
    assert r_upd_rules.status_code == 200
    unblocked = next(i for i in r_upd_rules.json()["items"] if i["event_type"] == "ticket.unblocked")
    assert unblocked["enabled"] is True

    # Seed deliveries & outbox rows across Project A and Project B, plus mark A DEGRADED
    outbox_ids: dict[str, uuid.UUID] = {}

    async def _seed_deliveries() -> None:
        async with get_session_factory()() as s:
            ba = await s.get(ProjectSlackBinding, binding_a_id)
            assert ba is not None
            ba.status = "DEGRADED"
            bb = ProjectSlackBinding(
                project_id=ws["pb_id"],
                slack_channel_id=ch_b,
                slack_channel_name="proj-b-priv",
                is_private=True,
                status="ACTIVE",
            )
            s.add(bb)
            await s.flush()

            ob_dlq = NotificationOutbox(
                org_id=ws["org_id"],
                project_id=ws["pa_id"],
                binding_id=ba.id,
                channel_type="slack",
                event_type="ticket.blocked",
                dedupe_key=f"dlq-{uuid.uuid4()}",
                payload_json={"project_id": str(ws["pa_id"]), "channel": ch_a, "text": "dlq"},
                status="DLQ",
                attempts=5,
                last_error="timeout",
            )
            ob_sent = NotificationOutbox(
                org_id=ws["org_id"],
                project_id=ws["pa_id"],
                binding_id=ba.id,
                channel_type="slack",
                event_type="sprint.started",
                dedupe_key=f"sent-{uuid.uuid4()}",
                payload_json={"project_id": str(ws["pa_id"]), "channel": ch_a, "text": "sent"},
                status="SENT",
                attempts=1,
            )
            ob_b = NotificationOutbox(
                org_id=ws["org_id"],
                project_id=ws["pb_id"],
                binding_id=bb.id,
                channel_type="slack",
                event_type="ticket.blocked",
                dedupe_key=f"projb-{uuid.uuid4()}",
                payload_json={"project_id": str(ws["pb_id"]), "channel": ch_b, "text": "b"},
                status="DLQ",
                attempts=5,
            )
            s.add_all([ob_dlq, ob_sent, ob_b])
            await s.flush()
            s.add_all(
                [
                    NotificationDelivery(
                        outbox_id=ob_dlq.id,
                        project_id=ws["pa_id"],
                        binding_id=ba.id,
                        attempt_number=5,
                        status="DLQ",
                        http_status=503,
                        latency_ms=120,
                        error_code="timeout",
                    ),
                    NotificationDelivery(
                        outbox_id=ob_b.id,
                        project_id=ws["pb_id"],
                        binding_id=bb.id,
                        attempt_number=5,
                        status="DLQ",
                        http_status=503,
                        latency_ms=99,
                        error_code="secret_b_error",
                    ),
                ]
            )
            await s.commit()
            outbox_ids["dlq"] = ob_dlq.id
            outbox_ids["sent"] = ob_sent.id
            outbox_ids["proj_b"] = ob_b.id

    run_async(_seed_deliveries())

    # POST /test recovers DEGRADED binding -> ACTIVE and sends test message
    r_test = client.post(
        f"/api/v1/projects/{ws['key_a']}/slack/test",
        json={"binding_id": str(binding_a_id)},
        headers=hdr_a,
    )
    assert r_test.status_code == 200, r_test.text
    assert r_test.json()["ok"] is True
    assert len(posted) == 1
    assert (
        client.get(f"/api/v1/projects/{ws['key_a']}/slack/bindings", headers=hdr_a).json()["items"][0][
            "status"
        ]
        == "ACTIVE"
    )

    # GET /deliveries returns only Project A rows (never leaks Project B)
    r_deliv = client.get(f"/api/v1/projects/{ws['key_a']}/slack/deliveries", headers=hdr_a)
    assert r_deliv.status_code == 200
    assert r_deliv.json()["total_count"] == 1
    assert "secret_b_error" not in r_deliv.text

    # POST /outbox/{id}/retry resets DLQ -> PENDING; rejects SENT (409) & cross-project (404)
    r_retry = client.post(
        f"/api/v1/projects/{ws['key_a']}/slack/outbox/{outbox_ids['dlq']}/retry",
        headers=hdr_a,
    )
    assert r_retry.status_code == 200
    assert r_retry.json()["status"] == "PENDING"
    assert r_retry.json()["attempts"] == 0

    r_retry_sent = client.post(
        f"/api/v1/projects/{ws['key_a']}/slack/outbox/{outbox_ids['sent']}/retry",
        headers=hdr_a,
    )
    assert r_retry_sent.status_code == 409
    assert r_retry_sent.json()["error_code"] == "OUTBOX_NOT_RETRYABLE"

    r_retry_cross = client.post(
        f"/api/v1/projects/{ws['key_a']}/slack/outbox/{outbox_ids['proj_b']}/retry",
        headers=hdr_a,
    )
    assert r_retry_cross.status_code == 404

    # RBAC checks: PROJECT_LEAD can read, cannot configure/retry
    hdr_lead = _login(client, ws["emails"]["lead_a"], ws["pw"])
    assert client.get(f"/api/v1/projects/{ws['key_a']}/slack/bindings", headers=hdr_lead).status_code == 200
    assert client.get(f"/api/v1/projects/{ws['key_a']}/slack/rules", headers=hdr_lead).status_code == 200
    assert client.get(f"/api/v1/projects/{ws['key_a']}/slack/deliveries", headers=hdr_lead).status_code == 200
    assert (
        client.post(
            f"/api/v1/projects/{ws['key_a']}/slack/bindings",
            json={"slack_channel_id": "C_NEW_LEAD"},
            headers=hdr_lead,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/projects/{ws['key_a']}/slack/outbox/{outbox_ids['dlq']}/retry",
            headers=hdr_lead,
        ).status_code
        == 403
    )

    # RBAC checks: CONTRIBUTOR gets 403; non-member gets 404
    hdr_contrib = _login(client, ws["emails"]["contrib_a"], ws["pw"])
    r_contrib_get = client.get(f"/api/v1/projects/{ws['key_a']}/slack/bindings", headers=hdr_contrib)
    assert r_contrib_get.status_code == 403
    assert (
        client.post(
            f"/api/v1/projects/{ws['key_a']}/slack/test",
            json={},
            headers=hdr_contrib,
        ).status_code
        == 403
    )

    hdr_out = _login(client, ws["emails"]["outsider"], ws["pw"])
    assert client.get(f"/api/v1/projects/{ws['key_a']}/slack/bindings", headers=hdr_out).status_code == 404
    assert (
        client.post(
            f"/api/v1/projects/{ws['key_a']}/slack/bindings",
            json={"slack_channel_id": ch_a},
            headers=hdr_out,
        ).status_code
        == 404
    )
