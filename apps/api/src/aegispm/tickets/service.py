"""Tickets domain service: atomic keys, CRUD, optimistic concurrency, subtasks, labels, LexoRank."""

from __future__ import annotations

import base64
import json
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import case, delete, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.identity.models import User
from aegispm.projects.models import Label, Project
from aegispm.projects.schemas import LabelRead
from aegispm.projects.service import get_membership_role, to_project_context
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError
from aegispm.shared.idempotency import resolve_expected_version
from aegispm.shared.lexorank import rank_between, rebalance_ranks
from aegispm.tickets.fsm import (
    ProjectFSMContext,
    TicketFSMState,
    TransitionCommand,
    evaluate_transition,
    list_allowed_transitions,
)
from aegispm.tickets.models import Ticket, TicketLabel, TicketWatcher
from aegispm.tickets.schemas import (
    AllowedTransitionRead,
    AllowedTransitionsResponse,
    SortOrder,
    SubtaskSummary,
    TicketCreateRequest,
    TicketDetailResponse,
    TicketListResponse,
    TicketRead,
    TicketSortField,
    TicketSummaryRead,
    TicketTransitionRequest,
    TicketTransitionResponse,
    TicketUpdateRequest,
)
from aegispm.workflows.models import WorkflowConfig, WorkflowStatus
from aegispm.workflows.service import get_workflow_statuses

_PRIORITY_ORDER = case(
    (Ticket.priority == "URGENT", 1),
    (Ticket.priority == "HIGH", 2),
    (Ticket.priority == "MEDIUM", 3),
    (Ticket.priority == "LOW", 4),
    else_=5,
)


def _not_found_ticket_error() -> AegisError:
    return AegisError(
        status=404,
        title="Ticket not found",
        detail="The requested ticket does not exist or you do not have access.",
        error_code="TICKET_NOT_FOUND",
    )


def _serialize_audit_value(val: Any) -> Any:
    if isinstance(val, uuid.UUID):
        return str(val)
    if isinstance(val, datetime):
        return val.isoformat()
    if hasattr(val, "isoformat"):
        return val.isoformat()
    if isinstance(val, list):
        return [_serialize_audit_value(v) for v in val]
    return val


async def allocate_next_ticket_number(session: AsyncSession, project_id: uuid.UUID) -> int:
    """Atomically increment and return the project's monotonic ticket sequence number (REQ-031)."""
    next_num = await session.scalar(
        text(
            """
            INSERT INTO project_counters (project_id, last_ticket_number)
            VALUES (:project_id, 1)
            ON CONFLICT (project_id) DO UPDATE
            SET last_ticket_number = project_counters.last_ticket_number + 1
            RETURNING last_ticket_number
            """
        ),
        {"project_id": project_id},
    )
    if next_num is None:
        raise RuntimeError(f"Failed to allocate ticket number for project {project_id}")
    return int(next_num)


