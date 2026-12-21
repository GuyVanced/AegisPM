"""Tests for typed ticket links, watchers, member-scoped comments & chronological activity timeline."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.projects.models import Project
from aegispm.projects.service import create_project
from aegispm.rbac.models import ProjectMembership
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from aegispm.tickets.models import Comment, Ticket, TicketLink
from tests.conftest import run_async


def _seed_collab_workspace() -> dict[str, str]:
    suffix = uuid.uuid4().hex[:4].upper()
    pw = "CollabStrongPass!2026"
    key_a = f"CA{suffix}"
    key_b = f"CB{suffix}"

    emails = {
        "padmin": f"cadmin.{suffix.lower()}@office.local",
        "lead": f"clead.{suffix.lower()}@office.local",
        "contrib1": f"cdev1.{suffix.lower()}@office.local",
        "contrib2": f"cdev2.{suffix.lower()}@office.local",
        "dual": f"cdual.{suffix.lower()}@office.local",
        "viewer": f"cview.{suffix.lower()}@office.local",
        "outsider": f"cout.{suffix.lower()}@office.local",
        "deactivated": f"cdead.{suffix.lower()}@office.local",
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
                    display_name=f"Collab {k}",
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
                name="Collab Alpha",
                description="Primary project for ticket collaboration tests",
                template_type="SOFTWARE_SCRUM",
            )
            proj_b = await create_project(
                s,
                org_id=res.org_id,
                creator_id=res.admin_user_id,
                key=key_b,
                name=f"ConfidentialCollab-{suffix}",
                description="Isolated secondary project",
                template_type="DESIGN_REVIEW",
            )
            ids["proj_a_id"] = str(proj_a.id)
            ids["proj_b_id"] = str(proj_b.id)

            memberships = [
                (proj_a.id, users["padmin"].id, "PROJECT_ADMIN"),
                (proj_a.id, users["lead"].id, "PROJECT_LEAD"),
                (proj_a.id, users["contrib1"].id, "CONTRIBUTOR"),
                (proj_a.id, users["contrib2"].id, "CONTRIBUTOR"),
                (proj_a.id, users["dual"].id, "CONTRIBUTOR"),
                (proj_a.id, users["viewer"].id, "VIEWER"),
                (proj_a.id, users["deactivated"].id, "CONTRIBUTOR"),
                (proj_b.id, users["outsider"].id, "PROJECT_ADMIN"),
                (proj_b.id, users["dual"].id, "CONTRIBUTOR"),
            ]
            for pid, uid, role in memberships:
                s.add(ProjectMembership(project_id=pid, user_id=uid, role=role))
            await s.commit()

    run_async(_seed())
    return ids


def _login(client: TestClient, email: str, password: str) -> str:
    login_ip_limiter.reset()
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return str(resp.json()["csrf_token"])


def _create_ticket(client: TestClient, csrf: str, project_key: str, title: str) -> dict[str, object]:
    resp = client.post(
        f"/api/v1/projects/{project_key}/tickets",
        json={"title": title},
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert isinstance(data, dict)
    return data


def test_typed_links_inverses_normalization_and_validation(client: TestClient) -> None:
    env = _seed_collab_workspace()
    csrf = _login(client, env["email_contrib1"], env["pw"])
    key_a = env["key_a"]

    t1 = _create_ticket(client, csrf, key_a, "API gateway timeout fix")
    t2 = _create_ticket(client, csrf, key_a, "Checkout retry queue")
    t3 = _create_ticket(client, csrf, key_a, "Legacy payment adapter")
    k1, k2, k3 = str(t1["key"]), str(t2["key"]), str(t3["key"])

    # Create BLOCKS edge: k1 BLOCKS k2
    r_blocks = client.post(
        f"/api/v1/tickets/{k1}/links",
        json={"target_ticket_key": k2, "link_type": "BLOCKS"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_blocks.status_code == 201, r_blocks.text
    link_blocks = r_blocks.json()
    assert link_blocks["link_type"] == "BLOCKS"
    assert link_blocks["direction"] == "OUTGOING"
    assert link_blocks["ticket"]["key"] == k2

    # Reading links on k2 computes inverse BLOCKED_BY dynamically (single row in DB)
    r_k2_links = client.get(f"/api/v1/tickets/{k2}/links")
    assert r_k2_links.status_code == 200
    k2_items = r_k2_links.json()["items"]
    assert len(k2_items) == 1
    assert k2_items[0]["link_type"] == "BLOCKED_BY"
    assert k2_items[0]["direction"] == "INCOMING"
    assert k2_items[0]["ticket"]["key"] == k1

    async def _count_links_between(a_id: str, b_id: str) -> int:
        async with get_session_factory()() as s:
            rows = (
                await s.scalars(
                    select(TicketLink).where(
                        (
                            (TicketLink.source_ticket_id == uuid.UUID(a_id))
                            & (TicketLink.target_ticket_id == uuid.UUID(b_id))
                        )
                        | (
                            (TicketLink.source_ticket_id == uuid.UUID(b_id))
                            & (TicketLink.target_ticket_id == uuid.UUID(a_id))
                        )
                    )
                )
            ).all()
            return len(rows)

    assert run_async(_count_links_between(str(t1["id"]), str(t2["id"]))) == 1

    # Creating BLOCKED_BY normalizes to a single stored BLOCKS edge (source=k1, target=k3)
    r_blocked_by = client.post(
        f"/api/v1/tickets/{k3}/links",
        json={"target_ticket_key": k1, "link_type": "BLOCKED_BY"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_blocked_by.status_code == 201, r_blocked_by.text
    assert r_blocked_by.json()["link_type"] == "BLOCKED_BY"
    assert r_blocked_by.json()["direction"] == "INCOMING"
    assert r_blocked_by.json()["ticket"]["key"] == k1

    r_k1_links = client.get(f"/api/v1/tickets/{k1}/links")
    assert r_k1_links.status_code == 200
    k1_by_target = {item["ticket"]["key"]: item for item in r_k1_links.json()["items"]}
    assert k1_by_target[k3]["link_type"] == "BLOCKS"
    assert k1_by_target[k3]["direction"] == "OUTGOING"

    # Duplicate BLOCKS edge returns 409
    r_dup = client.post(
        f"/api/v1/tickets/{k1}/links",
        json={"target_ticket_key": k3, "link_type": "BLOCKS"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error_code"] == "DUPLICATE_TICKET_LINK"

    # RELATES_TO symmetric duplicate check
    r_rel = client.post(
        f"/api/v1/tickets/{k1}/links",
        json={"target_ticket_key": k2, "link_type": "RELATES_TO"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_rel.status_code == 201
    r_rel_rev = client.post(
        f"/api/v1/tickets/{k2}/links",
        json={"target_ticket_key": k1, "link_type": "RELATES_TO"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_rel_rev.status_code == 409
    assert r_rel_rev.json()["error_code"] == "DUPLICATE_TICKET_LINK"

    # DUPLICATES and dynamic DUPLICATED_BY inverse
    r_dupl = client.post(
        f"/api/v1/tickets/{k2}/links",
        json={"target_ticket_key": k3, "link_type": "DUPLICATES"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_dupl.status_code == 201
    r_k3_links = client.get(f"/api/v1/tickets/{k3}/links")
    k3_by_target = {item["ticket"]["key"]: item for item in r_k3_links.json()["items"]}
    assert k3_by_target[k2]["link_type"] == "DUPLICATED_BY"
    assert k3_by_target[k2]["direction"] == "INCOMING"

    # Self-link returns 422
    r_self = client.post(
        f"/api/v1/tickets/{k1}/links",
        json={"target_ticket_key": k1, "link_type": "RELATES_TO"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_self.status_code == 422
    assert r_self.json()["error_code"] == "SELF_LINK_FORBIDDEN"

    # VIEWER cannot create or delete links (403)
    csrf_viewer = _login(client, env["email_viewer"], env["pw"])
    r_viewer_create = client.post(
        f"/api/v1/tickets/{k1}/links",
        json={"target_ticket_key": k3, "link_type": "RELATES_TO"},
        headers={"X-CSRF-Token": csrf_viewer},
    )
    assert r_viewer_create.status_code == 403
    r_viewer_del = client.delete(
        f"/api/v1/tickets/{k1}/links/{link_blocks['id']}",
        headers={"X-CSRF-Token": csrf_viewer},
    )
    assert r_viewer_del.status_code == 403

    # Contributor deletes link (204)
    csrf = _login(client, env["email_contrib1"], env["pw"])
    r_del = client.delete(
        f"/api/v1/tickets/{k1}/links/{link_blocks['id']}",
        headers={"X-CSRF-Token": csrf},
    )
    assert r_del.status_code == 204
    r_k2_after = client.get(f"/api/v1/tickets/{k2}/links")
    assert all(item["id"] != link_blocks["id"] for item in r_k2_after.json()["items"])


def test_cross_project_link_isolation_and_redaction(client: TestClient) -> None:
    env = _seed_collab_workspace()
    key_a, key_b = env["key_a"], env["key_b"]

    csrf_out = _login(client, env["email_outsider"], env["pw"])
    tb = _create_ticket(client, csrf_out, key_b, "Confidential launch asset")
    kb = str(tb["key"])

    csrf_c1 = _login(client, env["email_contrib1"], env["pw"])
    ta = _create_ticket(client, csrf_c1, key_a, "Public onboarding task")
    ka = str(ta["key"])

    # AC 1: Cross-project link to unauthorized project returns 404 (zero leakage)
    r_unauth = client.post(
        f"/api/v1/tickets/{ka}/links",
        json={"target_ticket_key": kb, "link_type": "BLOCKS"},
        headers={"X-CSRF-Token": csrf_c1},
    )
    assert r_unauth.status_code == 404
    assert r_unauth.json()["error_code"] == "TICKET_NOT_FOUND"

    # Authorized dual-project member can create cross-project link
    csrf_dual = _login(client, env["email_dual"], env["pw"])
    r_cross = client.post(
        f"/api/v1/tickets/{ka}/links",
        json={"target_ticket_key": kb, "link_type": "BLOCKS"},
        headers={"X-CSRF-Token": csrf_dual},
    )
    assert r_cross.status_code == 201, r_cross.text
    cross_link_id = r_cross.json()["id"]

    # Dual member sees cross-project link and unredacted key in activity
    r_dual_links = client.get(f"/api/v1/tickets/{ka}/links")
    assert r_dual_links.status_code == 200
    assert [item["ticket"]["key"] for item in r_dual_links.json()["items"]] == [kb]

    r_dual_act = client.get(f"/api/v1/tickets/{ka}/activity")
    link_events_dual = [ev for ev in r_dual_act.json()["items"] if ev["action"] == "ticket.link_created"]
    assert len(link_events_dual) == 1
    assert link_events_dual[0]["after"]["target_key"] == kb

    # Single-project member (contrib1) does NOT see confidential link and cannot delete it (404)
    csrf_c1 = _login(client, env["email_contrib1"], env["pw"])
    r_c1_links = client.get(f"/api/v1/tickets/{ka}/links")
    assert r_c1_links.status_code == 200
    assert r_c1_links.json()["items"] == []

    r_c1_del = client.delete(
        f"/api/v1/tickets/{ka}/links/{cross_link_id}",
        headers={"X-CSRF-Token": csrf_c1},
    )
    assert r_c1_del.status_code == 404

    # Activity timeline redacts confidential cross-project target_key for contrib1
    r_c1_act = client.get(f"/api/v1/tickets/{ka}/activity")
    link_events_c1 = [ev for ev in r_c1_act.json()["items"] if ev["action"] == "ticket.link_created"]
    assert len(link_events_c1) == 1
    assert link_events_c1[0]["after"]["target_key"] == "[Restricted ticket]"
    assert "target_project_id" not in link_events_c1[0]["after"]


def test_watchers_auto_watch_toggle_rbac_and_archived_freeze(client: TestClient) -> None:
    env = _seed_collab_workspace()
    key_a = env["key_a"]

    csrf_c1 = _login(client, env["email_contrib1"], env["pw"])
    t1 = _create_ticket(client, csrf_c1, key_a, "Watcher coverage ticket")
    k1 = str(t1["key"])

    # Reporter auto-watches
    r_w1 = client.get(f"/api/v1/tickets/{k1}/watchers")
    assert r_w1.status_code == 200
    w1 = r_w1.json()
    assert w1["watcher_count"] == 1
    assert w1["is_watching"] is True
    assert w1["items"][0]["user_id"] == env["id_contrib1"]

    # VIEWER can watch and unwatch idempotently
    csrf_v = _login(client, env["email_viewer"], env["pw"])
    r_wv = client.get(f"/api/v1/tickets/{k1}/watchers")
    assert r_wv.json()["is_watching"] is False

    r_watch = client.post(f"/api/v1/tickets/{k1}/watch", headers={"X-CSRF-Token": csrf_v})
    assert r_watch.status_code == 200
    assert r_watch.json() == {"ticket_key": k1, "is_watching": True, "watcher_count": 2}

    r_watch_again = client.post(f"/api/v1/tickets/{k1}/watch", headers={"X-CSRF-Token": csrf_v})
    assert r_watch_again.status_code == 200
    assert r_watch_again.json()["watcher_count"] == 2

    r_unwatch = client.delete(f"/api/v1/tickets/{k1}/watch", headers={"X-CSRF-Token": csrf_v})
    assert r_unwatch.status_code == 200
    assert r_unwatch.json() == {"ticket_key": k1, "is_watching": False, "watcher_count": 1}

    r_unwatch_again = client.delete(f"/api/v1/tickets/{k1}/watch", headers={"X-CSRF-Token": csrf_v})
    assert r_unwatch_again.status_code == 200
    assert r_unwatch_again.json()["watcher_count"] == 1

    # Non-member gets 404
    csrf_out = _login(client, env["email_outsider"], env["pw"])
    assert client.get(f"/api/v1/tickets/{k1}/watchers").status_code == 404
    assert client.post(f"/api/v1/tickets/{k1}/watch", headers={"X-CSRF-Token": csrf_out}).status_code == 404
    assert client.delete(f"/api/v1/tickets/{k1}/watch", headers={"X-CSRF-Token": csrf_out}).status_code == 404

    # Archived project freezes watch/unwatch with 409
    async def _archive_proj_a() -> None:
        async with get_session_factory()() as s:
            await s.execute(
                update(Project).where(Project.id == uuid.UUID(env["proj_a_id"])).values(status="ARCHIVED")
            )
            await s.commit()

    run_async(_archive_proj_a())
    csrf_v = _login(client, env["email_viewer"], env["pw"])
    r_arch = client.post(f"/api/v1/tickets/{k1}/watch", headers={"X-CSRF-Token": csrf_v})
    assert r_arch.status_code == 409
    assert r_arch.json()["error_code"] == "PROJECT_ARCHIVED"


def test_member_scoped_comments_mentions_edit_history_and_soft_delete(client: TestClient) -> None:
    env = _seed_collab_workspace()
    key_a = env["key_a"]

    csrf_c1 = _login(client, env["email_contrib1"], env["pw"])
    t1 = _create_ticket(client, csrf_c1, key_a, "Discuss rollout plan")
    k1 = str(t1["key"])

    local_c2 = env["email_contrib2"].split("@", 1)[0]
    local_out = env["email_outsider"].split("@", 1)[0]
    local_dead = env["email_deactivated"].split("@", 1)[0]
    local_lead = env["email_lead"].split("@", 1)[0]

    # AC 2: Mentions resolve strictly to active project members (ignore outsider, deactivated, inline code)
    body = (
        f"Hey @{local_c2}, please review. Ignored: @{local_out}, @{local_dead}, and inline `@{local_lead}`."
    )
    r_c = client.post(
        f"/api/v1/tickets/{k1}/comments",
        json={"body_md": body},
        headers={"X-CSRF-Token": csrf_c1},
    )
    assert r_c.status_code == 201, r_c.text
    c1 = r_c.json()
    assert c1["body_md"] == body
    assert c1["mentioned_user_ids"] == [env["id_contrib2"]]
    assert c1["is_edited"] is False
    assert c1["edited_at"] is None
    assert c1["deleted_at"] is None

    # Another contributor cannot edit or delete contrib1's comment (403)
    csrf_c2 = _login(client, env["email_contrib2"], env["pw"])
    r_c2_edit = client.patch(
        f"/api/v1/tickets/{k1}/comments/{c1['id']}",
        json={"body_md": "Hijacked edit"},
        headers={"X-CSRF-Token": csrf_c2},
    )
    assert r_c2_edit.status_code == 403
    assert r_c2_edit.json()["error_code"] == "COMMENT_EDIT_FORBIDDEN"

    r_c2_del = client.delete(
        f"/api/v1/tickets/{k1}/comments/{c1['id']}",
        headers={"X-CSRF-Token": csrf_c2},
    )
    assert r_c2_del.status_code == 403
    assert r_c2_del.json()["error_code"] == "COMMENT_DELETE_FORBIDDEN"

    # VIEWER cannot post comments (403)
    csrf_v = _login(client, env["email_viewer"], env["pw"])
    r_v_post = client.post(
        f"/api/v1/tickets/{k1}/comments",
        json={"body_md": "Viewer comment"},
        headers={"X-CSRF-Token": csrf_v},
    )
    assert r_v_post.status_code == 403

    # Author edits comment -> edited_at tracked & mentions re-resolved
    csrf_c1 = _login(client, env["email_contrib1"], env["pw"])
    updated_body = f"Updated: looping in @{env['email_lead']} now."
    r_edit = client.patch(
        f"/api/v1/tickets/{k1}/comments/{c1['id']}",
        json={"body_md": updated_body},
        headers={"X-CSRF-Token": csrf_c1},
    )
    assert r_edit.status_code == 200, r_edit.text
    edited = r_edit.json()
    assert edited["body_md"] == updated_body
    assert edited["mentioned_user_ids"] == [env["id_lead"]]
    assert edited["is_edited"] is True
    assert edited["edited_at"] is not None

    # Second comment authored by contrib1 to verify author self-delete
    r_c_self = client.post(
        f"/api/v1/tickets/{k1}/comments",
        json={"body_md": "Temporary note"},
        headers={"X-CSRF-Token": csrf_c1},
    )
    assert r_c_self.status_code == 201
    c_self_id = r_c_self.json()["id"]
    assert (
        client.delete(
            f"/api/v1/tickets/{k1}/comments/{c_self_id}",
            headers={"X-CSRF-Token": csrf_c1},
        ).status_code
        == 204
    )

    # PROJECT_LEAD can moderate / soft-delete contrib1's comment
    csrf_lead = _login(client, env["email_lead"], env["pw"])
    r_lead_del = client.delete(
        f"/api/v1/tickets/{k1}/comments/{c1['id']}",
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_lead_del.status_code == 204

    # Default GET /comments excludes soft-deleted; include_deleted=true returns redacted tombstone
    r_list = client.get(f"/api/v1/tickets/{k1}/comments")
    assert r_list.status_code == 200
    assert r_list.json()["items"] == []

    r_list_all = client.get(f"/api/v1/tickets/{k1}/comments", params={"include_deleted": "true"})
    assert r_list_all.status_code == 200
    tombstones = r_list_all.json()["items"]
    assert len(tombstones) == 2
    assert all(item["body_md"] == "[Comment deleted]" for item in tombstones)
    assert all(item["mentioned_user_ids"] == [] for item in tombstones)
    assert all(item["deleted_at"] is not None for item in tombstones)

    # Verify DB row retained with deleted_at set
    async def _get_comment_deleted_at(cid: str) -> object:
        async with get_session_factory()() as s:
            row = await s.scalar(select(Comment).where(Comment.id == uuid.UUID(cid)))
            assert row is not None
            return row.deleted_at

    assert run_async(_get_comment_deleted_at(c1["id"])) is not None

    # Non-member outsider gets 404 on comments
    csrf_out = _login(client, env["email_outsider"], env["pw"])
    assert client.get(f"/api/v1/tickets/{k1}/comments").status_code == 404
    assert (
        client.post(
            f"/api/v1/tickets/{k1}/comments",
            json={"body_md": "Sneak in"},
            headers={"X-CSRF-Token": csrf_out},
        ).status_code
        == 404
    )


def test_chronological_activity_timeline(client: TestClient) -> None:
    env = _seed_collab_workspace()
    key_a = env["key_a"]

    csrf_lead = _login(client, env["email_lead"], env["pw"])
    t1 = _create_ticket(client, csrf_lead, key_a, "Timeline root ticket")
    t2 = _create_ticket(client, csrf_lead, key_a, "Timeline peer ticket")
    k1, k2 = str(t1["key"]), str(t2["key"])

    # 2. Field edit
    r_upd = client.patch(
        f"/api/v1/tickets/{k1}",
        json={"title": "Timeline root ticket (updated)", "version": 1},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_upd.status_code == 200, r_upd.text

    # 3. Status transition
    r_tr = client.post(
        f"/api/v1/tickets/{k1}/transition",
        json={"to_status": "TODO", "version": 2},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_tr.status_code == 200, r_tr.text

    # 4. Link created
    r_lnk = client.post(
        f"/api/v1/tickets/{k1}/links",
        json={"target_ticket_key": k2, "link_type": "RELATES_TO"},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_lnk.status_code == 201, r_lnk.text

    # 5-7. Comment created, edited, soft-deleted
    r_cm = client.post(
        f"/api/v1/tickets/{k1}/comments",
        json={"body_md": "First timeline comment"},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_cm.status_code == 201
    cid = r_cm.json()["id"]

    r_cm_ed = client.patch(
        f"/api/v1/tickets/{k1}/comments/{cid}",
        json={"body_md": "Edited timeline comment"},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_cm_ed.status_code == 200

    r_cm_del = client.delete(
        f"/api/v1/tickets/{k1}/comments/{cid}",
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_cm_del.status_code == 204

    # Fetch chronological activity timeline
    r_act = client.get(f"/api/v1/tickets/{k1}/activity")
    assert r_act.status_code == 200, r_act.text
    body = r_act.json()
    assert body["ticket_key"] == k1
    items = body["items"]

    observed = [(item["kind"], item["action"]) for item in items]
    assert observed == [
        ("lifecycle", "ticket.created"),
        ("field_edit", "ticket.updated"),
        ("status_change", "ticket.transitioned"),
        ("link", "ticket.link_created"),
        ("comment", "ticket.comment_created"),
        ("comment", "ticket.comment_edited"),
        ("comment", "ticket.comment_deleted"),
    ]
    assert all(item["actor_display_name"] == "Collab lead" for item in items)
    timestamps = [item["created_at"] for item in items]
    assert timestamps == sorted(timestamps)

    # Non-member outsider gets 404
    _login(client, env["email_outsider"], env["pw"])
    assert client.get(f"/api/v1/tickets/{k1}/activity").status_code == 404
    assert client.get(f"/api/v1/tickets/{k1}").status_code == 404
    assert run_async(_ticket_exists(str(t1["id"]))) is True


async def _ticket_exists(ticket_id: str) -> bool:
    async with get_session_factory()() as s:
        row = await s.scalar(select(Ticket.id).where(Ticket.id == uuid.UUID(ticket_id)))
        return row is not None
