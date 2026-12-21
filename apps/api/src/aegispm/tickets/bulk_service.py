"""Bulk ticket mutation service with per-ticket RBAC, FSM guards, and partial-failure reporting."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.notifications.channels import DomainNotificationEvent
from aegispm.notifications.outbox_service import enqueue_event
from aegispm.notifications.service import notify_ticket_event
from aegispm.projects.events import emit_project_event
from aegispm.projects.models import Project
from aegispm.projects.service import to_project_context
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor, ProjectContext
from aegispm.shared.errors import AegisError
from aegispm.sprints.models import Sprint
from aegispm.tickets._helpers import _ensure_watcher, _serialize_audit_value
from aegispm.tickets._sprint_sync import record_ticket_sprint_scope_change, validate_target_sprint
from aegispm.tickets._validators import (
    _check_contributor_assignee_change,
    _validate_assignee,
    _validate_labels,
)
from aegispm.tickets.fsm import ProjectFSMContext, TransitionCommand, evaluate_transition
from aegispm.tickets.hydration_service import hydrate_tickets
from aegispm.tickets.models import Ticket, TicketLabel
from aegispm.tickets.schemas import (
    BulkTicketFailure,
    TicketBulkMutateRequest,
    TicketBulkMutateResponse,
)
from aegispm.tickets.transition_service import _build_fsm_state
from aegispm.workflows.service import get_workflow_statuses

_MUTATION_FIELDS = frozenset({"status_key", "assignee_id", "sprint_id", "priority", "label_ids"})
_MUTABLE_SPRINT_STATUSES = frozenset({"PLANNED", "ACTIVE"})


async def _apply_bulk_labels(
    session: AsyncSession,
    *,
    ticket_id: uuid.UUID,
    label_ids: list[uuid.UUID],
    mode: str,
) -> tuple[list[str], list[str]]:
    current = list(
        (await session.scalars(select(TicketLabel.label_id).where(TicketLabel.ticket_id == ticket_id))).all()
    )
    old_sorted = sorted(str(lid) for lid in current)
    current_set = set(current)
    target_set = set(label_ids)

    if mode == "replace":
        next_ids = list(dict.fromkeys(label_ids))
    elif mode == "add":
        next_ids = list(dict.fromkeys([*current, *label_ids]))
    else:
        next_ids = [lid for lid in current if lid not in target_set]

    next_set = set(next_ids)
    if next_set != current_set:
        await session.execute(delete(TicketLabel).where(TicketLabel.ticket_id == ticket_id))
        for lid in next_ids:
            session.add(TicketLabel(ticket_id=ticket_id, label_id=lid))
    return old_sorted, sorted(str(lid) for lid in next_ids)


async def _mutate_single_ticket(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    project_ctx: ProjectContext,
    proj_fsm_ctx: ProjectFSMContext,
    role: str | None,
    actor: Actor,
    payload: TicketBulkMutateRequest,
    fields_set: set[str],
    target_sprint: Sprint | None,
    old_sprints: dict[uuid.UUID, Sprint],
    valid_label_ids: list[uuid.UUID] | None,
    now: datetime,
    actor_ip: str | None,
    request_id: str | None,
) -> None:
    """Validate and apply bulk mutations to one ticket; raises AegisError without mutating on failure."""
    # Phase A: Validate all per-ticket RBAC, FSM, and sprint invariants before any writes.
    transition_result = None
    target_status = payload.status_key.strip().upper() if payload.status_key is not None else None
    if "status_key" in fields_set and target_status is not None and target_status != ticket.status_key:
        authorize_project(actor, "ticket:transition_work", project_ctx, role)
        unfinished_subtasks = 0
        if target_status == "DONE":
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
        cmd = TransitionCommand(
            to_status=target_status,
            actor_id=actor.user_id,
            actor_role=role,
            blocker_reason=payload.blocker_reason,
            resolution=payload.resolution,
            reason=payload.reason,
            fast_close=payload.fast_close,
            override_unfinished_subtasks=payload.override_unfinished_subtasks,
            unfinished_subtask_count=unfinished_subtasks,
        )
        transition_result = evaluate_transition(_build_fsm_state(ticket), cmd, proj_fsm_ctx, now=now)

    if "assignee_id" in fields_set and payload.assignee_id != ticket.assignee_id:
        _check_contributor_assignee_change(
            role=role,
            actor_id=actor.user_id,
            current_assignee_id=ticket.assignee_id,
            new_assignee_id=payload.assignee_id,
        )

    sprint_changed = "sprint_id" in fields_set and payload.sprint_id != ticket.sprint_id
    old_sprint = old_sprints.get(ticket.sprint_id) if ticket.sprint_id is not None else None
    if sprint_changed and old_sprint is not None and old_sprint.status not in _MUTABLE_SPRINT_STATUSES:
        raise AegisError(
            status=409,
            title="Invalid sprint state",
            detail="Tickets cannot be moved out of COMPLETED or ARCHIVED sprints.",
            error_code="INVALID_SPRINT_TRANSITION",
        )

    # Phase B: Apply mutations inside an isolated savepoint.
    ticket_id = ticket.id
    ticket_key = ticket.key
    ticket_title = ticket.title
    prev_assignee_id = ticket.assignee_id
    prev_status = ticket.status_key

    before_diff: dict[str, Any] = {}
    after_diff: dict[str, Any] = {}

    def _apply_field(name: str, new_val: Any) -> None:
        old_val = getattr(ticket, name)
        if old_val != new_val:
            before_diff[name] = _serialize_audit_value(old_val)
            after_diff[name] = _serialize_audit_value(new_val)
        setattr(ticket, name, new_val)

    async with session.begin_nested():
        if transition_result is not None:
            nxt = transition_result.next_state
            _apply_field("status_key", nxt.status_key)
            _apply_field("blocker_reason", nxt.blocker_reason)
            _apply_field("resolution", nxt.resolution)
            _apply_field("started_at", nxt.started_at)
            _apply_field("completed_at", nxt.completed_at)
            _apply_field("blocked_since", nxt.blocked_since)
            _apply_field("blocked_duration_sec", nxt.blocked_duration_sec)
            if "assignee_id" not in fields_set and nxt.assignee_id != ticket.assignee_id:
                _apply_field("assignee_id", nxt.assignee_id)
                if nxt.assignee_id is not None:
                    await _ensure_watcher(session, ticket_id, nxt.assignee_id)
            after_diff["transition_action"] = transition_result.audit_action

        if "assignee_id" in fields_set:
            _apply_field("assignee_id", payload.assignee_id)
            if payload.assignee_id is not None:
                await _ensure_watcher(session, ticket_id, payload.assignee_id)
                if payload.assignee_id != prev_assignee_id:
                    await notify_ticket_event(
                        session,
                        project_id=project.id,
                        ticket_id=ticket_id,
                        actor_id=actor.user_id,
                        event_type="assigned",
                        recipient_ids=[payload.assignee_id],
                        title=f"Assigned to {ticket_key}",
                        body=f"{actor.display_name} assigned you to {ticket_key}: {ticket_title}",
                    )

        if "priority" in fields_set and payload.priority is not None:
            _apply_field("priority", payload.priority)

        if transition_result is not None and ticket.status_key != prev_status:
            if ticket.status_key == "BLOCKED" and prev_status != "BLOCKED":
                await enqueue_event(
                    session,
                    DomainNotificationEvent(
                        org_id=project.org_id,
                        project_id=project.id,
                        project_key=project.key,
                        event_type="ticket.blocked",
                        actor_id=actor.user_id,
                        actor_name=actor.display_name,
                        ticket_id=ticket_id,
                        ticket_key=ticket_key,
                        ticket_title=ticket_title,
                        priority=ticket.priority,
                        status_key=ticket.status_key,
                        from_status_key=prev_status,
                        blocker_reason=ticket.blocker_reason,
                        assignee_id=ticket.assignee_id,
                    ),
                )
            elif prev_status == "BLOCKED":
                await enqueue_event(
                    session,
                    DomainNotificationEvent(
                        org_id=project.org_id,
                        project_id=project.id,
                        project_key=project.key,
                        event_type="ticket.unblocked",
                        actor_id=actor.user_id,
                        actor_name=actor.display_name,
                        ticket_id=ticket_id,
                        ticket_key=ticket_key,
                        ticket_title=ticket_title,
                        priority=ticket.priority,
                        status_key=ticket.status_key,
                        from_status_key=prev_status,
                        assignee_id=ticket.assignee_id,
                    ),
                )
            await enqueue_event(
                session,
                DomainNotificationEvent(
                    org_id=project.org_id,
                    project_id=project.id,
                    project_key=project.key,
                    event_type="ticket.status_changed",
                    actor_id=actor.user_id,
                    actor_name=actor.display_name,
                    ticket_id=ticket_id,
                    ticket_key=ticket_key,
                    ticket_title=ticket_title,
                    priority=ticket.priority,
                    status_key=ticket.status_key,
                    from_status_key=prev_status,
                    assignee_id=ticket.assignee_id,
                ),
            )
        if (
            "assignee_id" in fields_set
            and payload.assignee_id is not None
            and payload.assignee_id != prev_assignee_id
            and payload.assignee_id != actor.user_id
        ):
            await enqueue_event(
                session,
                DomainNotificationEvent(
                    org_id=project.org_id,
                    project_id=project.id,
                    project_key=project.key,
                    event_type="ticket.assigned",
                    actor_id=actor.user_id,
                    actor_name=actor.display_name,
                    ticket_id=ticket_id,
                    ticket_key=ticket_key,
                    ticket_title=ticket_title,
                    priority=ticket.priority,
                    assignee_id=payload.assignee_id,
                ),
            )

        if sprint_changed:
            _apply_field("sprint_id", payload.sprint_id)
            record_ticket_sprint_scope_change(
                session,
                ticket=ticket,
                old_sprint=old_sprint,
                new_sprint=target_sprint,
                actor_id=actor.user_id,
            )

        if valid_label_ids is not None:
            old_labels, new_labels = await _apply_bulk_labels(
                session,
                ticket_id=ticket_id,
                label_ids=valid_label_ids,
                mode=payload.label_mode,
            )
            if old_labels != new_labels:
                before_diff["label_ids"] = old_labels
                after_diff["label_ids"] = new_labels

        ticket.version += 1
        ticket.updated_at = now

        await record_audit_event(
            session,
            org_id=project.org_id,
            project_id=project.id,
            actor_id=actor.user_id,
            actor_ip=actor_ip,
            request_id=request_id,
            action="ticket.bulk_updated",
            resource_type="ticket",
            resource_id=str(ticket_id),
            before_json=before_diff or None,
            after_json=after_diff or {"version": ticket.version},
        )
        await session.flush()


async def bulk_mutate_tickets(
    session: AsyncSession,
    *,
    project: Project,
    role: str | None,
    actor: Actor,
    payload: TicketBulkMutateRequest,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> TicketBulkMutateResponse:
    """Apply bulk mutations with per-ticket RBAC/FSM guards and partial-failure reporting (REQ-052)."""
    fields_set = payload.model_fields_set
    if not (fields_set & _MUTATION_FIELDS):
        raise AegisError(
            status=422,
            title="Empty bulk mutation",
            detail=(
                "Provide at least one mutation field "
                "(status_key, assignee_id, sprint_id, priority, or label_ids)."
            ),
            error_code="EMPTY_BULK_MUTATION",
        )
    for non_null_field in ("status_key", "priority", "label_ids"):
        if non_null_field in fields_set and getattr(payload, non_null_field) is None:
            raise AegisError(
                status=422,
                title="Invalid field value",
                detail=f"Field '{non_null_field}' cannot be null.",
                error_code="INVALID_FIELD_VALUE",
            )

    normalized_keys = list(dict.fromkeys(k.strip().upper() for k in payload.ticket_keys if k.strip()))
    if not normalized_keys:
        raise AegisError(
            status=422,
            title="Invalid ticket keys",
            detail="Provide at least one non-empty ticket key.",
            error_code="INVALID_FIELD_VALUE",
        )

    if "assignee_id" in fields_set and payload.assignee_id is not None:
        await _validate_assignee(
            session,
            org_id=project.org_id,
            project_id=project.id,
            assignee_id=payload.assignee_id,
        )
    target_sprint: Sprint | None = None
    if "sprint_id" in fields_set and payload.sprint_id is not None:
        target_sprint = await validate_target_sprint(
            session,
            project_id=project.id,
            sprint_id=payload.sprint_id,
        )
    valid_label_ids: list[uuid.UUID] | None = None
    if "label_ids" in fields_set and payload.label_ids is not None:
        valid_label_ids = await _validate_labels(
            session,
            project_id=project.id,
            label_ids=payload.label_ids,
        )

    statuses = await get_workflow_statuses(session, project.id)
    proj_fsm_ctx = ProjectFSMContext(
        project_status=project.status,
        template_type=project.template_type,
        qa_gate_enabled=project.qa_gate_enabled,
        enabled_statuses=frozenset(s.status_key for s in statuses),
    )
    project_ctx = to_project_context(project)

    loaded_tickets = list(
        (
            await session.scalars(
                select(Ticket).where(
                    Ticket.project_id == project.id,
                    Ticket.key.in_(normalized_keys),
                    Ticket.deleted_at.is_(None),
                )
            )
        ).all()
    )
    tickets_by_key = {t.key: t for t in loaded_tickets}

    old_sprint_ids = {t.sprint_id for t in loaded_tickets if t.sprint_id is not None}
    old_sprints: dict[uuid.UUID, Sprint] = {}
    if old_sprint_ids:
        sprint_rows = (
            await session.scalars(
                select(Sprint).where(Sprint.project_id == project.id, Sprint.id.in_(old_sprint_ids))
            )
        ).all()
        old_sprints = {s.id: s for s in sprint_rows}

    now = datetime.now(UTC)
    succeeded_ids: list[uuid.UUID] = []
    succeeded_keys: list[str] = []
    failures: list[BulkTicketFailure] = []

    for key in normalized_keys:
        ticket = tickets_by_key.get(key)
        if ticket is None:
            failures.append(
                BulkTicketFailure(
                    ticket_key=key,
                    code="TICKET_NOT_FOUND",
                    reason="Ticket does not exist in this project or is deleted.",
                    status=404,
                )
            )
            continue

        ticket_id = ticket.id
        try:
            await _mutate_single_ticket(
                session,
                ticket=ticket,
                project=project,
                project_ctx=project_ctx,
                proj_fsm_ctx=proj_fsm_ctx,
                role=role,
                actor=actor,
                payload=payload,
                fields_set=fields_set,
                target_sprint=target_sprint,
                old_sprints=old_sprints,
                valid_label_ids=valid_label_ids,
                now=now,
                actor_ip=actor_ip,
                request_id=request_id,
            )
            succeeded_ids.append(ticket_id)
            succeeded_keys.append(key)
        except AegisError as exc:
            failures.append(
                BulkTicketFailure(
                    ticket_key=key,
                    code=exc.error_code,
                    reason=exc.detail,
                    status=exc.status,
                )
            )

    hydrated_succeeded = []
    if succeeded_ids:
        await emit_project_event(
            session,
            project_id=project.id,
            event="ticket.changed",
            action="bulk_mutated",
            project_key=project.key,
            ticket_keys=succeeded_keys,
            actor_id=actor.user_id,
        )
        await session.commit()
        refreshed_rows = list(
            (
                await session.scalars(
                    select(Ticket)
                    .where(Ticket.id.in_(succeeded_ids))
                    .execution_options(populate_existing=True)
                )
            ).all()
        )
        by_id = {t.id: t for t in refreshed_rows}
        ordered = [by_id[tid] for tid in succeeded_ids if tid in by_id]
        hydrated_succeeded = await hydrate_tickets(
            session,
            tickets=ordered,
            project_key=project.key,
            actor_id=actor.user_id,
        )

    return TicketBulkMutateResponse(
        succeeded=hydrated_succeeded,
        succeeded_keys=[t.key for t in hydrated_succeeded],
        failures=failures,
        total_requested=len(normalized_keys),
        succeeded_count=len(hydrated_succeeded),
        failed_count=len(failures),
    )
