"""Internal ticket validation helpers (workflow types, assignees, labels, epics, subtasks)."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.identity.models import User
from aegispm.projects.models import Label
from aegispm.rbac.models import ProjectMembership
from aegispm.shared.errors import AegisError
from aegispm.tickets.models import Ticket
from aegispm.workflows.models import WorkflowConfig, WorkflowStatus
from aegispm.workflows.service import get_workflow_statuses


async def _validate_workflow_type_and_initial_status(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    ticket_type: str,
    requested_status_key: str | None,
) -> str:
    cfg = await session.scalar(select(WorkflowConfig).where(WorkflowConfig.project_id == project_id))
    if cfg is not None and cfg.enabled_ticket_types_json and ticket_type not in cfg.enabled_ticket_types_json:
        raise AegisError(
            status=422,
            title="Unsupported ticket type",
            detail=(
                f"Ticket type {ticket_type} is not enabled for this project template "
                f"(allowed: {', '.join(cfg.enabled_ticket_types_json)})."
            ),
            error_code="INVALID_TICKET_TYPE",
        )

    statuses = await get_workflow_statuses(session, project_id)
    by_key: dict[str, WorkflowStatus] = {s.status_key: s for s in statuses}

    if requested_status_key is None:
        if "BACKLOG" in by_key:
            return "BACKLOG"
        if "TODO" in by_key:
            return "TODO"
        todo_statuses = [s for s in statuses if s.category == "TODO"]
        if todo_statuses:
            return todo_statuses[0].status_key
        if statuses:
            return statuses[0].status_key
        return "BACKLOG"

    norm_status = requested_status_key.strip().upper()
    matched = by_key.get(norm_status)
    if matched is None:
        raise AegisError(
            status=422,
            title="Invalid status",
            detail=f"Status {norm_status} is not defined in this project's workflow.",
            error_code="INVALID_STATUS",
        )
    if matched.category != "TODO":
        raise AegisError(
            status=422,
            title="Invalid initial status",
            detail=(
                f"New tickets must start in a TODO-category status (e.g. BACKLOG or TODO), not {norm_status}."
            ),
            error_code="INVALID_INITIAL_STATUS",
        )
    return matched.status_key


async def _validate_workflow_type(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    ticket_type: str,
) -> None:
    cfg = await session.scalar(select(WorkflowConfig).where(WorkflowConfig.project_id == project_id))
    if cfg is not None and cfg.enabled_ticket_types_json and ticket_type not in cfg.enabled_ticket_types_json:
        raise AegisError(
            status=422,
            title="Unsupported ticket type",
            detail=(
                f"Ticket type {ticket_type} is not enabled for this project template "
                f"(allowed: {', '.join(cfg.enabled_ticket_types_json)})."
            ),
            error_code="INVALID_TICKET_TYPE",
        )


async def _validate_assignee(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    assignee_id: uuid.UUID,
) -> None:
    user = await session.scalar(
        select(User)
        .join(ProjectMembership, ProjectMembership.user_id == User.id)
        .where(
            User.id == assignee_id,
            User.org_id == org_id,
            User.status == "ACTIVE",
            ProjectMembership.project_id == project_id,
        )
    )
    if user is None:
        raise AegisError(
            status=422,
            title="Invalid assignee",
            detail="Assignee must be an active member of this project.",
            error_code="INVALID_ASSIGNEE",
        )


def _check_contributor_assignee_change(
    *,
    role: str | None,
    actor_id: uuid.UUID,
    current_assignee_id: uuid.UUID | None,
    new_assignee_id: uuid.UUID | None,
) -> None:
    if role != "CONTRIBUTOR":
        return
    if current_assignee_id is not None and current_assignee_id != actor_id:
        raise AegisError(
            status=403,
            title="Assignee change forbidden",
            detail=(
                "Contributors cannot reassign tickets currently assigned to another member "
                "(requires PROJECT_LEAD or higher)."
            ),
            error_code="ASSIGNEE_CHANGE_FORBIDDEN",
        )
    if current_assignee_id is None and new_assignee_id not in (None, actor_id):
        raise AegisError(
            status=403,
            title="Assignee change forbidden",
            detail=(
                "Contributors may assign unassigned tickets to themselves or reassign their own "
                "tickets to a teammate."
            ),
            error_code="ASSIGNEE_CHANGE_FORBIDDEN",
        )


async def _validate_labels(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    label_ids: list[uuid.UUID],
) -> list[uuid.UUID]:
    unique_ids: list[uuid.UUID] = list(dict.fromkeys(label_ids))
    if not unique_ids:
        return []
    found_ids = set(
        (
            await session.scalars(
                select(Label.id).where(Label.project_id == project_id, Label.id.in_(unique_ids))
            )
        ).all()
    )
    if len(found_ids) != len(unique_ids):
        raise AegisError(
            status=422,
            title="Invalid labels",
            detail="One or more labels do not belong to this project.",
            error_code="INVALID_LABELS",
        )
    return unique_ids


async def _validate_epic(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    epic_id: uuid.UUID,
    ticket_type: str,
    self_id: uuid.UUID | None = None,
) -> None:
    if self_id is not None and epic_id == self_id:
        raise AegisError(
            status=422,
            title="Invalid epic",
            detail="A ticket cannot reference itself as its parent epic.",
            error_code="SELF_EPIC_FORBIDDEN",
        )
    if ticket_type == "EPIC":
        raise AegisError(
            status=422,
            title="Invalid epic",
            detail="An EPIC ticket cannot belong to another epic.",
            error_code="EPIC_CANNOT_HAVE_EPIC",
        )
    epic = await session.scalar(
        select(Ticket).where(
            Ticket.id == epic_id,
            Ticket.project_id == project_id,
            Ticket.deleted_at.is_(None),
        )
    )
    if epic is None or epic.type != "EPIC":
        raise AegisError(
            status=422,
            title="Invalid epic",
            detail="Referenced epic was not found or is not of type EPIC in this project.",
            error_code="INVALID_EPIC",
        )


async def _validate_parent_ticket(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    parent_ticket_id: uuid.UUID,
    ticket_type: str,
    self_id: uuid.UUID | None = None,
) -> Ticket:
    if self_id is not None and parent_ticket_id == self_id:
        raise AegisError(
            status=422,
            title="Invalid parent ticket",
            detail="A ticket cannot be its own parent.",
            error_code="SELF_PARENT_FORBIDDEN",
        )
    if ticket_type == "EPIC":
        raise AegisError(
            status=422,
            title="Invalid subtask type",
            detail="An EPIC cannot be created or nested as a subtask.",
            error_code="EPIC_CANNOT_BE_SUBTASK",
        )
    parent = await session.scalar(
        select(Ticket).where(
            Ticket.id == parent_ticket_id,
            Ticket.project_id == project_id,
            Ticket.deleted_at.is_(None),
        )
    )
    if parent is None:
        raise AegisError(
            status=422,
            title="Invalid parent ticket",
            detail="Parent ticket was not found in this project.",
            error_code="INVALID_PARENT_TICKET",
        )
    if parent.type == "EPIC":
        raise AegisError(
            status=422,
            title="Invalid parent ticket",
            detail="Subtasks cannot be nested under an EPIC; use epic_id instead.",
            error_code="SUBTASK_PARENT_CANNOT_BE_EPIC",
        )
    if parent.parent_ticket_id is not None:
        raise AegisError(
            status=422,
            title="Subtask nesting depth exceeded",
            detail="Subtasks can only be nested 1 level deep (REQ-033).",
            error_code="SUBTASK_MAX_DEPTH_EXCEEDED",
        )
    if self_id is not None:
        has_children = await session.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(Ticket.parent_ticket_id == self_id, Ticket.deleted_at.is_(None))
        )
        if has_children and int(has_children) > 0:
            raise AegisError(
                status=422,
                title="Subtask nesting depth exceeded",
                detail="Cannot nest a ticket that already has subtasks (max depth is 1 level).",
                error_code="SUBTASK_MAX_DEPTH_EXCEEDED",
            )
    return parent
