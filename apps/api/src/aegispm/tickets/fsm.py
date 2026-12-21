"""Pure Ticket Lifecycle Finite State Machine (REQ-038, REQ-043).

Zero database or I/O dependencies so the exact transition matrix, role/QA guards,
and cycle-time / blocked-duration invariants can be exhaustively unit-tested and
fuzzed with Hypothesis 50-step stateful sequences.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from aegispm.shared.errors import AegisError

CANONICAL_STATUSES: tuple[str, ...] = (
    "BACKLOG",
    "TODO",
    "IN_PROGRESS",
    "BLOCKED",
    "IN_REVIEW",
    "QA_READY",
    "DONE",
    "CANCELLED",
)
CANONICAL_STATUS_SET: frozenset[str] = frozenset(CANONICAL_STATUSES)

CONTRIB_PLUS: frozenset[str] = frozenset({"CONTRIBUTOR", "QA_REVIEWER", "PROJECT_LEAD", "PROJECT_ADMIN"})
QA_OR_LEAD_PLUS: frozenset[str] = frozenset({"QA_REVIEWER", "PROJECT_LEAD", "PROJECT_ADMIN"})
LEAD_PLUS: frozenset[str] = frozenset({"PROJECT_LEAD", "PROJECT_ADMIN"})

MIN_REASON_LENGTH: int = 5
MAX_RESOLUTION_LENGTH: int = 64
INVALID_TRANSITION_ERROR_TYPE: str = "https://aegispm.local/errors/invalid-transition"


@dataclass(frozen=True, slots=True)
class TicketFSMState:
    """Immutable snapshot of ticket lifecycle fields."""

    status_key: str
    assignee_id: uuid.UUID | None
    reporter_id: uuid.UUID
    blocker_reason: str | None = None
    resolution: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    blocked_since: datetime | None = None
    blocked_duration_sec: int = 0
    deleted: bool = False


@dataclass(frozen=True, slots=True)
class ProjectFSMContext:
    """Project-level workflow configuration governing ticket transitions."""

    project_status: str
    template_type: str
    qa_gate_enabled: bool
    enabled_statuses: frozenset[str]


@dataclass(frozen=True, slots=True)
class TransitionCommand:
    """Actor intent and guard inputs for a single ticket state transition."""

    to_status: str
    actor_id: uuid.UUID
    actor_role: str | None
    blocker_reason: str | None = None
    resolution: str | None = None
    reason: str | None = None
    fast_close: bool = False
    override_unfinished_subtasks: bool = False
    unfinished_subtask_count: int = 0


@dataclass(frozen=True, slots=True)
class TransitionResult:
    """Computed next state and metadata from a valid transition."""

    next_state: TicketFSMState
    audit_action: str
    warnings: tuple[str, ...]
    auto_assigned: bool
    blocked_delta_sec: int
    reason: str | None
    used_fast_close: bool = False
    used_subtask_override: bool = False


@dataclass(frozen=True, slots=True)
class AllowedTransitionOption:
    """UI-facing descriptor of an allowed next status for a given ticket & actor."""

    to_status: str
    requires_blocker_reason: bool = False
    requires_resolution: bool = False
    requires_reason: bool = False
    requires_fast_close: bool = False


def _utc_now(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(UTC)
    if now.tzinfo is None:
        return now.replace(tzinfo=UTC)
    return now.astimezone(UTC)


def _require_blocker_reason(raw: str | None) -> str:
    cleaned = (raw or "").strip()
    if len(cleaned) < MIN_REASON_LENGTH:
        raise AegisError(
            status=422,
            title="Blocker reason required",
            detail=(
                "Transitioning to BLOCKED requires a blocker_reason of at least "
                f"{MIN_REASON_LENGTH} characters."
            ),
            error_code="BLOCKER_REASON_REQUIRED",
            error_type=INVALID_TRANSITION_ERROR_TYPE,
        )
    return cleaned


def _require_reason(raw: str | None, *, label: str) -> str:
    cleaned = (raw or "").strip()
    if len(cleaned) < MIN_REASON_LENGTH:
        raise AegisError(
            status=422,
            title="Transition reason required",
            detail=f"This transition requires a {label} of at least {MIN_REASON_LENGTH} characters.",
            error_code="REASON_REQUIRED",
            error_type=INVALID_TRANSITION_ERROR_TYPE,
        )
    return cleaned


def _clean_optional_reason(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = raw.strip()
    return cleaned or None


def _require_cancel_resolution(raw: str | None) -> str:
    cleaned = (raw or "").strip()
    if not cleaned:
        raise AegisError(
            status=422,
            title="Resolution required",
            detail=(
                "Transitioning to CANCELLED requires a non-empty resolution "
                "(e.g. WONT_DO, DUPLICATE, OBSOLETE)."
            ),
            error_code="RESOLUTION_REQUIRED",
            error_type=INVALID_TRANSITION_ERROR_TYPE,
        )
    if len(cleaned) > MAX_RESOLUTION_LENGTH:
        raise AegisError(
            status=422,
            title="Invalid resolution",
            detail=f"Resolution must not exceed {MAX_RESOLUTION_LENGTH} characters.",
            error_code="INVALID_RESOLUTION",
            error_type=INVALID_TRANSITION_ERROR_TYPE,
        )
    if cleaned.upper() == "COMPLETED":
        raise AegisError(
            status=422,
            title="Invalid cancellation resolution",
            detail=(
                "CANCELLED tickets cannot use resolution 'COMPLETED'; use WONT_DO, DUPLICATE, or OBSOLETE."
            ),
            error_code="INVALID_RESOLUTION",
            error_type=INVALID_TRANSITION_ERROR_TYPE,
        )
    return cleaned


def _resolve_done_resolution(raw: str | None) -> str:
    if raw is None:
        return "COMPLETED"
    cleaned = raw.strip()
    if not cleaned:
        raise AegisError(
            status=422,
            title="Invalid resolution",
            detail="Resolution cannot be blank when transitioning to DONE.",
            error_code="INVALID_RESOLUTION",
            error_type=INVALID_TRANSITION_ERROR_TYPE,
        )
    if len(cleaned) > MAX_RESOLUTION_LENGTH:
        raise AegisError(
            status=422,
            title="Invalid resolution",
            detail=f"Resolution must not exceed {MAX_RESOLUTION_LENGTH} characters.",
            error_code="INVALID_RESOLUTION",
            error_type=INVALID_TRANSITION_ERROR_TYPE,
        )
    return cleaned


def _is_own_ticket(state: TicketFSMState, actor_id: uuid.UUID) -> bool:
    return actor_id == state.reporter_id or (state.assignee_id is not None and actor_id == state.assignee_id)


def evaluate_transition(
    state: TicketFSMState,
    cmd: TransitionCommand,
    project: ProjectFSMContext,
    *,
    now: datetime | None = None,
) -> TransitionResult:
    """Validate and apply a single ticket lifecycle transition (06-state-and-workflows.md Section 1)."""
    ts = _utc_now(now)
    from_status = state.status_key.strip().upper()
    to_status = cmd.to_status.strip().upper()

    if state.deleted:
        raise AegisError(
            status=422,
            title="Ticket is deleted",
            detail="Cannot transition a soft-deleted ticket.",
            error_code="TICKET_DELETED",
            error_type=INVALID_TRANSITION_ERROR_TYPE,
        )

    if project.project_status != "ACTIVE":
        raise AegisError(
            status=409,
            title="Project is archived",
            detail="Archived projects are read-only until unarchived by an ORG_ADMIN.",
            error_code="PROJECT_ARCHIVED",
        )

    if from_status not in CANONICAL_STATUS_SET:
        raise AegisError(
            status=422,
            title="Invalid current status",
            detail=f"Unknown current ticket status: {from_status}.",
            error_code="INVALID_STATUS",
            error_type=INVALID_TRANSITION_ERROR_TYPE,
        )

    if to_status not in CANONICAL_STATUS_SET:
        raise AegisError(
            status=422,
            title="Invalid target status",
            detail=f"Unknown target ticket status: {to_status}.",
            error_code="INVALID_STATUS",
            error_type=INVALID_TRANSITION_ERROR_TYPE,
        )

    if cmd.actor_role not in CONTRIB_PLUS:
        raise AegisError(
            status=403,
            title="Insufficient project permissions",
            detail=f"Project role {cmd.actor_role} cannot transition tickets.",
            error_code="FORBIDDEN",
        )

    if from_status == to_status:
        raise AegisError(
            status=422,
            title="Invalid ticket transition",
            detail=f"Ticket is already in status {to_status}.",
            error_code="INVALID_TRANSITION",
            error_type=INVALID_TRANSITION_ERROR_TYPE,
        )

    actor_role = cmd.actor_role
    edge = (from_status, to_status)

    next_assignee = state.assignee_id
    next_blocker_reason: str | None = None
    next_resolution: str | None = None
    next_started_at = state.started_at
    next_completed_at: datetime | None = None
    next_blocked_since: datetime | None = None
    next_blocked_duration = state.blocked_duration_sec
    blocked_delta = 0
    auto_assigned = False
    used_fast_close = False
    used_subtask_override = False
    audit_action = "ticket.transitioned"
    warnings: list[str] = []
    recorded_reason = _clean_optional_reason(cmd.reason)

    def _accumulate_blocked() -> None:
        nonlocal blocked_delta, next_blocked_duration
        if state.blocked_since is not None:
            since_utc = _utc_now(state.blocked_since)
            blocked_delta = max(0, int((ts - since_utc).total_seconds()))
            next_blocked_duration = state.blocked_duration_sec + blocked_delta

    def _enter_in_progress() -> None:
        nonlocal next_assignee, next_started_at, auto_assigned
        if next_assignee is None:
            next_assignee = cmd.actor_id
            auto_assigned = True
        if next_started_at is None:
            next_started_at = ts

    def _enter_blocked() -> None:
        nonlocal next_blocker_reason, next_blocked_since
        next_blocker_reason = _require_blocker_reason(cmd.blocker_reason)
        next_blocked_since = ts

    def _check_unfinished_subtasks() -> None:
        nonlocal used_subtask_override
        if cmd.unfinished_subtask_count <= 0:
            return
        if not cmd.override_unfinished_subtasks:
            raise AegisError(
                status=422,
                title="Unfinished subtasks",
                detail=(
                    f"Ticket has {cmd.unfinished_subtask_count} unfinished subtask(s). "
                    "Complete subtasks first or pass override_unfinished_subtasks=true as PROJECT_LEAD+."
                ),
                error_code="UNFINISHED_SUBTASKS",
                error_type=INVALID_TRANSITION_ERROR_TYPE,
                extra={"unfinished_subtask_count": cmd.unfinished_subtask_count},
            )
        if actor_role not in LEAD_PLUS:
            raise AegisError(
                status=403,
                title="Insufficient project permissions",
                detail="Only PROJECT_LEAD or PROJECT_ADMIN can override unfinished subtasks.",
                error_code="FORBIDDEN",
            )
        used_subtask_override = True
        warnings.append(
            f"Ticket closed with {cmd.unfinished_subtask_count} unfinished subtask(s) via lead override."
        )

    # --- Exhaustive Transition Matrix (06-state-and-workflows.md Section 1.2 & 1.3) ---

    if edge == ("BACKLOG", "TODO"):
        pass

    elif edge == ("BACKLOG", "IN_PROGRESS"):
        _enter_in_progress()

    elif edge == ("BACKLOG", "CANCELLED"):
        if actor_role not in LEAD_PLUS and not _is_own_ticket(state, cmd.actor_id):
            raise AegisError(
                status=403,
                title="Transition forbidden",
                detail="Only PROJECT_LEAD+ or the ticket's reporter/assignee can cancel from BACKLOG.",
                error_code="TRANSITION_FORBIDDEN",
            )
        next_resolution = _require_cancel_resolution(cmd.resolution)

    elif edge in {("BACKLOG", "DONE"), ("TODO", "DONE")}:
        if not cmd.fast_close:
            raise AegisError(
                status=422,
                title="Invalid ticket transition",
                detail=(
                    f"Direct transition from {from_status} to DONE is forbidden; "
                    "pass through IN_PROGRESS or use PROJECT_LEAD fast_close with a reason."
                ),
                error_code="INVALID_TRANSITION",
                error_type=INVALID_TRANSITION_ERROR_TYPE,
            )
        if actor_role not in LEAD_PLUS:
            raise AegisError(
                status=403,
                title="Transition forbidden",
                detail=(
                    f"Only PROJECT_LEAD or PROJECT_ADMIN can fast-close a ticket from {from_status} to DONE."
                ),
                error_code="TRANSITION_FORBIDDEN",
            )
        recorded_reason = _require_reason(cmd.reason, label="fast-close reason")
        next_resolution = _resolve_done_resolution(cmd.resolution)
        _check_unfinished_subtasks()
        used_fast_close = True
        next_completed_at = ts

    elif edge == ("TODO", "BACKLOG"):
        pass

    elif edge == ("TODO", "IN_PROGRESS"):
        _enter_in_progress()

    elif edge == ("TODO", "BLOCKED"):
        _enter_blocked()

    elif edge == ("TODO", "CANCELLED"):
        if actor_role not in LEAD_PLUS and not _is_own_ticket(state, cmd.actor_id):
            raise AegisError(
                status=403,
                title="Transition forbidden",
                detail="Only PROJECT_LEAD+ or the ticket's reporter/assignee can cancel from TODO.",
                error_code="TRANSITION_FORBIDDEN",
            )
        next_resolution = _require_cancel_resolution(cmd.resolution)

    elif edge == ("IN_PROGRESS", "TODO"):
        pass

    elif edge == ("IN_PROGRESS", "BLOCKED"):
        _enter_blocked()

    elif edge == ("IN_PROGRESS", "IN_REVIEW"):
        if "IN_REVIEW" not in project.enabled_statuses:
            raise AegisError(
                status=422,
                title="Status not in workflow",
                detail=f"Status IN_REVIEW is not enabled for template {project.template_type}.",
                error_code="STATUS_NOT_IN_WORKFLOW",
                error_type=INVALID_TRANSITION_ERROR_TYPE,
            )

    elif edge == ("IN_PROGRESS", "QA_READY"):
        if not project.qa_gate_enabled:
            raise AegisError(
                status=422,
                title="QA gate disabled",
                detail="Cannot transition to QA_READY because qa_gate_enabled is false for this project.",
                error_code="QA_GATE_DISABLED",
                error_type=INVALID_TRANSITION_ERROR_TYPE,
            )

    elif edge == ("IN_PROGRESS", "DONE"):
        if project.qa_gate_enabled:
            if actor_role not in LEAD_PLUS:
                raise AegisError(
                    status=403,
                    title="QA gate approval required",
                    detail=(
                        "Direct transition from IN_PROGRESS to DONE is restricted to PROJECT_LEAD "
                        "or PROJECT_ADMIN when QA gate is enabled; move through IN_REVIEW/QA_READY."
                    ),
                    error_code="QA_GATE_REQUIRED",
                    error_type=INVALID_TRANSITION_ERROR_TYPE,
                )
        elif project.template_type == "DESIGN_REVIEW" and actor_role not in LEAD_PLUS:
            raise AegisError(
                status=403,
                title="Transition forbidden",
                detail=(
                    "Direct IN_PROGRESS to DONE on DESIGN_REVIEW projects requires "
                    "PROJECT_LEAD or PROJECT_ADMIN; move through IN_REVIEW first."
                ),
                error_code="TRANSITION_FORBIDDEN",
            )
        next_resolution = _resolve_done_resolution(cmd.resolution)
        _check_unfinished_subtasks()
        next_completed_at = ts

    elif edge == ("IN_PROGRESS", "CANCELLED"):
        if actor_role not in LEAD_PLUS:
            raise AegisError(
                status=403,
                title="Transition forbidden",
                detail="Only PROJECT_LEAD or PROJECT_ADMIN can cancel an IN_PROGRESS ticket.",
                error_code="TRANSITION_FORBIDDEN",
            )
        next_resolution = _require_cancel_resolution(cmd.resolution)

    elif edge == ("BLOCKED", "IN_PROGRESS"):
        _accumulate_blocked()
        _enter_in_progress()

    elif edge == ("BLOCKED", "TODO"):
        _accumulate_blocked()

    elif edge == ("BLOCKED", "CANCELLED"):
        if actor_role not in LEAD_PLUS:
            raise AegisError(
                status=403,
                title="Transition forbidden",
                detail="Only PROJECT_LEAD or PROJECT_ADMIN can cancel a BLOCKED ticket.",
                error_code="TRANSITION_FORBIDDEN",
            )
        next_resolution = _require_cancel_resolution(cmd.resolution)
        _accumulate_blocked()

    elif edge == ("IN_REVIEW", "IN_PROGRESS"):
        if actor_role == "QA_REVIEWER":
            recorded_reason = _require_reason(cmd.reason, label="QA rejection reason")

    elif edge == ("IN_REVIEW", "QA_READY"):
        if not project.qa_gate_enabled:
            raise AegisError(
                status=422,
                title="QA gate disabled",
                detail="Cannot transition to QA_READY because qa_gate_enabled is false for this project.",
                error_code="QA_GATE_DISABLED",
                error_type=INVALID_TRANSITION_ERROR_TYPE,
            )

    elif edge == ("IN_REVIEW", "DONE"):
        if project.qa_gate_enabled and actor_role not in QA_OR_LEAD_PLUS:
            raise AegisError(
                status=403,
                title="QA gate approval required",
                detail=(
                    "Transition from IN_REVIEW to DONE requires QA_REVIEWER, PROJECT_LEAD, "
                    "or PROJECT_ADMIN when QA gate is enabled."
                ),
                error_code="QA_GATE_REQUIRED",
                error_type=INVALID_TRANSITION_ERROR_TYPE,
            )
        next_resolution = _resolve_done_resolution(cmd.resolution)
        _check_unfinished_subtasks()
        next_completed_at = ts

    elif edge == ("QA_READY", "IN_PROGRESS"):
        if actor_role not in QA_OR_LEAD_PLUS:
            raise AegisError(
                status=403,
                title="Transition forbidden",
                detail="Only QA_REVIEWER, PROJECT_LEAD, or PROJECT_ADMIN can reject a QA_READY ticket.",
                error_code="TRANSITION_FORBIDDEN",
            )
        recorded_reason = _require_reason(cmd.reason, label="QA rejection reason")

    elif edge == ("QA_READY", "BLOCKED"):
        if actor_role not in QA_OR_LEAD_PLUS:
            raise AegisError(
                status=403,
                title="Transition forbidden",
                detail="Only QA_REVIEWER, PROJECT_LEAD, or PROJECT_ADMIN can block a QA_READY ticket.",
                error_code="TRANSITION_FORBIDDEN",
            )
        _enter_blocked()

    elif edge == ("QA_READY", "DONE"):
        if actor_role not in QA_OR_LEAD_PLUS:
            raise AegisError(
                status=403,
                title="QA gate approval required",
                detail="Only QA_REVIEWER, PROJECT_LEAD, or PROJECT_ADMIN can approve QA_READY to DONE.",
                error_code="QA_GATE_REQUIRED",
                error_type=INVALID_TRANSITION_ERROR_TYPE,
            )
        next_resolution = _resolve_done_resolution(cmd.resolution)
        _check_unfinished_subtasks()
        next_completed_at = ts

    elif edge in {("DONE", "IN_PROGRESS"), ("DONE", "TODO")}:
        if actor_role not in QA_OR_LEAD_PLUS:
            raise AegisError(
                status=403,
                title="Transition forbidden",
                detail="Only QA_REVIEWER, PROJECT_LEAD, or PROJECT_ADMIN can reopen a DONE ticket.",
                error_code="TRANSITION_FORBIDDEN",
            )
        recorded_reason = _require_reason(cmd.reason, label="reopen reason")
        audit_action = "ticket.reopened"
        if to_status == "IN_PROGRESS":
            _enter_in_progress()

    elif edge in {("CANCELLED", "BACKLOG"), ("CANCELLED", "TODO")}:
        if actor_role not in LEAD_PLUS:
            raise AegisError(
                status=403,
                title="Transition forbidden",
                detail="Only PROJECT_LEAD or PROJECT_ADMIN can reopen a CANCELLED ticket.",
                error_code="TRANSITION_FORBIDDEN",
            )
        recorded_reason = _require_reason(cmd.reason, label="reopen reason")
        audit_action = "ticket.reopened"

    else:
        raise AegisError(
            status=422,
            title="Invalid ticket transition",
            detail=f"Transition from {from_status} to {to_status} is not permitted.",
            error_code="INVALID_TRANSITION",
            error_type=INVALID_TRANSITION_ERROR_TYPE,
        )

    next_state = TicketFSMState(
        status_key=to_status,
        assignee_id=next_assignee,
        reporter_id=state.reporter_id,
        blocker_reason=next_blocker_reason,
        resolution=next_resolution,
        started_at=next_started_at,
        completed_at=next_completed_at,
        blocked_since=next_blocked_since,
        blocked_duration_sec=next_blocked_duration,
        deleted=False,
    )
    return TransitionResult(
        next_state=next_state,
        audit_action=audit_action,
        warnings=tuple(warnings),
        auto_assigned=auto_assigned,
        blocked_delta_sec=blocked_delta,
        reason=recorded_reason,
        used_fast_close=used_fast_close,
        used_subtask_override=used_subtask_override,
    )


def list_allowed_transitions(
    state: TicketFSMState,
    *,
    actor_id: uuid.UUID,
    actor_role: str | None,
    project: ProjectFSMContext,
) -> list[AllowedTransitionOption]:
    """Compute all valid next transitions for the given ticket, actor, and project config."""
    if state.deleted or project.project_status != "ACTIVE" or actor_role not in CONTRIB_PLUS:
        return []

    from_status = state.status_key.strip().upper()
    options: list[AllowedTransitionOption] = []

    for candidate in CANONICAL_STATUSES:
        if candidate == from_status:
            continue

        requires_fast_close = from_status in {"BACKLOG", "TODO"} and candidate == "DONE"
        probe = TransitionCommand(
            to_status=candidate,
            actor_id=actor_id,
            actor_role=actor_role,
            blocker_reason="probe blocker reason",
            resolution="WONT_DO" if candidate == "CANCELLED" else "COMPLETED",
            reason="probe transition reason",
            fast_close=requires_fast_close,
            override_unfinished_subtasks=True,
            unfinished_subtask_count=0,
        )
        try:
            evaluate_transition(state, probe, project)
        except AegisError:
            continue

        requires_blocker = candidate == "BLOCKED"
        requires_resolution = candidate == "CANCELLED"
        requires_reason = (
            requires_fast_close
            or (from_status == "IN_REVIEW" and candidate == "IN_PROGRESS" and actor_role == "QA_REVIEWER")
            or (from_status == "QA_READY" and candidate == "IN_PROGRESS")
            or from_status in {"DONE", "CANCELLED"}
        )
        options.append(
            AllowedTransitionOption(
                to_status=candidate,
                requires_blocker_reason=requires_blocker,
                requires_resolution=requires_resolution,
                requires_reason=requires_reason,
                requires_fast_close=requires_fast_close,
            )
        )

    return options


def compute_lead_time_seconds(created_at: datetime, completed_at: datetime | None) -> int | None:
    """Total lead time in seconds from ticket creation to completion (REQ-043)."""
    if completed_at is None:
        return None
    return max(0, int((_utc_now(completed_at) - _utc_now(created_at)).total_seconds()))


def compute_cycle_time_seconds(started_at: datetime | None, completed_at: datetime | None) -> int | None:
    """Total cycle time in seconds from first IN_PROGRESS to DONE (REQ-043)."""
    if started_at is None or completed_at is None:
        return None
    return max(0, int((_utc_now(completed_at) - _utc_now(started_at)).total_seconds()))


def compute_active_cycle_time_seconds(
    started_at: datetime | None,
    completed_at: datetime | None,
    blocked_duration_sec: int,
) -> int | None:
    """Net active cycle time excluding accumulated blocked duration (REQ-043)."""
    cycle = compute_cycle_time_seconds(started_at, completed_at)
    if cycle is None:
        return None
    return max(0, cycle - max(0, blocked_duration_sec))
