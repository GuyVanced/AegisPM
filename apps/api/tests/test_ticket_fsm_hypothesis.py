"""Hypothesis 50-step stateful & sequence fuzzing for Ticket Lifecycle FSM invariants (REQ-038, REQ-043)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, rule

from aegispm.shared.errors import AegisError
from aegispm.tickets.fsm import (
    CANONICAL_STATUS_SET,
    CANONICAL_STATUSES,
    ProjectFSMContext,
    TicketFSMState,
    TransitionCommand,
    compute_active_cycle_time_seconds,
    compute_cycle_time_seconds,
    evaluate_transition,
    list_allowed_transitions,
)

ALL_ROLES = ("PROJECT_ADMIN", "PROJECT_LEAD", "QA_REVIEWER", "CONTRIBUTOR", "VIEWER", None)
TEMPLATES: dict[str, frozenset[str]] = {
    "SOFTWARE_SCRUM": frozenset(CANONICAL_STATUSES),
    "SOFTWARE_KANBAN": frozenset(
        {"BACKLOG", "TODO", "IN_PROGRESS", "BLOCKED", "IN_REVIEW", "DONE", "CANCELLED"}
    ),
    "DESIGN_REVIEW": frozenset(
        {"BACKLOG", "TODO", "IN_PROGRESS", "BLOCKED", "IN_REVIEW", "DONE", "CANCELLED"}
    ),
    "GENERAL_OPS": frozenset({"BACKLOG", "TODO", "IN_PROGRESS", "BLOCKED", "DONE", "CANCELLED"}),
}

ACTOR_REPORTER = uuid.UUID("00000000-0000-7000-8000-000000000001")
ACTOR_PEER = uuid.UUID("00000000-0000-7000-8000-000000000002")
ACTOR_QA = uuid.UUID("00000000-0000-7000-8000-000000000003")
ACTOR_LEAD = uuid.UUID("00000000-0000-7000-8000-000000000004")
ACTOR_POOL = (ACTOR_REPORTER, ACTOR_PEER, ACTOR_QA, ACTOR_LEAD)

OPTIONAL_REASON_ST = st.one_of(
    st.none(),
    st.just(""),
    st.just("   "),
    st.just("abc"),
    st.just("Valid transition reason details"),
)
OPTIONAL_RESOLUTION_ST = st.one_of(
    st.none(),
    st.just(""),
    st.just("   "),
    st.just("COMPLETED"),
    st.just("WONT_DO"),
    st.just("DUPLICATE"),
    st.just("OBSOLETE"),
)


def _assert_ticket_invariants(
    state: TicketFSMState,
    *,
    first_started_at: datetime | None,
    min_blocked_duration: int,
) -> None:
    assert state.status_key in CANONICAL_STATUS_SET
    assert state.blocked_duration_sec >= 0
    assert state.blocked_duration_sec >= min_blocked_duration

    if state.status_key == "BLOCKED":
        assert state.blocked_since is not None
        assert state.blocker_reason is not None and len(state.blocker_reason.strip()) >= 5
    else:
        assert state.blocked_since is None
        assert state.blocker_reason is None

    if first_started_at is not None:
        assert state.started_at == first_started_at
    if state.status_key == "IN_PROGRESS":
        assert state.started_at is not None

    if state.status_key == "DONE":
        assert state.completed_at is not None
        assert state.resolution is not None and len(state.resolution.strip()) >= 1
        if state.started_at is not None:
            assert state.completed_at >= state.started_at
            cycle = compute_cycle_time_seconds(state.started_at, state.completed_at)
            active = compute_active_cycle_time_seconds(
                state.started_at, state.completed_at, state.blocked_duration_sec
            )
            assert cycle is not None and cycle >= 0
            assert active is not None and 0 <= active <= cycle
    else:
        assert state.completed_at is None

    if state.status_key == "CANCELLED":
        assert state.resolution is not None
        assert len(state.resolution.strip()) >= 1
        assert state.resolution.upper() != "COMPLETED"

    if state.status_key not in {"DONE", "CANCELLED"}:
        assert state.resolution is None


class TicketLifecycleStateMachine(RuleBasedStateMachine):
    """50-step stateful Hypothesis machine fuzzing roles, transitions, toggles, and time."""

    def __init__(self) -> None:
        super().__init__()
        self.state = TicketFSMState(
            status_key="BACKLOG",
            assignee_id=None,
            reporter_id=ACTOR_REPORTER,
        )
        self.project = ProjectFSMContext(
            project_status="ACTIVE",
            template_type="SOFTWARE_SCRUM",
            qa_gate_enabled=True,
            enabled_statuses=TEMPLATES["SOFTWARE_SCRUM"],
        )
        self.now = datetime(2026, 12, 20, 8, 0, tzinfo=UTC)
        self.first_started_at: datetime | None = None
        self.prev_blocked_duration: int = 0

    @initialize(
        template_type=st.sampled_from(tuple(TEMPLATES.keys())),
        qa_gate_enabled=st.booleans(),
        initial_status=st.sampled_from(("BACKLOG", "TODO")),
        initial_assignee=st.sampled_from((None, ACTOR_REPORTER, ACTOR_PEER)),
    )
    def init_ticket(
        self,
        template_type: str,
        qa_gate_enabled: bool,
        initial_status: str,
        initial_assignee: uuid.UUID | None,
    ) -> None:
        self.state = TicketFSMState(
            status_key=initial_status,
            assignee_id=initial_assignee,
            reporter_id=ACTOR_REPORTER,
        )
        self.project = ProjectFSMContext(
            project_status="ACTIVE",
            template_type=template_type,
            qa_gate_enabled=qa_gate_enabled,
            enabled_statuses=TEMPLATES[template_type],
        )
        self.now = datetime(2026, 12, 20, 8, 0, tzinfo=UTC)
        self.first_started_at = None
        self.prev_blocked_duration = 0

    @rule(
        to_status=st.sampled_from(CANONICAL_STATUSES),
        actor_id=st.sampled_from(ACTOR_POOL),
        actor_role=st.sampled_from(ALL_ROLES),
        blocker_reason=OPTIONAL_REASON_ST,
        resolution=OPTIONAL_RESOLUTION_ST,
        reason=OPTIONAL_REASON_ST,
        fast_close=st.booleans(),
        override_unfinished_subtasks=st.booleans(),
        unfinished_subtask_count=st.integers(min_value=0, max_value=3),
        delta_seconds=st.integers(min_value=0, max_value=7200),
    )
    def attempt_transition(
        self,
        to_status: str,
        actor_id: uuid.UUID,
        actor_role: str | None,
        blocker_reason: str | None,
        resolution: str | None,
        reason: str | None,
        fast_close: bool,
        override_unfinished_subtasks: bool,
        unfinished_subtask_count: int,
        delta_seconds: int,
    ) -> None:
        self.now = self.now + timedelta(seconds=delta_seconds)
        before = self.state
        cmd = TransitionCommand(
            to_status=to_status,
            actor_id=actor_id,
            actor_role=actor_role,
            blocker_reason=blocker_reason,
            resolution=resolution,
            reason=reason,
            fast_close=fast_close,
            override_unfinished_subtasks=override_unfinished_subtasks,
            unfinished_subtask_count=unfinished_subtask_count,
        )

        try:
            res = evaluate_transition(before, cmd, self.project, now=self.now)
        except AegisError as err:
            assert err.status in {403, 409, 422}
            # Rejected transitions must never mutate state
            assert self.state == before
            return

        # Transition succeeded — verify critical security & domain invariants!
        assert actor_role in {"CONTRIBUTOR", "QA_REVIEWER", "PROJECT_LEAD", "PROJECT_ADMIN"}
        assert self.project.project_status == "ACTIVE"
        assert not before.deleted
        assert before.status_key != to_status

        if self.project.qa_gate_enabled and to_status == "DONE":
            assert actor_role != "CONTRIBUTOR"
            if before.status_key == "IN_PROGRESS":
                assert actor_role in {"PROJECT_LEAD", "PROJECT_ADMIN"}
        if not self.project.qa_gate_enabled:
            assert to_status != "QA_READY"
        if "IN_REVIEW" not in self.project.enabled_statuses:
            assert to_status != "IN_REVIEW"
        if before.status_key in {"BACKLOG", "TODO"} and to_status == "DONE":
            assert fast_close is True
            assert res.used_fast_close is True
            assert actor_role in {"PROJECT_LEAD", "PROJECT_ADMIN"}
        else:
            assert res.used_fast_close is False
        if to_status == "DONE" and unfinished_subtask_count > 0:
            assert res.used_subtask_override is True
            assert actor_role in {"PROJECT_LEAD", "PROJECT_ADMIN"}
        else:
            assert res.used_subtask_override is False
        if before.status_key == "BLOCKED":
            assert before.blocked_since is not None
            expected_delta = max(0, int((self.now - before.blocked_since).total_seconds()))
            assert res.blocked_delta_sec == expected_delta
            assert res.next_state.blocked_duration_sec == before.blocked_duration_sec + expected_delta
        if (
            to_status == "IN_PROGRESS"
            and before.status_key in {"BACKLOG", "TODO", "BLOCKED", "DONE"}
            and before.assignee_id is None
        ):
            assert res.auto_assigned is True
            assert res.next_state.assignee_id == actor_id
        elif before.assignee_id is not None:
            assert res.next_state.assignee_id == before.assignee_id

        self.state = res.next_state
        if self.first_started_at is None and self.state.started_at is not None:
            self.first_started_at = self.state.started_at
        self.prev_blocked_duration = self.state.blocked_duration_sec

    @rule(qa_gate_enabled=st.booleans())
    def toggle_qa_gate(self, qa_gate_enabled: bool) -> None:
        self.project = ProjectFSMContext(
            project_status=self.project.project_status,
            template_type=self.project.template_type,
            qa_gate_enabled=qa_gate_enabled,
            enabled_statuses=self.project.enabled_statuses,
        )

    @rule(archived=st.booleans())
    def toggle_archive(self, archived: bool) -> None:
        self.project = ProjectFSMContext(
            project_status="ARCHIVED" if archived else "ACTIVE",
            template_type=self.project.template_type,
            qa_gate_enabled=self.project.qa_gate_enabled,
            enabled_statuses=self.project.enabled_statuses,
        )

    @invariant()
    def check_state_invariants(self) -> None:
        _assert_ticket_invariants(
            self.state,
            first_started_at=self.first_started_at,
            min_blocked_duration=self.prev_blocked_duration,
        )

    @invariant()
    def check_allowed_transitions_consistency(self) -> None:
        for role in ALL_ROLES:
            options = list_allowed_transitions(
                self.state,
                actor_id=ACTOR_PEER,
                actor_role=role,
                project=self.project,
            )
            if self.project.project_status != "ACTIVE" or role in {"VIEWER", None}:
                assert options == []
                continue
            for opt in options:
                cmd = TransitionCommand(
                    to_status=opt.to_status,
                    actor_id=ACTOR_PEER,
                    actor_role=role,
                    blocker_reason="Sufficient blocker reason" if opt.requires_blocker_reason else None,
                    resolution="WONT_DO" if opt.requires_resolution else None,
                    reason="Sufficient explanation text" if opt.requires_reason else None,
                    fast_close=opt.requires_fast_close,
                )
                result = evaluate_transition(self.state, cmd, self.project, now=self.now)
                assert result.next_state.status_key == opt.to_status


TestTicketLifecycleStateMachine = TicketLifecycleStateMachine.TestCase
TestTicketLifecycleStateMachine.settings = settings(
    max_examples=80,
    stateful_step_count=50,
    deadline=None,
)


@settings(max_examples=60, deadline=None)
@given(
    template_type=st.sampled_from(tuple(TEMPLATES.keys())),
    qa_gate_enabled=st.booleans(),
    steps=st.lists(
        st.tuples(
            st.sampled_from(CANONICAL_STATUSES),
            st.sampled_from(ACTOR_POOL),
            st.sampled_from(ALL_ROLES),
            OPTIONAL_REASON_ST,
            OPTIONAL_RESOLUTION_ST,
            OPTIONAL_REASON_ST,
            st.booleans(),
            st.integers(min_value=0, max_value=3600),
        ),
        min_size=50,
        max_size=50,
    ),
)
def test_hypothesis_50_step_random_transition_sequences_preserve_invariants(
    template_type: str,
    qa_gate_enabled: bool,
    steps: list[tuple[str, uuid.UUID, str | None, str | None, str | None, str | None, bool, int]],
) -> None:
    """Explicit 50-step random role + transition fuzzing across all templates and QA gate modes."""
    state = TicketFSMState(status_key="BACKLOG", assignee_id=None, reporter_id=ACTOR_REPORTER)
    project = ProjectFSMContext(
        project_status="ACTIVE",
        template_type=template_type,
        qa_gate_enabled=qa_gate_enabled,
        enabled_statuses=TEMPLATES[template_type],
    )
    now = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
    first_started_at: datetime | None = None
    prev_blocked_duration = 0

    for to_status, actor_id, role, blocker_reason, resolution, reason, fast_close, delta_sec in steps:
        now = now + timedelta(seconds=delta_sec)
        cmd = TransitionCommand(
            to_status=to_status,
            actor_id=actor_id,
            actor_role=role,
            blocker_reason=blocker_reason,
            resolution=resolution,
            reason=reason,
            fast_close=fast_close,
        )
        try:
            res = evaluate_transition(state, cmd, project, now=now)
        except AegisError as exc:
            assert exc.status in {403, 409, 422}
            continue

        if qa_gate_enabled and to_status == "DONE":
            assert role != "CONTRIBUTOR"
        if not qa_gate_enabled:
            assert to_status != "QA_READY"
        if "IN_REVIEW" not in project.enabled_statuses:
            assert to_status != "IN_REVIEW"

        state = res.next_state
        if first_started_at is None and state.started_at is not None:
            first_started_at = state.started_at
        _assert_ticket_invariants(
            state,
            first_started_at=first_started_at,
            min_blocked_duration=prev_blocked_duration,
        )
        prev_blocked_duration = state.blocked_duration_sec