async def rebalance_project_ranks(session: AsyncSession, project_id: uuid.UUID) -> None:
    """Rebalance all active ticket ranks in a single project under a transaction advisory lock."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"aegispm:lexorank:{project_id}"},
    )
    rows = list(
        (
            await session.scalars(
                select(Ticket)
                .where(Ticket.project_id == project_id, Ticket.deleted_at.is_(None))
                .order_by(Ticket.rank.asc(), Ticket.id.asc())
            )
        ).all()
    )
    if not rows:
        return
    fresh_ranks = rebalance_ranks(len(rows), bucket="0")
    for ticket_row, new_rank in zip(rows, fresh_ranks, strict=True):
        ticket_row.rank = new_rank
    await session.flush()


async def _resolve_anchor_rank(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    before_ticket_key: str | None,
    after_ticket_key: str | None,
    exclude_ticket_id: uuid.UUID | None = None,
) -> tuple[str, bool]:
    """Compute a canonical LexoRank from optional neighbor keys, or append at bottom."""
    if before_ticket_key is None and after_ticket_key is None:
        max_rank = await session.scalar(
            select(Ticket.rank)
            .where(Ticket.project_id == project_id, Ticket.deleted_at.is_(None))
            .order_by(Ticket.rank.desc())
            .limit(1)
        )
        calc = rank_between(max_rank, None)
        return calc.rank, calc.needs_rebalance

    async def _fetch_neighbor(raw_key: str | None) -> Ticket | None:
        if raw_key is None:
            return None
        norm = raw_key.strip().upper()
        row = await session.scalar(
            select(Ticket).where(
                Ticket.project_id == project_id,
                Ticket.key == norm,
                Ticket.deleted_at.is_(None),
            )
        )
        if row is None or (exclude_ticket_id is not None and row.id == exclude_ticket_id):
            raise AegisError(
                status=422,
                title="Invalid rank anchor",
                detail=f"Neighbor ticket {norm} was not found in this project.",
                error_code="INVALID_RANK_ANCHOR",
            )
        return row

    after_row = await _fetch_neighbor(after_ticket_key)
    before_row = await _fetch_neighbor(before_ticket_key)

    if after_row is not None and before_row is not None and after_row.id == before_row.id:
        raise AegisError(
            status=422,
            title="Invalid rank bounds",
            detail="before_ticket_key and after_ticket_key must reference distinct tickets.",
            error_code="INVALID_RANK_BOUNDS",
        )

    lower = after_row.rank if after_row is not None else None
    upper = before_row.rank if before_row is not None else None

    if lower is not None and upper is not None and lower == upper:
        await rebalance_project_ranks(session, project_id)
        if after_row is not None:
            await session.refresh(after_row)
            lower = after_row.rank
        if before_row is not None:
            await session.refresh(before_row)
            upper = before_row.rank

    try:
        calc = rank_between(lower, upper)
    except ValueError as exc:
        raise AegisError(
            status=422,
            title="Invalid rank bounds",
            detail=str(exc),
            error_code="INVALID_RANK_BOUNDS",
        ) from exc
    return calc.rank, calc.needs_rebalance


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


async def _ensure_watcher(session: AsyncSession, ticket_id: uuid.UUID, user_id: uuid.UUID) -> None:
    await session.execute(
        pg_insert(TicketWatcher)
        .values(ticket_id=ticket_id, user_id=user_id)
        .on_conflict_do_nothing(index_elements=["ticket_id", "user_id"])
    )


async def hydrate_tickets(
    session: AsyncSession,
    *,
    tickets: list[Ticket],
    project_key: str,
    actor_id: uuid.UUID,
) -> list[TicketRead]:
    if not tickets:
        return []
    ticket_ids = [t.id for t in tickets]
    project_id = tickets[0].project_id

    # Workflow status category map for subtask progress roll-up
    statuses = await get_workflow_statuses(session, project_id)
    cat_by_status = {s.status_key: s.category for s in statuses}

    # Labels per ticket
    label_rows = (
        await session.execute(
            select(TicketLabel.ticket_id, Label)
            .join(Label, Label.id == TicketLabel.label_id)
            .where(TicketLabel.ticket_id.in_(ticket_ids))
            .order_by(Label.name.asc())
        )
    ).all()
    labels_by_ticket: dict[uuid.UUID, list[LabelRead]] = defaultdict(list)
    for tid, lbl in label_rows:
        labels_by_ticket[tid].append(LabelRead.model_validate(lbl))

    # Watchers counts + actor watching set
    watcher_counts_rows = (
        await session.execute(
            select(TicketWatcher.ticket_id, func.count())
            .where(TicketWatcher.ticket_id.in_(ticket_ids))
            .group_by(TicketWatcher.ticket_id)
        )
    ).all()
    watcher_counts: dict[uuid.UUID, int] = {tid: int(cnt) for tid, cnt in watcher_counts_rows}

    actor_watching = set(
        (
            await session.scalars(
                select(TicketWatcher.ticket_id).where(
                    TicketWatcher.ticket_id.in_(ticket_ids),
                    TicketWatcher.user_id == actor_id,
                )
            )
        ).all()
    )

    # Subtask progress roll-up per ticket
    subtask_rows = (
        await session.execute(
            select(Ticket.parent_ticket_id, Ticket.status_key, func.count())
            .where(Ticket.parent_ticket_id.in_(ticket_ids), Ticket.deleted_at.is_(None))
            .group_by(Ticket.parent_ticket_id, Ticket.status_key)
        )
    ).all()
    subtask_stats: dict[uuid.UUID, dict[str, int]] = defaultdict(
        lambda: {"total": 0, "completed": 0, "in_progress": 0, "blocked": 0}
    )
    for parent_id, st_key, cnt_raw in subtask_rows:
        if parent_id is None:
            continue
        cnt = int(cnt_raw)
        bucket = subtask_stats[parent_id]
        bucket["total"] += cnt
        category = cat_by_status.get(st_key, st_key)
        if category == "DONE" or st_key == "DONE":
            bucket["completed"] += cnt
        elif category in {"IN_PROGRESS", "REVIEW"} or st_key in {"IN_PROGRESS", "IN_REVIEW", "QA_READY"}:
            bucket["in_progress"] += cnt
        elif category == "BLOCKED" or st_key == "BLOCKED":
            bucket["blocked"] += cnt

    result: list[TicketRead] = []
    for t in tickets:
        st = subtask_stats.get(t.id)
        if st is None or st["total"] == 0:
            summary = SubtaskSummary()
        else:
            pct = round((st["completed"] * 100) / st["total"])
            summary = SubtaskSummary(
                total=st["total"],
                completed=st["completed"],
                in_progress=st["in_progress"],
                blocked=st["blocked"],
                percent_complete=pct,
            )
        result.append(
            TicketRead(
                id=t.id,
                org_id=t.org_id,
                project_id=t.project_id,
                project_key=project_key,
                ticket_number=t.ticket_number,
                key=t.key,
                type=t.type,
                title=t.title,
                description_md=t.description_md,
                status_key=t.status_key,
                priority=t.priority,
                assignee_id=t.assignee_id,
                reporter_id=t.reporter_id,
                epic_id=t.epic_id,
                parent_ticket_id=t.parent_ticket_id,
                story_points=t.story_points,
                due_date=t.due_date,
                rank=t.rank,
                blocker_reason=t.blocker_reason,
                resolution=t.resolution,
                started_at=t.started_at,
                completed_at=t.completed_at,
                blocked_since=t.blocked_since,
                blocked_duration_sec=t.blocked_duration_sec,
                version=t.version,
                created_at=t.created_at,
                updated_at=t.updated_at,
                labels=labels_by_ticket.get(t.id, []),
                subtask_summary=summary,
                watcher_count=watcher_counts.get(t.id, 0),
                is_watching=t.id in actor_watching,
            )
        )
    return result


async def hydrate_ticket_detail(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project_key: str,
    actor_id: uuid.UUID,
) -> TicketDetailResponse:
    base = (
        await hydrate_tickets(
            session,
            tickets=[ticket],
            project_key=project_key,
            actor_id=actor_id,
        )
    )[0]
    subtask_rows = (
        await session.scalars(
            select(Ticket)
            .where(Ticket.parent_ticket_id == ticket.id, Ticket.deleted_at.is_(None))
            .order_by(Ticket.rank.asc(), Ticket.id.asc())
        )
    ).all()
    return TicketDetailResponse(
        **base.model_dump(),
        subtasks=[TicketSummaryRead.model_validate(s) for s in subtask_rows],
    )


async def load_and_authorize_ticket(
    session: AsyncSession,
    *,
    actor: Actor,
    ticket_key: str,
    action: str,
) -> tuple[Ticket, Project, str | None]:
    """Load an active ticket by key and authorize via PDP with zero cross-project existence leakage."""
    norm_key = ticket_key.strip().upper()
    ticket = await session.scalar(
        select(Ticket).where(
            Ticket.org_id == actor.org_id,
            Ticket.key == norm_key,
            Ticket.deleted_at.is_(None),
        )
    )
    if ticket is None:
        raise _not_found_ticket_error()

    project = await session.scalar(select(Project).where(Project.id == ticket.project_id))
    if project is None:
        raise _not_found_ticket_error()

    role = await get_membership_role(session, project.id, actor.user_id)
    try:
        authorize_project(actor, action, to_project_context(project), role)
    except AegisError as exc:
        if exc.status == 404:
            raise _not_found_ticket_error() from exc
        raise
    return ticket, project, role


def _encode_offset_cursor(offset: int) -> str:
    raw = json.dumps({"o": offset}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_offset_cursor(cursor: str | None) -> int:
    if cursor is None:
        return 0
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        decoded = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        offset = int(decoded["o"])
        if offset < 0:
            raise ValueError("negative offset")
        return offset
    except Exception as exc:
        raise AegisError(
            status=400,
            title="Invalid pagination cursor",
            detail="The provided cursor parameter is malformed.",
            error_code="INVALID_CURSOR",
        ) from exc


def _expand_csv_values(values: list[str] | None) -> list[str]:
    if not values:
        return []
    out: list[str] = []
    for item in values:
        for part in item.split(","):
            cleaned = part.strip().upper()
            if cleaned:
                out.append(cleaned)
    return list(dict.fromkeys(out))


async def list_project_tickets(
    session: AsyncSession,
    *,
    project: Project,
    actor_id: uuid.UUID,
    statuses: list[str] | None = None,
    priorities: list[str] | None = None,
    types: list[str] | None = None,
    assignee_id: uuid.UUID | None = None,
    unassigned: bool = False,
    label_id: uuid.UUID | None = None,
    epic_id: uuid.UUID | None = None,
    parent_ticket_id: uuid.UUID | None = None,
    top_level_only: bool = False,
    q: str | None = None,
    sort: TicketSortField = "rank",
    order: SortOrder = "asc",
    cursor: str | None = None,
    limit: int = 50,
) -> TicketListResponse:
    offset = _decode_offset_cursor(cursor)

    filters: list[Any] = [
        Ticket.project_id == project.id,
        Ticket.deleted_at.is_(None),
    ]
    norm_statuses = _expand_csv_values(statuses)
    if norm_statuses:
        filters.append(Ticket.status_key.in_(norm_statuses))
    norm_priorities = _expand_csv_values(priorities)
    if norm_priorities:
        filters.append(Ticket.priority.in_(norm_priorities))
    norm_types = _expand_csv_values(types)
    if norm_types:
        filters.append(Ticket.type.in_(norm_types))
    if unassigned:
        filters.append(Ticket.assignee_id.is_(None))
    elif assignee_id is not None:
        filters.append(Ticket.assignee_id == assignee_id)
    if epic_id is not None:
        filters.append(Ticket.epic_id == epic_id)
    if parent_ticket_id is not None:
        filters.append(Ticket.parent_ticket_id == parent_ticket_id)
    elif top_level_only:
        filters.append(Ticket.parent_ticket_id.is_(None))
    if label_id is not None:
        label_subq = select(TicketLabel.ticket_id).where(TicketLabel.label_id == label_id)
        filters.append(Ticket.id.in_(label_subq))
    if q is not None and q.strip():
        escaped = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        needle = f"%{escaped}%"
        filters.append(or_(Ticket.key.ilike(needle, escape="\\"), Ticket.title.ilike(needle, escape="\\")))

    agg_row = (
        await session.execute(
            select(
                func.count(Ticket.id),
                func.coalesce(func.sum(Ticket.story_points), 0),
            ).where(*filters)
        )
    ).one()
    total_count = int(agg_row[0] or 0)
    total_estimate = int(agg_row[1] or 0)

    sort_col: Any
    if sort == "rank":
        sort_col = Ticket.rank
    elif sort == "created_at":
        sort_col = Ticket.created_at
    elif sort == "updated_at":
        sort_col = Ticket.updated_at
    elif sort == "priority":
        sort_col = _PRIORITY_ORDER
    elif sort == "due_date":
        sort_col = Ticket.due_date
    else:
        sort_col = Ticket.ticket_number

    primary_order = sort_col.desc().nulls_last() if order == "desc" else sort_col.asc().nulls_last()
    stmt = (
        select(Ticket)
        .where(*filters)
        .order_by(primary_order, Ticket.id.asc())
        .offset(offset)
        .limit(limit + 1)
    )
    rows = list((await session.scalars(stmt)).all())
    has_more = len(rows) > limit
    page_rows = rows[:limit]
    next_cursor = _encode_offset_cursor(offset + limit) if has_more else None

    items = await hydrate_tickets(
        session,
        tickets=page_rows,
        project_key=project.key,
        actor_id=actor_id,
    )
    return TicketListResponse(
        items=items,
        next_cursor=next_cursor,
        total_count=total_count,
        total_estimate=total_estimate,
    )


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
        # Use project default assignee only if still an active project member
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
    await session.flush()
    await session.refresh(ticket)
    return await hydrate_ticket_detail(
        session,
        ticket=ticket,
        project_key=project.key,
        actor_id=actor.user_id,
    )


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

    # Reject explicit null on non-nullable core fields rather than silently bumping version
    for non_null_field in ("title", "description_md", "type", "priority"):
        if non_null_field in fields_set and getattr(payload, non_null_field) is None:
            raise AegisError(
                status=422,
                title="Invalid field value",
                detail=f"Field '{non_null_field}' cannot be null.",
                error_code="INVALID_FIELD_VALUE",
            )

    # Fast-fail stale/speculative version mismatches before evaluating mutable-state guards
    if ticket.version != expected_version:
        latest_state = await hydrate_ticket_detail(
            session,
            ticket=ticket,
            project_key=project.key,
            actor_id=actor.user_id,
        )
        raise AegisError(
            status=409,
            title="Version conflict",
            detail="Ticket was modified by another user. Reload latest state before retrying.",
            error_code="VERSION_CONFLICT",
            error_type="https://aegispm.local/errors/version-conflict",
            extra={"latest_server_state": latest_state.model_dump(mode="json")},
        )

    # Field-level assignment guard for CONTRIBUTOR (05-rbac-and-auth.md Section 3 Rule 4)
    if "assignee_id" in fields_set and payload.assignee_id != ticket.assignee_id:
        if role == "CONTRIBUTOR":
            if ticket.assignee_id is not None and ticket.assignee_id != actor.user_id:
                raise AegisError(
                    status=403,
                    title="Assignee change forbidden",
                    detail=(
                        "Contributors cannot reassign tickets currently assigned to another member "
                        "(requires PROJECT_LEAD or higher)."
                    ),
                    error_code="ASSIGNEE_CHANGE_FORBIDDEN",
                )
            if ticket.assignee_id is None and payload.assignee_id not in (None, actor.user_id):
                raise AegisError(
                    status=403,
                    title="Assignee change forbidden",
                    detail=(
                        "Contributors may assign unassigned tickets to themselves or reassign their own "
                        "tickets to a teammate."
                    ),
                    error_code="ASSIGNEE_CHANGE_FORBIDDEN",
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

    valid_label_ids: list[uuid.UUID] | None = None
    if "label_ids" in fields_set:
        if payload.label_ids is None:
            raise AegisError(
                status=422,
                title="Invalid labels",
                detail="label_ids must be a list of UUIDs (use [] to clear labels).",
                error_code="INVALID_LABELS",
            )
        valid_label_ids = await _validate_labels(
            session,
            project_id=project.id,
            label_ids=payload.label_ids,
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

    if "title" in fields_set and payload.title is not None:
        _stage("title", payload.title)
    if "description_md" in fields_set and payload.description_md is not None:
        _stage("description_md", payload.description_md)
    if "type" in fields_set and payload.type is not None:
        _stage("type", payload.type)
    if "priority" in fields_set and payload.priority is not None:
        _stage("priority", payload.priority)
    if "assignee_id" in fields_set:
        _stage("assignee_id", payload.assignee_id)
    if "epic_id" in fields_set:
        _stage("epic_id", payload.epic_id)
    if "parent_ticket_id" in fields_set:
        _stage("parent_ticket_id", payload.parent_ticket_id)
    if "story_points" in fields_set:
        _stage("story_points", payload.story_points)
    if "due_date" in fields_set:
        _stage("due_date", payload.due_date)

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

    stmt = (
        update(Ticket)
        .where(
            Ticket.id == ticket.id,
            Ticket.version == expected_version,
            Ticket.deleted_at.is_(None),
        )
        .values(**update_values)
        .returning(Ticket.id)
    )
    updated_id = await session.scalar(stmt)
    if updated_id is None:
        ticket_id = ticket.id
        project_key = project.key
        await session.rollback()
        latest_ticket = await session.scalar(
            select(Ticket)
            .where(Ticket.id == ticket_id, Ticket.deleted_at.is_(None))
            .execution_options(populate_existing=True)
        )
        if latest_ticket is None:
            raise _not_found_ticket_error()
        latest_state = await hydrate_ticket_detail(
            session,
            ticket=latest_ticket,
            project_key=project_key,
            actor_id=actor.user_id,
        )
        raise AegisError(
            status=409,
            title="Version conflict",
            detail="Ticket was modified by another user. Reload latest state before retrying.",
            error_code="VERSION_CONFLICT",
            error_type="https://aegispm.local/errors/version-conflict",
            extra={"latest_server_state": latest_state.model_dump(mode="json")},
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
        await _ensure_watcher(session, ticket.id, payload.assignee_id)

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

    updated_id = await session.scalar(
        update(Ticket)
        .where(*conditions)
        .values(deleted_at=now, updated_at=now, version=Ticket.version + 1)
        .returning(Ticket.id)
    )
    if updated_id is None:
        ticket_id = ticket.id
        project_key = project.key
        await session.rollback()
        latest_ticket = await session.scalar(
            select(Ticket)
            .where(Ticket.id == ticket_id, Ticket.deleted_at.is_(None))
            .execution_options(populate_existing=True)
        )
        if latest_ticket is None:
            raise _not_found_ticket_error()
        latest_state = await hydrate_ticket_detail(
            session,
            ticket=latest_ticket,
            project_key=project_key,
            actor_id=actor.user_id,
        )
        raise AegisError(
            status=409,
            title="Version conflict",
            detail="Ticket was modified by another user. Reload latest state before deleting.",
            error_code="VERSION_CONFLICT",
            error_type="https://aegispm.local/errors/version-conflict",
            extra={"latest_server_state": latest_state.model_dump(mode="json")},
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
    await session.commit()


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
    enabled_statuses = frozenset(s.status_key for s in statuses)
    state = TicketFSMState(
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
    proj_ctx = ProjectFSMContext(
        project_status=project.status,
        template_type=project.template_type,
        qa_gate_enabled=project.qa_gate_enabled,
        enabled_statuses=enabled_statuses,
    )
    options = list_allowed_transitions(
        state,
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

    # Fast-fail stale version before evaluating FSM guards against outdated status
    if ticket.version != expected_version:
        latest_state = await hydrate_ticket_detail(
            session,
            ticket=ticket,
            project_key=project.key,
            actor_id=actor.user_id,
        )
        raise AegisError(
            status=409,
            title="Version conflict",
            detail="Ticket was modified by another user. Reload latest state before retrying.",
            error_code="VERSION_CONFLICT",
            error_type="https://aegispm.local/errors/version-conflict",
            extra={"latest_server_state": latest_state.model_dump(mode="json")},
        )

    statuses = await get_workflow_statuses(session, project.id)
    enabled_statuses = frozenset(s.status_key for s in statuses)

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

    current_state = TicketFSMState(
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
    proj_ctx = ProjectFSMContext(
        project_status=project.status,
        template_type=project.template_type,
        qa_gate_enabled=project.qa_gate_enabled,
        enabled_statuses=enabled_statuses,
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
    result = evaluate_transition(current_state, cmd, proj_ctx, now=now)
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
    project_id = project.id
    project_org_id = project.org_id
    project_key = project.key

    stmt = (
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
    updated_id = await session.scalar(stmt)
    if updated_id is None:
        # PITFALL-001: scalar identifiers copied above before rollback expires ORM objects
        await session.rollback()
        latest_ticket = await session.scalar(
            select(Ticket)
            .where(Ticket.id == ticket_id, Ticket.deleted_at.is_(None))
            .execution_options(populate_existing=True)
        )
        if latest_ticket is None:
            raise _not_found_ticket_error()
        latest_state = await hydrate_ticket_detail(
            session,
            ticket=latest_ticket,
            project_key=project_key,
            actor_id=actor.user_id,
        )
        raise AegisError(
            status=409,
            title="Version conflict",
            detail="Ticket was modified by another user. Reload latest state before retrying.",
            error_code="VERSION_CONFLICT",
            error_type="https://aegispm.local/errors/version-conflict",
            extra={"latest_server_state": latest_state.model_dump(mode="json")},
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
