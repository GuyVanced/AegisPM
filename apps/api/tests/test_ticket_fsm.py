"""Unit & API integration tests for Ticket Lifecycle FSM and cycle-time tracking (REQ-038, REQ-043)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from aegispm.audit.models import AuditEvent
from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.projects.service import archive_project, create_project
from aegispm.rbac.models import ProjectMembership
from aegispm.shared.db import get_session_factory
from aegispm.shared.errors import AegisError
from aegispm.shared.rate_limit import login_ip_limiter
from aegispm.tickets.fsm import (
    ProjectFSMContext,
    TicketFSMState,
    TransitionCommand,
    compute_active_cycle_time_seconds,
    compute_cycle_time_seconds,
    compute_lead_time_seconds,
    evaluate_transition,
    list_allowed_transitions,
)
from aegispm.tickets.models import Ticket
from tests.conftest import run_async

SCRUM_STATUSES = frozenset(
    {"BACKLOG", "TODO", "IN_PROGRESS", "BLOCKED", "IN_REVIEW", "QA_READY", "DONE", "CANCELLED"}
)
KANBAN_STATUSES = frozenset({"BACKLOG", "TODO", "IN_PROGRESS", "BLOCKED", "IN_REVIEW", "DONE", "CANCELLED"})
DESIGN_STATUSES = frozenset({"BACKLOG", "TODO", "IN_PROGRESS", "BLOCKED", "IN_REVIEW", "DONE", "CANCELLED"})
OPS_STATUSES = frozenset({"BACKLOG", "TODO", "IN_PROGRESS", "BLOCKED", "DONE", "CANCELLED"})


def _scrum_ctx(*, qa_gate_enabled: bool = True, status: str = "ACTIVE") -> ProjectFSMContext:
    return ProjectFSMContext(
        project_status=status,
        template_type="SOFTWARE_SCRUM",
        qa_gate_enabled=qa_gate_enabled,
        enabled_statuses=SCRUM_STATUSES,
    )


def _design_ctx(*, qa_gate_enabled: bool = False) -> ProjectFSMContext:
    return ProjectFSMContext(
        project_status="ACTIVE",
        template_type="DESIGN_REVIEW",
        qa_gate_enabled=qa_gate_enabled,
        enabled_statuses=DESIGN_STATUSES,
    )


def _ops_ctx() -> ProjectFSMContext:
    return ProjectFSMContext(
        project_status="ACTIVE",
        template_type="GENERAL_OPS",
        qa_gate_enabled=False,
        enabled_statuses=OPS_STATUSES,
    )


# ---------------------------------------------------------------------------
# Pure FSM Unit Tests
# ---------------------------------------------------------------------------


def test_fsm_qa_gate_blocks_contributor_direct_done_and_backlog_done() -> None:
    reporter = uuid.uuid4()
    contrib = uuid.uuid4()
    ctx = _scrum_ctx(qa_gate_enabled=True)
    t0 = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)

    # BACKLOG -> DONE rejected (422) for contributor without fast_close
    backlog_state = TicketFSMState(status_key="BACKLOG", assignee_id=None, reporter_id=reporter)
    with pytest.raises(AegisError) as exc_bl:
        evaluate_transition(
            backlog_state,
            TransitionCommand(to_status="DONE", actor_id=contrib, actor_role="CONTRIBUTOR"),
            ctx,
            now=t0,
        )
    assert exc_bl.value.status == 422
    assert exc_bl.value.error_code == "INVALID_TRANSITION"

    # BACKLOG -> DONE with fast_close still rejected (403) for contributor
    with pytest.raises(AegisError) as exc_fc:
        evaluate_transition(
            backlog_state,
            TransitionCommand(
                to_status="DONE",
                actor_id=contrib,
                actor_role="CONTRIBUTOR",
                fast_close=True,
                reason="Attempting unauthorized fast close",
            ),
            ctx,
            now=t0,
        )
    assert exc_fc.value.status == 403
    assert exc_fc.value.error_code == "TRANSITION_FORBIDDEN"

    # IN_PROGRESS -> DONE rejected (403 QA_GATE_REQUIRED) for both CONTRIBUTOR and QA_REVIEWER
    # when qa_gate_enabled=True (06-state-and-workflows.md Section 1.2: PROJECT_LEAD+ only)
    in_prog = TicketFSMState(
        status_key="IN_PROGRESS",
        assignee_id=contrib,
        reporter_id=reporter,
        started_at=t0,
    )
    for denied_role in ("CONTRIBUTOR", "QA_REVIEWER"):
        with pytest.raises(AegisError) as exc_ip:
            evaluate_transition(
                in_prog,
                TransitionCommand(to_status="DONE", actor_id=contrib, actor_role=denied_role),
                ctx,
                now=t0 + timedelta(minutes=30),
            )
        assert exc_ip.value.status == 403
        assert exc_ip.value.error_code == "QA_GATE_REQUIRED"

    # IN_REVIEW -> DONE also rejected (403 QA_GATE_REQUIRED) for contributor when qa_gate_enabled=True
    in_rev = TicketFSMState(
        status_key="IN_REVIEW",
        assignee_id=contrib,
        reporter_id=reporter,
        started_at=t0,
    )
    with pytest.raises(AegisError) as exc_ir:
        evaluate_transition(
            in_rev,
            TransitionCommand(to_status="DONE", actor_id=contrib, actor_role="CONTRIBUTOR"),
            ctx,
            now=t0 + timedelta(minutes=30),
        )
    assert exc_ir.value.status == 403
    assert exc_ir.value.error_code == "QA_GATE_REQUIRED"


def test_fsm_explicitly_forbidden_transitions_and_guards() -> None:
    reporter = uuid.uuid4()
    lead = uuid.uuid4()
    ctx = _scrum_ctx(qa_gate_enabled=True)
    t0 = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)

    # BACKLOG -> IN_REVIEW and BACKLOG -> QA_READY forbidden
    backlog = TicketFSMState(status_key="BACKLOG", assignee_id=None, reporter_id=reporter)
    for bad_target in ("IN_REVIEW", "QA_READY", "BLOCKED", "BACKLOG"):
        with pytest.raises(AegisError) as exc:
            evaluate_transition(
                backlog,
                TransitionCommand(
                    to_status=bad_target,
                    actor_id=lead,
                    actor_role="PROJECT_LEAD",
                    blocker_reason="Valid blocker reason",
                ),
                ctx,
                now=t0,
            )
        assert exc.value.status == 422

    # DONE -> BACKLOG forbidden (must reopen to IN_PROGRESS or TODO)
    done = TicketFSMState(
        status_key="DONE",
        assignee_id=lead,
        reporter_id=reporter,
        started_at=t0,
        completed_at=t0 + timedelta(hours=1),
        resolution="COMPLETED",
    )
    with pytest.raises(AegisError) as exc_db:
        evaluate_transition(
            done,
            TransitionCommand(
                to_status="BACKLOG",
                actor_id=lead,
                actor_role="PROJECT_LEAD",
                reason="Trying direct backlog reopen",
            ),
            ctx,
            now=t0 + timedelta(hours=2),
        )
    assert exc_db.value.status == 422
    assert exc_db.value.error_code == "INVALID_TRANSITION"

    # Soft-deleted ticket cannot transition
    deleted_state = TicketFSMState(status_key="TODO", assignee_id=None, reporter_id=reporter, deleted=True)
    with pytest.raises(AegisError) as exc_del:
        evaluate_transition(
            deleted_state,
            TransitionCommand(to_status="IN_PROGRESS", actor_id=lead, actor_role="PROJECT_LEAD"),
            ctx,
            now=t0,
        )
    assert exc_del.value.status == 422
    assert exc_del.value.error_code == "TICKET_DELETED"

    # Archived project cannot transition
    archived_ctx = _scrum_ctx(status="ARCHIVED")
    with pytest.raises(AegisError) as exc_arch:
        evaluate_transition(
            backlog,
            TransitionCommand(to_status="TODO", actor_id=lead, actor_role="PROJECT_LEAD"),
            archived_ctx,
            now=t0,
        )
    assert exc_arch.value.status == 409
    assert exc_arch.value.error_code == "PROJECT_ARCHIVED"

    # VIEWER cannot transition
    with pytest.raises(AegisError) as exc_view:
        evaluate_transition(
            backlog,
            TransitionCommand(to_status="TODO", actor_id=lead, actor_role="VIEWER"),
            ctx,
            now=t0,
        )
    assert exc_view.value.status == 403


def test_fsm_blocker_reason_and_cancel_resolution_and_cycle_time() -> None:
    reporter = uuid.uuid4()
    other = uuid.uuid4()
    lead = uuid.uuid4()
    ctx = _scrum_ctx(qa_gate_enabled=True)
    t0 = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)

    state = TicketFSMState(status_key="BACKLOG", assignee_id=None, reporter_id=reporter)

    # Start work: auto-assigns actor & sets started_at
    r1 = evaluate_transition(
        state,
        TransitionCommand(to_status="IN_PROGRESS", actor_id=other, actor_role="CONTRIBUTOR"),
        ctx,
        now=t0,
    )
    assert r1.auto_assigned is True
    assert r1.next_state.assignee_id == other
    assert r1.next_state.started_at == t0

    # Block requires min 5 non-whitespace chars
    with pytest.raises(AegisError) as exc_short:
        evaluate_transition(
            r1.next_state,
            TransitionCommand(
                to_status="BLOCKED",
                actor_id=other,
                actor_role="CONTRIBUTOR",
                blocker_reason="  abc ",
            ),
            ctx,
            now=t0 + timedelta(minutes=10),
        )
    assert exc_short.value.status == 422
    assert exc_short.value.error_code == "BLOCKER_REASON_REQUIRED"

    # Block succeeds & sets blocked_since
    t1 = t0 + timedelta(minutes=10)
    r2 = evaluate_transition(
        r1.next_state,
        TransitionCommand(
            to_status="BLOCKED",
            actor_id=other,
            actor_role="CONTRIBUTOR",
            blocker_reason="Waiting on payment sandbox keys",
        ),
        ctx,
        now=t1,
    )
    assert r2.next_state.blocked_since == t1
    assert r2.next_state.blocker_reason == "Waiting on payment sandbox keys"
    assert r2.next_state.blocked_duration_sec == 0

    # Unblock after 5 minutes (300s) -> accumulates blocked_duration_sec & clears blocked_since
    t2 = t1 + timedelta(seconds=300)
    r3 = evaluate_transition(
        r2.next_state,
        TransitionCommand(to_status="IN_PROGRESS", actor_id=other, actor_role="CONTRIBUTOR"),
        ctx,
        now=t2,
    )
    assert r3.blocked_delta_sec == 300
    assert r3.next_state.blocked_duration_sec == 300
    assert r3.next_state.blocked_since is None
    assert r3.next_state.blocker_reason is None
    assert r3.next_state.started_at == t0  # immutable!

    # Second block for 120s then cancel by lead -> accumulates 300 + 120 = 420s
    t3 = t2 + timedelta(minutes=5)
    r4 = evaluate_transition(
        r3.next_state,
        TransitionCommand(
            to_status="BLOCKED",
            actor_id=other,
            actor_role="CONTRIBUTOR",
            blocker_reason="Blocked again by legal review",
        ),
        ctx,
        now=t3,
    )
    # Contributor cannot cancel a BLOCKED ticket
    with pytest.raises(AegisError) as exc_c:
        evaluate_transition(
            r4.next_state,
            TransitionCommand(
                to_status="CANCELLED",
                actor_id=other,
                actor_role="CONTRIBUTOR",
                resolution="WONT_DO",
            ),
            ctx,
            now=t3 + timedelta(seconds=120),
        )
    assert exc_c.value.status == 403

    # Lead cannot cancel without resolution or with COMPLETED
    for bad_res in (None, "   ", "COMPLETED"):
        with pytest.raises(AegisError) as exc_r:
            evaluate_transition(
                r4.next_state,
                TransitionCommand(
                    to_status="CANCELLED",
                    actor_id=lead,
                    actor_role="PROJECT_LEAD",
                    resolution=bad_res,
                ),
                ctx,
                now=t3 + timedelta(seconds=120),
            )
        assert exc_r.value.status == 422

    t4 = t3 + timedelta(seconds=120)
    r5 = evaluate_transition(
        r4.next_state,
        TransitionCommand(
            to_status="CANCELLED",
            actor_id=lead,
            actor_role="PROJECT_LEAD",
            resolution="WONT_DO",
        ),
        ctx,
        now=t4,
    )
    assert r5.next_state.status_key == "CANCELLED"
    assert r5.next_state.resolution == "WONT_DO"
    assert r5.next_state.blocked_duration_sec == 420
    assert r5.next_state.blocked_since is None
    assert r5.next_state.blocker_reason is None

    # Cycle/lead time helpers
    created = t0 - timedelta(hours=1)
    completed = t0 + timedelta(hours=2)
    assert compute_lead_time_seconds(created, completed) == 3 * 3600
    assert compute_cycle_time_seconds(t0, completed) == 2 * 3600
    assert compute_active_cycle_time_seconds(t0, completed, 420) == 2 * 3600 - 420
    assert compute_lead_time_seconds(created, None) is None
    assert compute_cycle_time_seconds(None, completed) is None


def test_fsm_template_differences_design_and_ops_and_qa_rejection() -> None:
    reporter = uuid.uuid4()
    contrib = uuid.uuid4()
    qa = uuid.uuid4()
    lead = uuid.uuid4()
    t0 = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)

    in_prog = TicketFSMState(
        status_key="IN_PROGRESS",
        assignee_id=contrib,
        reporter_id=reporter,
        started_at=t0,
    )

    # GENERAL_OPS: no IN_REVIEW, contributor CAN go IN_PROGRESS -> DONE directly
    ops = _ops_ctx()
    with pytest.raises(AegisError) as exc_ops:
        evaluate_transition(
            in_prog,
            TransitionCommand(to_status="IN_REVIEW", actor_id=contrib, actor_role="CONTRIBUTOR"),
            ops,
            now=t0 + timedelta(minutes=5),
        )
    assert exc_ops.value.status == 422
    assert exc_ops.value.error_code == "STATUS_NOT_IN_WORKFLOW"

    res_ops_done = evaluate_transition(
        in_prog,
        TransitionCommand(to_status="DONE", actor_id=contrib, actor_role="CONTRIBUTOR"),
        ops,
        now=t0 + timedelta(minutes=5),
    )
    assert res_ops_done.next_state.status_key == "DONE"
    assert res_ops_done.next_state.resolution == "COMPLETED"

    # DESIGN_REVIEW: contributor CANNOT skip IN_REVIEW, must go IN_PROGRESS -> IN_REVIEW -> DONE
    design = _design_ctx()
    with pytest.raises(AegisError) as exc_des:
        evaluate_transition(
            in_prog,
            TransitionCommand(to_status="DONE", actor_id=contrib, actor_role="CONTRIBUTOR"),
            design,
            now=t0 + timedelta(minutes=5),
        )
    assert exc_des.value.status == 403

    r_rev = evaluate_transition(
        in_prog,
        TransitionCommand(to_status="IN_REVIEW", actor_id=contrib, actor_role="CONTRIBUTOR"),
        design,
        now=t0 + timedelta(minutes=5),
    )
    # QA rejecting IN_REVIEW -> IN_PROGRESS requires min 5 char reason
    with pytest.raises(AegisError) as exc_qa_rej:
        evaluate_transition(
            r_rev.next_state,
            TransitionCommand(to_status="IN_PROGRESS", actor_id=qa, actor_role="QA_REVIEWER", reason="no"),
            design,
            now=t0 + timedelta(minutes=6),
        )
    assert exc_qa_rej.value.status == 422
    assert exc_qa_rej.value.error_code == "REASON_REQUIRED"

    # Contributor moving IN_REVIEW -> IN_PROGRESS does NOT require reason
    r_back = evaluate_transition(
        r_rev.next_state,
        TransitionCommand(to_status="IN_PROGRESS", actor_id=contrib, actor_role="CONTRIBUTOR"),
        design,
        now=t0 + timedelta(minutes=6),
    )
    assert r_back.next_state.status_key == "IN_PROGRESS"

    # Lead CAN fast-complete IN_PROGRESS -> DONE on DESIGN_REVIEW
    r_lead_done = evaluate_transition(
        in_prog,
        TransitionCommand(to_status="DONE", actor_id=lead, actor_role="PROJECT_LEAD"),
        design,
        now=t0 + timedelta(minutes=10),
    )
    assert r_lead_done.next_state.status_key == "DONE"

    # Allowed transitions helper checks
    opts_contrib_scrum = list_allowed_transitions(
        in_prog,
        actor_id=contrib,
        actor_role="CONTRIBUTOR",
        project=_scrum_ctx(qa_gate_enabled=True),
    )
    assert "DONE" not in {o.to_status for o in opts_contrib_scrum}
    assert {"TODO", "BLOCKED", "IN_REVIEW", "QA_READY"} == {o.to_status for o in opts_contrib_scrum}


# ---------------------------------------------------------------------------
# Full Postgres API Integration Tests
# ---------------------------------------------------------------------------


def _seed_fsm_workspace() -> dict[str, str]:
    suffix = uuid.uuid4().hex[:4].upper()
    pw = "FsmStrongPass!2026"
    scrum_key = f"FS{suffix}"
    kanban_key = f"FK{suffix}"
    ops_key = f"FO{suffix}"
    other_key = f"FX{suffix}"

    emails = {
        "padmin": f"fadmin.{suffix.lower()}@office.local",
        "lead": f"flead.{suffix.lower()}@office.local",
        "qa": f"fqa.{suffix.lower()}@office.local",
        "contrib": f"fdev.{suffix.lower()}@office.local",
        "viewer": f"fview.{suffix.lower()}@office.local",
        "outsider": f"fout.{suffix.lower()}@office.local",
    }
    ids: dict[str, str] = {
        "pw": pw,
        "scrum_key": scrum_key,
        "kanban_key": kanban_key,
        "ops_key": ops_key,
        "other_key": other_key,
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
            users: dict[str, User] = {}
            for k, em in emails.items():
                await ensure_user(
                    s,
                    org_id=res.org_id,
                    email=em,
                    display_name=f"FSM {k}",
                    global_role="ORG_MEMBER",
                    status="ACTIVE",
                    password=pw,
                )
            await s.flush()
            for k, em in emails.items():
                u = await s.scalar(select(User).where(User.email == em.lower()))
                assert u is not None
                users[k] = u
                ids[f"id_{k}"] = str(u.id)

            p_scrum = await create_project(
                s,
                org_id=res.org_id,
                creator_id=res.admin_user_id,
                key=scrum_key,
                name="FSM Scrum",
                description="QA-gated scrum project",
                template_type="SOFTWARE_SCRUM",
            )
            p_kanban = await create_project(
                s,
                org_id=res.org_id,
                creator_id=res.admin_user_id,
                key=kanban_key,
                name="FSM Kanban",
                description="Kanban project",
                template_type="SOFTWARE_KANBAN",
            )
            p_ops = await create_project(
                s,
                org_id=res.org_id,
                creator_id=res.admin_user_id,
                key=ops_key,
                name="FSM Ops",
                description="Ops project",
                template_type="GENERAL_OPS",
            )
            p_other = await create_project(
                s,
                org_id=res.org_id,
                creator_id=res.admin_user_id,
                key=other_key,
                name="FSM Isolated",
                description="Isolated project",
                template_type="SOFTWARE_SCRUM",
            )
            ids["scrum_id"] = str(p_scrum.id)
            ids["kanban_id"] = str(p_kanban.id)
            ids["ops_id"] = str(p_ops.id)

            for proj in (p_scrum, p_kanban, p_ops):
                s.add_all(
                    [
                        ProjectMembership(
                            project_id=proj.id, user_id=users["padmin"].id, role="PROJECT_ADMIN"
                        ),
                        ProjectMembership(project_id=proj.id, user_id=users["lead"].id, role="PROJECT_LEAD"),
                        ProjectMembership(project_id=proj.id, user_id=users["qa"].id, role="QA_REVIEWER"),
                        ProjectMembership(
                            project_id=proj.id, user_id=users["contrib"].id, role="CONTRIBUTOR"
                        ),
                        ProjectMembership(project_id=proj.id, user_id=users["viewer"].id, role="VIEWER"),
                    ]
                )
            s.add(
                ProjectMembership(project_id=p_other.id, user_id=users["outsider"].id, role="PROJECT_ADMIN")
            )
            await s.commit()

    run_async(_seed())
    return ids


def _login(client: TestClient, email: str, password: str) -> str:
    login_ip_limiter.reset()
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return str(resp.json()["csrf_token"])


def test_api_scrum_qa_gate_full_lifecycle_and_cycle_time_tracking(client: TestClient) -> None:
    env = _seed_fsm_workspace()
    scrum_key = env["scrum_key"]

    # Contributor creates ticket in BACKLOG
    csrf_dev = _login(client, env["email_contrib"], env["pw"])
    r_create = client.post(
        f"/api/v1/projects/{scrum_key}/tickets",
        json={"title": "Implement FSM transition endpoint"},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_create.status_code == 201, r_create.text
    t = r_create.json()
    tkey = t["key"]
    assert t["status_key"] == "BACKLOG"
    assert t["started_at"] is None
    assert t["completed_at"] is None
    assert t["blocked_since"] is None
    assert t["blocked_duration_sec"] == 0

    # Allowed transitions for contributor in BACKLOG
    r_opts = client.get(f"/api/v1/tickets/{tkey}/transitions")
    assert r_opts.status_code == 200
    opts = {item["to_status"]: item for item in r_opts.json()["transitions"]}
    assert set(opts.keys()) == {"TODO", "IN_PROGRESS", "CANCELLED"}
    assert opts["CANCELLED"]["requires_resolution"] is True

    # AC 1: Contributor cannot jump BACKLOG -> DONE (422)
    r_bad_bl = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "DONE", "version": 1},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_bad_bl.status_code == 422
    assert r_bad_bl.json()["error_code"] == "INVALID_TRANSITION"

    # BACKLOG -> IN_PROGRESS: sets started_at and auto-assigns contributor
    r_ip = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "IN_PROGRESS"},
        headers={"X-CSRF-Token": csrf_dev, "If-Match": 'W/"1"'},
    )
    assert r_ip.status_code == 200, r_ip.text
    assert r_ip.headers.get("ETag") == 'W/"2"'
    t2 = r_ip.json()
    assert t2["status_key"] == "IN_PROGRESS"
    assert t2["assignee_id"] == env["id_contrib"]
    assert t2["started_at"] is not None
    first_started_at = t2["started_at"]

    # AC 1: Contributor cannot jump IN_PROGRESS -> DONE when qa_gate_enabled=True (403 QA_GATE_REQUIRED)
    r_bad_done = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "DONE", "version": 2},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_bad_done.status_code == 403
    assert r_bad_done.json()["error_code"] == "QA_GATE_REQUIRED"

    # AC 1: BLOCKED without blocker_reason or < 5 chars returns 422
    r_bad_blk = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "BLOCKED", "version": 2, "blocker_reason": "tiny"},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_bad_blk.status_code == 422
    assert r_bad_blk.json()["error_code"] == "BLOCKER_REASON_REQUIRED"

    # IN_PROGRESS -> BLOCKED with valid reason
    r_blk = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "BLOCKED", "version": 2, "blocker_reason": "Waiting for staging DB snapshot"},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_blk.status_code == 200, r_blk.text
    t3 = r_blk.json()
    assert t3["status_key"] == "BLOCKED"
    assert t3["blocked_since"] is not None
    assert t3["blocker_reason"] == "Waiting for staging DB snapshot"
    assert t3["version"] == 3

    # Backdate blocked_since by 180 seconds in DB to verify exact accumulation on unblock
    async def _backdate_blocked_since() -> None:
        async with get_session_factory()() as s:
            await s.execute(
                update(Ticket)
                .where(Ticket.key == tkey)
                .values(blocked_since=datetime.now(UTC) - timedelta(seconds=180))
            )
            await s.commit()

    run_async(_backdate_blocked_since())

    # BLOCKED -> IN_PROGRESS accumulates >= 180s, clears blocked_since & blocker_reason, preserves started_at
    r_unblk = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "IN_PROGRESS", "version": 3},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_unblk.status_code == 200, r_unblk.text
    t4 = r_unblk.json()
    assert t4["status_key"] == "IN_PROGRESS"
    assert t4["blocked_since"] is None
    assert t4["blocker_reason"] is None
    assert t4["blocked_duration_sec"] >= 179
    assert t4["started_at"] == first_started_at

    # IN_PROGRESS -> IN_REVIEW -> QA_READY
    r_rev = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "IN_REVIEW", "version": 4},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_rev.status_code == 200
    r_qa = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "QA_READY", "version": 5},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_qa.status_code == 200

    # Contributor cannot approve QA_READY -> DONE
    r_dev_qa_done = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "DONE", "version": 6},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_dev_qa_done.status_code == 403
    assert r_dev_qa_done.json()["error_code"] == "QA_GATE_REQUIRED"

    # QA Reviewer rejects QA_READY -> IN_PROGRESS (requires min 5 char reason)
    csrf_qa = _login(client, env["email_qa"], env["pw"])
    r_qa_rej_bad = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "IN_PROGRESS", "version": 6, "reason": "no"},
        headers={"X-CSRF-Token": csrf_qa},
    )
    assert r_qa_rej_bad.status_code == 422
    assert r_qa_rej_bad.json()["error_code"] == "REASON_REQUIRED"

    r_qa_rej = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "IN_PROGRESS", "version": 6, "reason": "Edge case fails on empty payload"},
        headers={"X-CSRF-Token": csrf_qa},
    )
    assert r_qa_rej.status_code == 200
    assert r_qa_rej.json()["started_at"] == first_started_at

    # Move back to QA_READY then QA Reviewer approves to DONE
    r_qa2 = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "QA_READY", "version": 7},
        headers={"X-CSRF-Token": csrf_qa},
    )
    assert r_qa2.status_code == 200

    r_done = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "DONE", "version": 8},
        headers={"X-CSRF-Token": csrf_qa},
    )
    assert r_done.status_code == 200, r_done.text
    t_done = r_done.json()
    assert t_done["status_key"] == "DONE"
    assert t_done["completed_at"] is not None
    assert t_done["resolution"] == "COMPLETED"
    assert t_done["started_at"] == first_started_at

    # Reopen DONE -> IN_PROGRESS requires min 5 char reason, clears completed_at, writes ticket.reopened audit
    r_reopen_bad = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "IN_PROGRESS", "version": 9},
        headers={"X-CSRF-Token": csrf_qa},
    )
    assert r_reopen_bad.status_code == 422
    assert r_reopen_bad.json()["error_code"] == "REASON_REQUIRED"

    r_reopen = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "IN_PROGRESS", "version": 9, "reason": "Regression spotted during smoke test"},
        headers={"X-CSRF-Token": csrf_qa},
    )
    assert r_reopen.status_code == 200
    t_reopen = r_reopen.json()
    assert t_reopen["status_key"] == "IN_PROGRESS"
    assert t_reopen["completed_at"] is None
    assert t_reopen["resolution"] is None
    assert t_reopen["started_at"] == first_started_at

    # Verify immutable audit trail includes ticket.transitioned and ticket.reopened
    async def _check_audit() -> list[str]:
        async with get_session_factory()() as s:
            rows = (
                await s.scalars(
                    select(AuditEvent.action)
                    .where(AuditEvent.resource_id == t["id"])
                    .order_by(AuditEvent.created_at.asc())
                )
            ).all()
            return list(rows)

    actions = run_async(_check_audit())
    assert "ticket.transitioned" in actions
    assert "ticket.reopened" in actions


def test_api_subtask_override_cancel_concurrency_and_isolation(client: TestClient) -> None:
    env = _seed_fsm_workspace()
    kanban_key = env["kanban_key"]
    ops_key = env["ops_key"]

    csrf_lead = _login(client, env["email_lead"], env["pw"])

    # Create parent + unfinished subtask in Kanban (qa_gate_enabled=False)
    parent = client.post(
        f"/api/v1/projects/{kanban_key}/tickets",
        json={"title": "Parent story"},
        headers={"X-CSRF-Token": csrf_lead},
    ).json()
    pkey = parent["key"]

    sub = client.post(
        f"/api/v1/tickets/{pkey}/subtasks",
        json={"title": "Unfinished child"},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert sub.status_code == 201

    # Move parent to IN_PROGRESS
    r_ip = client.post(
        f"/api/v1/tickets/{pkey}/transition",
        json={"to_status": "IN_PROGRESS", "version": 1},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_ip.status_code == 200

    # Stale version returns 409 Conflict with latest_server_state
    r_stale = client.post(
        f"/api/v1/tickets/{pkey}/transition",
        json={"to_status": "TODO", "version": 1},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_stale.status_code == 409
    assert r_stale.json()["error_code"] == "VERSION_CONFLICT"
    assert r_stale.json()["latest_server_state"]["version"] == 2
    assert r_stale.json()["latest_server_state"]["status_key"] == "IN_PROGRESS"

    # Missing version returns 400 VERSION_REQUIRED
    r_nov = client.post(
        f"/api/v1/tickets/{pkey}/transition",
        json={"to_status": "TODO"},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_nov.status_code == 400
    assert r_nov.json()["error_code"] == "VERSION_REQUIRED"

    # IN_PROGRESS -> DONE blocked by unfinished subtask unless lead overrides
    r_blocked_sub = client.post(
        f"/api/v1/tickets/{pkey}/transition",
        json={"to_status": "DONE", "version": 2},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_blocked_sub.status_code == 422
    assert r_blocked_sub.json()["error_code"] == "UNFINISHED_SUBTASKS"
    assert r_blocked_sub.json()["unfinished_subtask_count"] == 1

    # Contributor cannot bypass unfinished subtasks via IN_PROGRESS -> IN_REVIEW -> DONE
    csrf_dev = _login(client, env["email_contrib"], env["pw"])
    r_dev_override = client.post(
        f"/api/v1/tickets/{pkey}/transition",
        json={"to_status": "DONE", "version": 2, "override_unfinished_subtasks": True},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_dev_override.status_code == 403

    r_to_rev = client.post(
        f"/api/v1/tickets/{pkey}/transition",
        json={"to_status": "IN_REVIEW", "version": 2},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_to_rev.status_code == 200
    r_bypass_done = client.post(
        f"/api/v1/tickets/{pkey}/transition",
        json={"to_status": "DONE", "version": 3},
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_bypass_done.status_code == 422
    assert r_bypass_done.json()["error_code"] == "UNFINISHED_SUBTASKS"

    # Lead CAN override unfinished subtasks and gets a warning
    csrf_lead = _login(client, env["email_lead"], env["pw"])
    r_lead_override = client.post(
        f"/api/v1/tickets/{pkey}/transition",
        json={"to_status": "DONE", "version": 3, "override_unfinished_subtasks": True},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_lead_override.status_code == 200, r_lead_override.text
    assert r_lead_override.json()["status_key"] == "DONE"
    assert len(r_lead_override.json()["warnings"]) == 1

    # Verify audit event does NOT log spoofed fast_close / override flags on ordinary transitions
    csrf_dev = _login(client, env["email_contrib"], env["pw"])
    t_spoof = client.post(
        f"/api/v1/projects/{kanban_key}/tickets",
        json={"title": "Audit spoof check"},
        headers={"X-CSRF-Token": csrf_dev},
    ).json()
    r_spoof = client.post(
        f"/api/v1/tickets/{t_spoof['key']}/transition",
        json={
            "to_status": "TODO",
            "version": 1,
            "fast_close": True,
            "override_unfinished_subtasks": True,
        },
        headers={"X-CSRF-Token": csrf_dev},
    )
    assert r_spoof.status_code == 200

    async def _get_latest_audit(resource_id: str) -> dict[str, object]:
        async with get_session_factory()() as s:
            ev = await s.scalar(
                select(AuditEvent)
                .where(AuditEvent.resource_id == resource_id, AuditEvent.action == "ticket.transitioned")
                .order_by(AuditEvent.created_at.desc())
                .limit(1)
            )
            assert ev is not None and ev.after_json is not None
            return dict(ev.after_json)

    spoof_after = run_async(_get_latest_audit(t_spoof["id"]))
    assert "fast_close" not in spoof_after
    assert "override_unfinished_subtasks" not in spoof_after

    # Cancel requires resolution; reopen cancelled requires lead + reason
    csrf_lead = _login(client, env["email_lead"], env["pw"])
    t_cancel = client.post(
        f"/api/v1/projects/{kanban_key}/tickets",
        json={"title": "Duplicate ticket"},
        headers={"X-CSRF-Token": csrf_lead},
    ).json()
    r_no_res = client.post(
        f"/api/v1/tickets/{t_cancel['key']}/transition",
        json={"to_status": "CANCELLED", "version": 1},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_no_res.status_code == 422
    assert r_no_res.json()["error_code"] == "RESOLUTION_REQUIRED"

    r_ok_cancel = client.post(
        f"/api/v1/tickets/{t_cancel['key']}/transition",
        json={"to_status": "CANCELLED", "version": 1, "resolution": "DUPLICATE"},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_ok_cancel.status_code == 200
    assert r_ok_cancel.json()["resolution"] == "DUPLICATE"

    r_reopen_c = client.post(
        f"/api/v1/tickets/{t_cancel['key']}/transition",
        json={"to_status": "TODO", "version": 2, "reason": "Actually distinct root cause"},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_reopen_c.status_code == 200
    assert r_reopen_c.json()["status_key"] == "TODO"
    assert r_reopen_c.json()["resolution"] is None

    # Viewer gets 403 on transition
    csrf_view = _login(client, env["email_viewer"], env["pw"])
    r_view = client.post(
        f"/api/v1/tickets/{t_cancel['key']}/transition",
        json={"to_status": "IN_PROGRESS", "version": 3},
        headers={"X-CSRF-Token": csrf_view},
    )
    assert r_view.status_code == 403

    # Outsider gets 404 (zero cross-project leak)
    csrf_out = _login(client, env["email_outsider"], env["pw"])
    r_out = client.post(
        f"/api/v1/tickets/{t_cancel['key']}/transition",
        json={"to_status": "IN_PROGRESS", "version": 3},
        headers={"X-CSRF-Token": csrf_out},
    )
    assert r_out.status_code == 404
    r_out_opts = client.get(f"/api/v1/tickets/{t_cancel['key']}/transitions")
    assert r_out_opts.status_code == 404

    # Ops project: IN_REVIEW not enabled (422), archived project returns 409
    csrf_lead = _login(client, env["email_lead"], env["pw"])
    ops_t = client.post(
        f"/api/v1/projects/{ops_key}/tickets",
        json={"title": "Rotate TLS cert"},
        headers={"X-CSRF-Token": csrf_lead},
    ).json()
    assert (
        client.post(
            f"/api/v1/tickets/{ops_t['key']}/transition",
            json={"to_status": "IN_PROGRESS", "version": 1},
            headers={"X-CSRF-Token": csrf_lead},
        ).status_code
        == 200
    )
    r_ops_rev = client.post(
        f"/api/v1/tickets/{ops_t['key']}/transition",
        json={"to_status": "IN_REVIEW", "version": 2},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_ops_rev.status_code == 422
    assert r_ops_rev.json()["error_code"] == "STATUS_NOT_IN_WORKFLOW"

    # Archive ops project -> transitions return 409 PROJECT_ARCHIVED
    async def _archive_ops() -> None:
        from aegispm.projects.models import Project

        async with get_session_factory()() as s:
            proj = await s.scalar(select(Project).where(Project.key == ops_key))
            assert proj is not None
            await archive_project(
                s,
                project=proj,
                actor_id=uuid.UUID(env["id_padmin"]),
                actor_ip="127.0.0.1",
                request_id=None,
            )

    run_async(_archive_ops())
    r_arch = client.post(
        f"/api/v1/tickets/{ops_t['key']}/transition",
        json={"to_status": "DONE", "version": 2},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_arch.status_code == 409
    assert r_arch.json()["error_code"] == "PROJECT_ARCHIVED"


def test_api_fast_close_and_atomic_update_race_conflict(client: TestClient) -> None:
    env = _seed_fsm_workspace()
    kanban_key = env["kanban_key"]
    csrf_lead = _login(client, env["email_lead"], env["pw"])

    t = client.post(
        f"/api/v1/projects/{kanban_key}/tickets",
        json={"title": "Already completed offline"},
        headers={"X-CSRF-Token": csrf_lead},
    ).json()
    tkey = t["key"]

    # Lead fast-close without reason rejected (422)
    r_no_reason = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={"to_status": "DONE", "version": 1, "fast_close": True},
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_no_reason.status_code == 422
    assert r_no_reason.json()["error_code"] == "REASON_REQUIRED"

    # Lead fast-close with reason succeeds
    r_fc = client.post(
        f"/api/v1/tickets/{tkey}/transition",
        json={
            "to_status": "DONE",
            "version": 1,
            "fast_close": True,
            "reason": "Resolved via emergency hotfix PR #412",
        },
        headers={"X-CSRF-Token": csrf_lead},
    )
    assert r_fc.status_code == 200, r_fc.text
    assert r_fc.json()["status_key"] == "DONE"
    assert r_fc.json()["completed_at"] is not None
    assert r_fc.json()["resolution"] == "COMPLETED"

    # Direct service-level race test (PITFALL-001): simulate concurrent version bump between read and UPDATE
    async def _simulate_race() -> None:
        from aegispm.projects.models import Project
        from aegispm.rbac.schemas import Actor
        from aegispm.tickets.schemas import TicketTransitionRequest
        from aegispm.tickets.service import transition_ticket

        async with get_session_factory()() as s1, get_session_factory()() as s2:
            ticket_s1 = await s1.scalar(select(Ticket).where(Ticket.key == tkey))
            proj_s1 = await s1.scalar(select(Project).where(Project.key == kanban_key))
            assert ticket_s1 is not None and proj_s1 is not None
            assert ticket_s1.version == 2

            # Concurrent session s2 bumps version to 3 before s1 executes UPDATE
            await s2.execute(
                update(Ticket).where(Ticket.id == ticket_s1.id).values(version=3, title="Concurrent title")
            )
            await s2.commit()

            actor = Actor(
                user_id=uuid.UUID(env["id_lead"]),
                org_id=proj_s1.org_id,
                email=env["email_lead"],
                display_name="FSM lead",
                global_role="ORG_MEMBER",
                auth_method="session",
            )
            with pytest.raises(AegisError) as exc:
                await transition_ticket(
                    s1,
                    ticket=ticket_s1,
                    project=proj_s1,
                    role="PROJECT_LEAD",
                    actor=actor,
                    payload=TicketTransitionRequest(
                        to_status="IN_PROGRESS",
                        version=2,
                        reason="Reopening after concurrent edit",
                    ),
                    if_match=None,
                )
            assert exc.value.status == 409
            assert exc.value.error_code == "VERSION_CONFLICT"
            assert exc.value.extra is not None
            assert exc.value.extra["latest_server_state"]["version"] == 3
            assert exc.value.extra["latest_server_state"]["title"] == "Concurrent title"

    run_async(_simulate_race())
