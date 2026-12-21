"""Ticket update service with optimistic concurrency (REQ-039) and LexoRank (REQ-046)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.notifications.channels import DomainNotificationEvent
from aegispm.notifications.outbox_service import enqueue_event
from aegispm.notifications.service import notify_ticket_event
from aegispm.projects.events import emit_project_event
from aegispm.projects.models import Project
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError
from aegispm.shared.idempotency import resolve_expected_version
from aegispm.tickets._helpers import (
    _ensure_watcher,
    _resolve_anchor_rank,
    _serialize_audit_value,
    rebalance_project_ranks,
)
from aegispm.tickets._sprint_sync import (
    load_and_check_removable_sprint,
    record_ticket_sprint_scope_change,
    validate_target_sprint,
)
from aegispm.tickets._validators import (
    _check_contributor_assignee_change,
    _validate_assignee,
    _validate_epic,
    _validate_labels,
    _validate_parent_ticket,
    _validate_workflow_type,
)
from aegispm.tickets.hydration_service import (
    _raise_version_conflict,
    _rollback_and_raise_version_conflict,
    hydrate_ticket_detail,
)
from aegispm.tickets.models import Ticket, TicketLabel
from aegispm.tickets.schemas import TicketDetailResponse, TicketUpdateRequest


async def _validate_update_relations(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    role: str | None,
    actor: Actor,
    payload: TicketUpdateRequest,
    fields_set: set[str],
) -> list[uuid.UUID] | None:
    if "assignee_id" in fields_set and payload.assignee_id != ticket.assignee_id:
        _check_contributor_assignee_change(
            role=role,
            actor_id=actor.user_id,
            current_assignee_id=ticket.assignee_id,
            new_assignee_id=payload.assignee_id,
        )
        if payload.assignee_id is not None:
            await _validate_assignee(
                session,
                org_id=project.org_id,
                project_id=project.id,
                assignee_id=payload.assignee_id,
            )

    new_type = payload.type if ("type" in fields_set and payload.type is not None) else ticket.type
    new_epic_id = payload.epic_id if "epic_id" in fields_set else ticket.epic_id
    new_parent_id = payload.parent_ticket_id if "parent_ticket_id" in fields_set else ticket.parent_ticket_id

    if "type" in fields_set and payload.type is not None and payload.type != ticket.type:
        await _validate_workflow_type(session, project_id=project.id, ticket_type=payload.type)
        if ticket.type == "EPIC":
            linked_children = await session.scalar(
                select(func.count())
                .select_from(Ticket)
                .where(Ticket.epic_id == ticket.id, Ticket.deleted_at.is_(None))
            )
            if linked_children and int(linked_children) > 0:
                raise AegisError(
                    status=422,
                    title="Epic has linked tickets",
                    detail="Cannot change an EPIC's type while active tickets reference it via epic_id.",
                    error_code="EPIC_HAS_CHILDREN",
                )
        if payload.type == "EPIC":
            has_subtasks = await session.scalar(
                select(func.count())
                .select_from(Ticket)
                .where(Ticket.parent_ticket_id == ticket.id, Ticket.deleted_at.is_(None))
            )
            if has_subtasks and int(has_subtasks) > 0:
                raise AegisError(
                    status=422,
                    title="Cannot convert parent to EPIC",
                    detail="Cannot convert a ticket with subtasks into an EPIC.",
                    error_code="SUBTASK_PARENT_CANNOT_BE_EPIC",
                )

    if "epic_id" in fields_set and new_epic_id is not None:
        await _validate_epic(
            session,
            project_id=project.id,
            epic_id=new_epic_id,
            ticket_type=new_type,
            self_id=ticket.id,
        )
    elif new_type == "EPIC" and new_epic_id is not None:
        raise AegisError(
            status=422,
            title="Invalid epic",
            detail="An EPIC ticket cannot belong to another epic.",
            error_code="EPIC_CANNOT_HAVE_EPIC",
        )

    if "parent_ticket_id" in fields_set and new_parent_id is not None:
        await _validate_parent_ticket(
            session,
            project_id=project.id,
            parent_ticket_id=new_parent_id,
            ticket_type=new_type,
            self_id=ticket.id,
        )
    elif new_type == "EPIC" and new_parent_id is not None:
        raise AegisError(
            status=422,
            title="Invalid subtask type",
            detail="An EPIC cannot be created or nested as a subtask.",
            error_code="EPIC_CANNOT_BE_SUBTASK",
        )

    if "label_ids" not in fields_set:
        return None
    if payload.label_ids is None:
        raise AegisError(
            status=422,
            title="Invalid labels",
            detail="label_ids must be a list of UUIDs (use [] to clear labels).",
            error_code="INVALID_LABELS",
        )
    return await _validate_labels(session, project_id=project.id, label_ids=payload.label_ids)


async def update_ticket(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    role: str | None,
    actor: Actor,
    payload: TicketUpdateRequest,
    if_match: str | None,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> TicketDetailResponse:
    """Update ticket core attributes with atomic optimistic concurrency (REQ-039) & LexoRank (REQ-046)."""
    expected_version = resolve_expected_version(if_match, payload.version)
    fields_set = payload.model_fields_set

    for non_null_field in ("title", "description_md", "type", "priority"):
        if non_null_field in fields_set and getattr(payload, non_null_field) is None:
            raise AegisError(
                status=422,
                title="Invalid field value",
                detail=f"Field '{non_null_field}' cannot be null.",
                error_code="INVALID_FIELD_VALUE",
            )

    if ticket.version != expected_version:
        await _raise_version_conflict(
            session,
            ticket=ticket,
            project_key=project.key,
            actor_id=actor.user_id,
        )

    valid_label_ids = await _validate_update_relations(
        session,
        ticket=ticket,
        project=project,
        role=role,
        actor=actor,
        payload=payload,
        fields_set=fields_set,
    )

    sprint_changed = "sprint_id" in fields_set and payload.sprint_id != ticket.sprint_id
    new_sprint = None
    old_sprint = None
    if sprint_changed:
        if payload.sprint_id is not None:
            new_sprint = await validate_target_sprint(
                session,
                project_id=project.id,
                sprint_id=payload.sprint_id,
            )
        if ticket.sprint_id is not None:
            old_sprint = await load_and_check_removable_sprint(
                session,
                project_id=project.id,
                sprint_id=ticket.sprint_id,
            )

    update_values: dict[str, Any] = {}
    before_diff: dict[str, Any] = {}
    after_diff: dict[str, Any] = {}

    def _stage(field_name: str, new_val: Any) -> None:
        old_val = getattr(ticket, field_name)
        if old_val != new_val:
            before_diff[field_name] = _serialize_audit_value(old_val)
            after_diff[field_name] = _serialize_audit_value(new_val)
        update_values[field_name] = new_val

    for non_null in ("title", "description_md", "type", "priority"):
        if non_null in fields_set and getattr(payload, non_null) is not None:
            _stage(non_null, getattr(payload, non_null))
    for nullable in ("assignee_id", "epic_id", "parent_ticket_id", "sprint_id", "story_points", "due_date"):
        if nullable in fields_set:
            _stage(nullable, getattr(payload, nullable))

    needs_rebal = False
    if "before_ticket_key" in fields_set or "after_ticket_key" in fields_set:
        if payload.before_ticket_key is None and payload.after_ticket_key is None:
            raise AegisError(
                status=422,
                title="Invalid rank anchor",
                detail="Provide at least one of before_ticket_key or after_ticket_key to reorder.",
                error_code="INVALID_RANK_ANCHOR",
            )
        new_rank, needs_rebal = await _resolve_anchor_rank(
            session,
            project_id=project.id,
            before_ticket_key=payload.before_ticket_key,
            after_ticket_key=payload.after_ticket_key,
            exclude_ticket_id=ticket.id,
        )
        _stage("rank", new_rank)

    now = datetime.now(UTC)
    update_values["version"] = Ticket.version + 1
    update_values["updated_at"] = now

    ticket_id, project_key = ticket.id, project.key
    prev_assignee_id, ticket_key, ticket_title = ticket.assignee_id, ticket.key, ticket.title
    updated_id = await session.scalar(
        update(Ticket)
        .where(
            Ticket.id == ticket_id,
            Ticket.version == expected_version,
            Ticket.deleted_at.is_(None),
        )
        .values(**update_values)
        .returning(Ticket.id)
    )
    if updated_id is None:
        await _rollback_and_raise_version_conflict(
            session,
            ticket_id=ticket_id,
            project_key=project_key,
            actor_id=actor.user_id,
        )

    if sprint_changed:
        record_ticket_sprint_scope_change(
            session,
            ticket=ticket,
            old_sprint=old_sprint,
            new_sprint=new_sprint,
            actor_id=actor.user_id,
        )

    if valid_label_ids is not None:
        old_label_ids = sorted(
            str(lid)
            for lid in (
                await session.scalars(select(TicketLabel.label_id).where(TicketLabel.ticket_id == ticket.id))
            ).all()
        )
        await session.execute(delete(TicketLabel).where(TicketLabel.ticket_id == ticket.id))
        for lid in valid_label_ids:
            session.add(TicketLabel(ticket_id=ticket.id, label_id=lid))
        new_label_ids_sorted = sorted(str(lid) for lid in valid_label_ids)
        if old_label_ids != new_label_ids_sorted:
            before_diff["label_ids"] = old_label_ids
            after_diff["label_ids"] = new_label_ids_sorted

    if "assignee_id" in fields_set and payload.assignee_id is not None:
        await _ensure_watcher(session, ticket_id, payload.assignee_id)
        if payload.assignee_id != prev_assignee_id:
            eff_title = str(update_values.get("title", ticket_title))
            eff_priority = str(update_values.get("priority", ticket.priority))
            await notify_ticket_event(
                session,
                project_id=project.id,
                ticket_id=ticket_id,
                actor_id=actor.user_id,
                event_type="assigned",
                recipient_ids=[payload.assignee_id],
                title=f"Assigned to {ticket_key}",
                body=f"{actor.display_name} assigned you to {ticket_key}: {eff_title}",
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
                    ticket_id=ticket_id,
                    ticket_key=ticket_key,
                    ticket_title=eff_title,
                    priority=eff_priority,
                    assignee_id=payload.assignee_id,
                ),
            )

    if needs_rebal:
        await rebalance_project_ranks(session, project.id)

    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="ticket.updated",
        resource_type="ticket",
        resource_id=str(ticket.id),
        before_json=before_diff or None,
        after_json=after_diff or {"version": expected_version + 1},
    )
    await emit_project_event(
        session,
        project_id=project.id,
        event="ticket.changed",
        action="updated",
        project_key=project.key,
        ticket_key=ticket_key,
        version=expected_version + 1,
        actor_id=actor.user_id,
    )
    await session.commit()

    refreshed = await session.scalar(
        select(Ticket).where(Ticket.id == ticket.id).execution_options(populate_existing=True)
    )
    assert refreshed is not None
    return await hydrate_ticket_detail(
        session,
        ticket=refreshed,
        project_key=project.key,
        actor_id=actor.user_id,
    )
