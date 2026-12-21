"""Ticket workflow FSM transition services (REQ-038, REQ-039, REQ-043)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.notifications.channels import DomainNotificationEvent
from aegispm.notifications.outbox_service import enqueue_event
from aegispm.notifications.service import notify_ticket_event
from aegispm.projects.events import emit_project_event
from aegispm.projects.models import Project
from aegispm.rbac.schemas import Actor
from aegispm.shared.idempotency import resolve_expected_version
from aegispm.tickets._helpers import _ensure_watcher, _serialize_audit_value
from aegispm.tickets.fsm import (
    ProjectFSMContext,
    TicketFSMState,
    TransitionCommand,
    evaluate_transition,
    list_allowed_transitions,
)
from aegispm.tickets.hydration_service import (
    _raise_version_conflict,
    _rollback_and_raise_version_conflict,
    hydrate_ticket_detail,
)
from aegispm.tickets.models import Ticket, TicketWatcher
from aegispm.tickets.schemas import (
    AllowedTransitionRead,
    AllowedTransitionsResponse,
    TicketTransitionRequest,
    TicketTransitionResponse,
)
from aegispm.workflows.service import get_workflow_statuses


def _build_fsm_state(ticket: Ticket) -> TicketFSMState:
    return TicketFSMState(
        status_key=ticket.status_key,
        assignee_id=ticket.assignee_id,
        reporter_id=ticket.reporter_id,
        blocker_reason=ticket.blocker_reason,
        resolution=ticket.resolution,
        started_at=ticket.started_at,
        completed_at=ticket.completed_at,
        blocked_since=ticket.blocked_since,
        blocked_duration_sec=ticket.blocked_duration_sec,
        deleted=ticket.deleted_at is not None,
    )


async def get_ticket_allowed_transitions(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    role: str | None,
    actor: Actor,
) -> AllowedTransitionsResponse:
    """Return all currently valid lifecycle transitions for a ticket and actor."""
    statuses = await get_workflow_statuses(session, project.id)
    proj_ctx = ProjectFSMContext(
        project_status=project.status,
        template_type=project.template_type,
        qa_gate_enabled=project.qa_gate_enabled,
        enabled_statuses=frozenset(s.status_key for s in statuses),
    )
    options = list_allowed_transitions(
        _build_fsm_state(ticket),
        actor_id=actor.user_id,
        actor_role=role,
        project=proj_ctx,
    )
    return AllowedTransitionsResponse(
        current_status=ticket.status_key,
        transitions=[
            AllowedTransitionRead(
                to_status=opt.to_status,
                requires_blocker_reason=opt.requires_blocker_reason,
                requires_resolution=opt.requires_resolution,
                requires_reason=opt.requires_reason,
                requires_fast_close=opt.requires_fast_close,
            )
            for opt in options
        ],
    )


async def transition_ticket(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    role: str | None,
    actor: Actor,
    payload: TicketTransitionRequest,
    if_match: str | None,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> TicketTransitionResponse:
    """Execute a validated ticket transition with optimistic concurrency (REQ-038, REQ-039, REQ-043)."""
    expected_version = resolve_expected_version(if_match, payload.version)

    if ticket.version != expected_version:
        await _raise_version_conflict(
            session,
            ticket=ticket,
            project_key=project.key,
            actor_id=actor.user_id,
        )

    statuses = await get_workflow_statuses(session, project.id)
    unfinished_subtasks = 0
    if payload.to_status.strip().upper() == "DONE":
        unfinished_raw = await session.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(
                Ticket.parent_ticket_id == ticket.id,
                Ticket.deleted_at.is_(None),
                Ticket.status_key.notin_(["DONE", "CANCELLED"]),
            )
        )
        unfinished_subtasks = int(unfinished_raw or 0)

    proj_ctx = ProjectFSMContext(
        project_status=project.status,
        template_type=project.template_type,
        qa_gate_enabled=project.qa_gate_enabled,
        enabled_statuses=frozenset(s.status_key for s in statuses),
    )
    cmd = TransitionCommand(
        to_status=payload.to_status,
        actor_id=actor.user_id,
        actor_role=role,
        blocker_reason=payload.blocker_reason,
        resolution=payload.resolution,
        reason=payload.reason,
        fast_close=payload.fast_close,
        override_unfinished_subtasks=payload.override_unfinished_subtasks,
        unfinished_subtask_count=unfinished_subtasks,
    )

    now = datetime.now(UTC)
    result = evaluate_transition(_build_fsm_state(ticket), cmd, proj_ctx, now=now)
    nxt = result.next_state

    before_snapshot = {
        "status_key": ticket.status_key,
        "assignee_id": _serialize_audit_value(ticket.assignee_id),
        "blocker_reason": ticket.blocker_reason,
        "resolution": ticket.resolution,
        "started_at": _serialize_audit_value(ticket.started_at),
        "completed_at": _serialize_audit_value(ticket.completed_at),
        "blocked_since": _serialize_audit_value(ticket.blocked_since),
        "blocked_duration_sec": ticket.blocked_duration_sec,
    }

    ticket_id = ticket.id
    ticket_key = ticket.key
    ticket_title = ticket.title
    ticket_priority = ticket.priority
    prev_status = ticket.status_key
    project_id = project.id
    project_org_id = project.org_id
    project_key = project.key

    updated_id = await session.scalar(
        update(Ticket)
        .where(
            Ticket.id == ticket_id,
            Ticket.version == expected_version,
            Ticket.deleted_at.is_(None),
        )
        .values(
            status_key=nxt.status_key,
            assignee_id=nxt.assignee_id,
            blocker_reason=nxt.blocker_reason,
            resolution=nxt.resolution,
            started_at=nxt.started_at,
            completed_at=nxt.completed_at,
            blocked_since=nxt.blocked_since,
            blocked_duration_sec=nxt.blocked_duration_sec,
            version=Ticket.version + 1,
            updated_at=now,
        )
        .returning(Ticket.id)
    )
    if updated_id is None:
        await _rollback_and_raise_version_conflict(
            session,
            ticket_id=ticket_id,
            project_key=project_key,
            actor_id=actor.user_id,
        )

    if result.auto_assigned and nxt.assignee_id is not None:
        await _ensure_watcher(session, ticket_id, nxt.assignee_id)

    after_snapshot: dict[str, Any] = {
        "status_key": nxt.status_key,
        "assignee_id": _serialize_audit_value(nxt.assignee_id),
        "blocker_reason": nxt.blocker_reason,
        "resolution": nxt.resolution,
        "started_at": _serialize_audit_value(nxt.started_at),
        "completed_at": _serialize_audit_value(nxt.completed_at),
        "blocked_since": _serialize_audit_value(nxt.blocked_since),
        "blocked_duration_sec": nxt.blocked_duration_sec,
    }
    if result.reason is not None:
        after_snapshot["reason"] = result.reason
    if result.used_fast_close:
        after_snapshot["fast_close"] = True
    if result.used_subtask_override:
        after_snapshot["override_unfinished_subtasks"] = True
    if result.blocked_delta_sec > 0:
        after_snapshot["blocked_delta_sec"] = result.blocked_delta_sec
    if result.warnings:
        after_snapshot["warnings"] = list(result.warnings)

    await record_audit_event(
        session,
        org_id=project_org_id,
        project_id=project_id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action=result.audit_action,
        resource_type="ticket",
        resource_id=str(ticket_id),
        before_json=before_snapshot,
        after_json=after_snapshot,
    )
    watcher_ids = list(
        (
            await session.scalars(select(TicketWatcher.user_id).where(TicketWatcher.ticket_id == ticket_id))
        ).all()
    )
    if watcher_ids:
        await notify_ticket_event(
            session,
            project_id=project_id,
            ticket_id=ticket_id,
            actor_id=actor.user_id,
            event_type="watched_update",
            recipient_ids=watcher_ids,
            title=f"{ticket_key} moved to {nxt.status_key}",
            body=f"{actor.display_name} moved {ticket_key} to {nxt.status_key}",
        )
    if nxt.status_key == "BLOCKED" and prev_status != "BLOCKED":
        await enqueue_event(
            session,
            DomainNotificationEvent(
                org_id=project_org_id,
                project_id=project_id,
                project_key=project_key,
                event_type="ticket.blocked",
                actor_id=actor.user_id,
                actor_name=actor.display_name,
                ticket_id=ticket_id,
                ticket_key=ticket_key,
                ticket_title=ticket_title,
                priority=ticket_priority,
                status_key=nxt.status_key,
                from_status_key=prev_status,
                blocker_reason=nxt.blocker_reason,
                assignee_id=nxt.assignee_id,
            ),
        )
    elif prev_status == "BLOCKED" and nxt.status_key != "BLOCKED":
        await enqueue_event(
            session,
            DomainNotificationEvent(
                org_id=project_org_id,
                project_id=project_id,
                project_key=project_key,
                event_type="ticket.unblocked",
                actor_id=actor.user_id,
                actor_name=actor.display_name,
                ticket_id=ticket_id,
                ticket_key=ticket_key,
                ticket_title=ticket_title,
                priority=ticket_priority,
                status_key=nxt.status_key,
                from_status_key=prev_status,
                assignee_id=nxt.assignee_id,
            ),
        )
    if nxt.status_key != prev_status:
        await enqueue_event(
            session,
            DomainNotificationEvent(
                org_id=project_org_id,
                project_id=project_id,
                project_key=project_key,
                event_type="ticket.status_changed",
                actor_id=actor.user_id,
                actor_name=actor.display_name,
                ticket_id=ticket_id,
                ticket_key=ticket_key,
                ticket_title=ticket_title,
                priority=ticket_priority,
                status_key=nxt.status_key,
                from_status_key=prev_status,
                assignee_id=nxt.assignee_id,
            ),
        )
    await emit_project_event(
        session,
        project_id=project_id,
        event="ticket.changed",
        action="transitioned",
        project_key=project_key,
        ticket_key=ticket_key,
        version=expected_version + 1,
        actor_id=actor.user_id,
    )
    await session.commit()

    refreshed = await session.scalar(
        select(Ticket).where(Ticket.id == ticket_id).execution_options(populate_existing=True)
    )
    assert refreshed is not None
    detail = await hydrate_ticket_detail(
        session,
        ticket=refreshed,
        project_key=project_key,
        actor_id=actor.user_id,
    )
    return TicketTransitionResponse(
        **detail.model_dump(),
        warnings=list(result.warnings),
    )
