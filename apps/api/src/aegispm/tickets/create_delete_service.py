"""Ticket creation and soft-deletion services."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.identity.models import User
from aegispm.notifications.channels import DomainNotificationEvent
from aegispm.notifications.outbox_service import enqueue_event
from aegispm.notifications.service import notify_ticket_event
from aegispm.projects.events import emit_project_event
from aegispm.projects.models import Project
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError
from aegispm.shared.idempotency import resolve_expected_version
from aegispm.tickets._helpers import (
    _ensure_watcher,
    _resolve_anchor_rank,
    _serialize_audit_value,
    allocate_next_ticket_number,
    rebalance_project_ranks,
)
from aegispm.tickets._validators import (
    _validate_assignee,
    _validate_epic,
    _validate_labels,
    _validate_parent_ticket,
    _validate_workflow_type_and_initial_status,
)
from aegispm.tickets.hydration_service import (
    _rollback_and_raise_version_conflict,
    hydrate_ticket_detail,
)
from aegispm.tickets.models import Ticket, TicketLabel
from aegispm.tickets.schemas import TicketCreateRequest, TicketDetailResponse


async def create_ticket(
    session: AsyncSession,
    *,
    project: Project,
    role: str | None,
    actor: Actor,
    payload: TicketCreateRequest,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> TicketDetailResponse:
    """Create a ticket with atomic PROJ-123 key, LexoRank, labels, subtasks, and auto-watch.

    Flushes changes without committing so callers can wrap inside ``execute_idempotent``.
    """
    if (
        role == "CONTRIBUTOR"
        and "assignee_id" in payload.model_fields_set
        and payload.assignee_id not in (None, actor.user_id)
    ):
        raise AegisError(
            status=403,
            title="Assignee change forbidden",
            detail="Contributors may only leave new tickets unassigned or assign them to themselves.",
            error_code="ASSIGNEE_CHANGE_FORBIDDEN",
        )

    status_key = await _validate_workflow_type_and_initial_status(
        session,
        project_id=project.id,
        ticket_type=payload.type,
        requested_status_key=payload.status_key,
    )

    assignee_id = payload.assignee_id
    if "assignee_id" not in payload.model_fields_set and project.default_assignee_id is not None:
        default_active = await session.scalar(
            select(User.id)
            .join(ProjectMembership, ProjectMembership.user_id == User.id)
            .where(
                User.id == project.default_assignee_id,
                User.org_id == project.org_id,
                User.status == "ACTIVE",
                ProjectMembership.project_id == project.id,
            )
        )
        assignee_id = default_active

    if assignee_id is not None:
        await _validate_assignee(
            session,
            org_id=project.org_id,
            project_id=project.id,
            assignee_id=assignee_id,
        )

    if payload.epic_id is not None:
        await _validate_epic(
            session,
            project_id=project.id,
            epic_id=payload.epic_id,
            ticket_type=payload.type,
        )

    if payload.parent_ticket_id is not None:
        await _validate_parent_ticket(
            session,
            project_id=project.id,
            parent_ticket_id=payload.parent_ticket_id,
            ticket_type=payload.type,
        )

    valid_label_ids = await _validate_labels(
        session,
        project_id=project.id,
        label_ids=payload.label_ids,
    )

    rank, needs_rebal = await _resolve_anchor_rank(
        session,
        project_id=project.id,
        before_ticket_key=payload.before_ticket_key,
        after_ticket_key=payload.after_ticket_key,
    )

    # Preserve canonical lock order (lexorank -> project_counters) when rebalancing is needed
    if needs_rebal:
        await session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": f"aegispm:lexorank:{project.id}"},
        )

    ticket_number = await allocate_next_ticket_number(session, project.id)
    ticket_key = f"{project.key}-{ticket_number}"

    ticket = Ticket(
        org_id=project.org_id,
        project_id=project.id,
        ticket_number=ticket_number,
        key=ticket_key,
        type=payload.type,
        title=payload.title,
        description_md=payload.description_md,
        status_key=status_key,
        priority=payload.priority,
        assignee_id=assignee_id,
        reporter_id=actor.user_id,
        epic_id=payload.epic_id,
        parent_ticket_id=payload.parent_ticket_id,
        story_points=payload.story_points,
        due_date=payload.due_date,
        rank=rank,
        version=1,
    )
    session.add(ticket)
    await session.flush()

    for lbl_id in valid_label_ids:
        session.add(TicketLabel(ticket_id=ticket.id, label_id=lbl_id))

    # Reporter and assignee auto-watch (REQ-036)
    await _ensure_watcher(session, ticket.id, actor.user_id)
    if assignee_id is not None and assignee_id != actor.user_id:
        await _ensure_watcher(session, ticket.id, assignee_id)

    if needs_rebal:
        await rebalance_project_ranks(session, project.id)

    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="ticket.created",
        resource_type="ticket",
        resource_id=str(ticket.id),
        after_json={
            "key": ticket.key,
            "type": ticket.type,
            "title": ticket.title,
            "status_key": ticket.status_key,
            "priority": ticket.priority,
            "assignee_id": _serialize_audit_value(ticket.assignee_id),
            "parent_ticket_id": _serialize_audit_value(ticket.parent_ticket_id),
            "epic_id": _serialize_audit_value(ticket.epic_id),
        },
    )
    if assignee_id is not None and assignee_id != actor.user_id:
        await notify_ticket_event(
            session,
            project_id=project.id,
            ticket_id=ticket.id,
            actor_id=actor.user_id,
            event_type="assigned",
            recipient_ids=[assignee_id],
            title=f"Assigned to {ticket.key}",
            body=f"{actor.display_name} assigned you to {ticket.key}: {ticket.title}",
        )
        await enqueue_event(
            session,
            DomainNotificationEvent(
                org_id=project.org_id,
                project_id=project.id,
                project_key=project.key,
                event_type="ticket.assigned",
                actor_id=actor.user_id,
                actor_name=actor.display_name,
                ticket_id=ticket.id,
                ticket_key=ticket.key,
                ticket_title=ticket.title,
                priority=ticket.priority,
                assignee_id=assignee_id,
            ),
        )
    await emit_project_event(
        session,
        project_id=project.id,
        event="ticket.changed",
        action="created",
        project_key=project.key,
        ticket_key=ticket.key,
        version=ticket.version,
        actor_id=actor.user_id,
    )
    await session.flush()
    await session.refresh(ticket)
    return await hydrate_ticket_detail(
        session,
        ticket=ticket,
        project_key=project.key,
        actor_id=actor.user_id,
    )


async def soft_delete_ticket(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    role: str | None,
    actor: Actor,
    if_match: str | None = None,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> None:
    """Soft-delete a ticket (PROJECT_LEAD / PROJECT_ADMIN only; preserves key sequence)."""
    if role not in {"PROJECT_ADMIN", "PROJECT_LEAD"}:
        raise AegisError(
            status=403,
            title="Insufficient project permissions",
            detail="Only PROJECT_LEAD or PROJECT_ADMIN can soft-delete tickets.",
            error_code="FORBIDDEN",
        )

    expected_version = resolve_expected_version(if_match, None) if if_match is not None else None
    now = datetime.now(UTC)

    conditions: list[Any] = [Ticket.id == ticket.id, Ticket.deleted_at.is_(None)]
    if expected_version is not None:
        conditions.append(Ticket.version == expected_version)

    ticket_id = ticket.id
    project_key = project.key
    updated_id = await session.scalar(
        update(Ticket)
        .where(*conditions)
        .values(deleted_at=now, updated_at=now, version=Ticket.version + 1)
        .returning(Ticket.id)
    )
    if updated_id is None:
        await _rollback_and_raise_version_conflict(
            session,
            ticket_id=ticket_id,
            project_key=project_key,
            actor_id=actor.user_id,
            detail="Ticket was modified by another user. Reload latest state before deleting.",
        )

    # Detach active subtasks and epic children so they are never orphaned behind a soft-deleted ticket
    await session.execute(
        update(Ticket)
        .where(Ticket.parent_ticket_id == ticket.id, Ticket.deleted_at.is_(None))
        .values(parent_ticket_id=None, updated_at=now)
    )
    await session.execute(
        update(Ticket)
        .where(Ticket.epic_id == ticket.id, Ticket.deleted_at.is_(None))
        .values(epic_id=None, updated_at=now)
    )

    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="ticket.soft_deleted",
        resource_type="ticket",
        resource_id=str(ticket.id),
        before_json={"key": ticket.key, "status_key": ticket.status_key},
        after_json={"deleted_at": now.isoformat()},
    )
    await emit_project_event(
        session,
        project_id=project.id,
        event="ticket.changed",
        action="deleted",
        project_key=project_key,
        ticket_key=ticket.key,
        version=(expected_version + 1) if expected_version is not None else (ticket.version + 1),
        actor_id=actor.user_id,
    )
    await session.commit()
