"""Deterministic M2 seed tickets, subtasks, typed links, comments, and watchers."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.identity.models import User
from aegispm.projects.service import get_project_by_key
from aegispm.rbac.schemas import Actor
from aegispm.tickets.collaboration_service import (
    CommentCreateRequest,
    TicketLinkCreateRequest,
    create_ticket_comment,
    create_ticket_link,
    set_ticket_watch,
)
from aegispm.tickets.models import Ticket
from aegispm.tickets.schemas import TicketCreateRequest, TicketTransitionRequest
from aegispm.tickets.service import create_ticket, transition_ticket


def _actor_for(user: User) -> Actor:
    return Actor(
        user_id=user.id,
        org_id=user.org_id,
        email=user.email,
        display_name=user.display_name,
        global_role=user.global_role,
        auth_method="session",
    )


async def _get_ticket(session: AsyncSession, ticket_id: uuid.UUID) -> Ticket:
    ticket = await session.get(Ticket, ticket_id)
    assert ticket is not None
    return ticket


async def seed_m2_tickets_async(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    user_by_email: dict[str, User],
) -> int:
    """Idempotently seed deterministic M2 tickets, subtasks, links, comments, and watchers."""
    created = 0
    today = date.today()

    sara = user_by_email.get("pm.sara@office.local")
    arjun = user_by_email.get("dev.arjun@office.local")
    maya = user_by_email.get("dev.maya@office.local")
    priya = user_by_email.get("qa.priya@office.local")
    elena = user_by_email.get("design.elena@office.local")

    core = await get_project_by_key(session, org_id, "CORE")
    if core is not None and sara is not None and arjun is not None and maya is not None and priya is not None:
        core_count = (
            await session.scalar(select(func.count(Ticket.id)).where(Ticket.project_id == core.id)) or 0
        )
        if core_count == 0:
            sara_actor = _actor_for(sara)
            arjun_actor = _actor_for(arjun)
            maya_actor = _actor_for(maya)
            priya_actor = _actor_for(priya)

            t1_detail = await create_ticket(
                session,
                project=core,
                role="PROJECT_LEAD",
                actor=sara_actor,
                payload=TicketCreateRequest(
                    title="Implement webhook retry queue",
                    description_md="Add exponential backoff delivery queue for billing webhooks.",
                    type="STORY",
                    priority="HIGH",
                    status_key="TODO",
                    assignee_id=arjun.id,
                    story_points=5,
                    due_date=today + timedelta(days=3),
                ),
            )
            t1 = await _get_ticket(session, t1_detail.id)
            await transition_ticket(
                session,
                ticket=t1,
                project=core,
                role="CONTRIBUTOR",
                actor=arjun_actor,
                payload=TicketTransitionRequest(to_status="IN_PROGRESS"),
                if_match=f'"{t1.version}"',
            )
            created += 1

            t2_detail = await create_ticket(
                session,
                project=core,
                role="CONTRIBUTOR",
                actor=arjun_actor,
                payload=TicketCreateRequest(
                    title="Add exponential backoff scheduler",
                    description_md="Compute jittered retry windows for transient 5xx responses.",
                    type="TASK",
                    priority="MEDIUM",
                    status_key="TODO",
                    assignee_id=arjun.id,
                    parent_ticket_id=t1.id,
                    story_points=2,
                    due_date=today + timedelta(days=2),
                ),
            )
            t2 = await _get_ticket(session, t2_detail.id)
            await transition_ticket(
                session,
                ticket=t2,
                project=core,
                role="CONTRIBUTOR",
                actor=arjun_actor,
                payload=TicketTransitionRequest(to_status="IN_PROGRESS"),
                if_match=f'"{t2.version}"',
            )
            created += 1

            t3_detail = await create_ticket(
                session,
                project=core,
                role="PROJECT_LEAD",
                actor=sara_actor,
                payload=TicketCreateRequest(
                    title="Fix duplicate invoice webhook delivery",
                    description_md="Ensure webhook idempotency keys reject duplicate billing dispatches.",
                    type="BUG",
                    priority="URGENT",
                    status_key="TODO",
                    assignee_id=arjun.id,
                    story_points=3,
                    due_date=today - timedelta(days=1),
                ),
            )
            t3 = await _get_ticket(session, t3_detail.id)
            t3_prog = await transition_ticket(
                session,
                ticket=t3,
                project=core,
                role="CONTRIBUTOR",
                actor=arjun_actor,
                payload=TicketTransitionRequest(to_status="IN_PROGRESS"),
                if_match=f'"{t3.version}"',
            )
            t3 = await _get_ticket(session, t3_prog.id)
            await transition_ticket(
                session,
                ticket=t3,
                project=core,
                role="CONTRIBUTOR",
                actor=arjun_actor,
                payload=TicketTransitionRequest(
                    to_status="BLOCKED",
                    blocker_reason="Waiting on staging webhook credentials",
                ),
                if_match=f'"{t3.version}"',
            )
            created += 1

            t4_detail = await create_ticket(
                session,
                project=core,
                role="PROJECT_LEAD",
                actor=sara_actor,
                payload=TicketCreateRequest(
                    title="Add ledger reconciliation endpoint",
                    description_md="Provide daily ledger checksum verification for billing exports.",
                    type="TASK",
                    priority="MEDIUM",
                    status_key="TODO",
                    assignee_id=maya.id,
                    story_points=3,
                    due_date=today + timedelta(days=5),
                ),
            )
            t4 = await _get_ticket(session, t4_detail.id)
            t4_prog = await transition_ticket(
                session,
                ticket=t4,
                project=core,
                role="CONTRIBUTOR",
                actor=maya_actor,
                payload=TicketTransitionRequest(to_status="IN_PROGRESS"),
                if_match=f'"{t4.version}"',
            )
            t4 = await _get_ticket(session, t4_prog.id)
            await transition_ticket(
                session,
                ticket=t4,
                project=core,
                role="CONTRIBUTOR",
                actor=maya_actor,
                payload=TicketTransitionRequest(to_status="IN_REVIEW"),
                if_match=f'"{t4.version}"',
            )
            created += 1

            t1 = await _get_ticket(session, t1_detail.id)
            t3 = await _get_ticket(session, t3_detail.id)
            t4 = await _get_ticket(session, t4_detail.id)

            await create_ticket_link(
                session,
                ticket=t3,
                project=core,
                actor=sara_actor,
                payload=TicketLinkCreateRequest(target_ticket_key=t1_detail.key, link_type="BLOCKS"),
            )
            await set_ticket_watch(session, ticket=t1, project=core, actor=priya_actor, watching=True)
            await set_ticket_watch(session, ticket=t4, project=core, actor=arjun_actor, watching=True)
            await create_ticket_comment(
                session,
                ticket=t3,
                project=core,
                actor=sara_actor,
                payload=CommentCreateRequest(
                    body_md=(
                        "@dev.arjun@office.local staging credentials ticket was escalated; "
                        "please verify idempotency headers once unblocked."
                    )
                ),
            )
            await create_ticket_comment(
                session,
                ticket=t1,
                project=core,
                actor=arjun_actor,
                payload=CommentCreateRequest(
                    body_md="@qa.priya@office.local backoff scheduler subtask is ready for test plan review."
                ),
            )

    des = await get_project_by_key(session, org_id, "DES")
    if des is not None and sara is not None and elena is not None:
        des_count = (
            await session.scalar(select(func.count(Ticket.id)).where(Ticket.project_id == des.id)) or 0
        )
        if des_count == 0:
            t_des = await create_ticket(
                session,
                project=des,
                role="PROJECT_LEAD",
                actor=_actor_for(sara),
                payload=TicketCreateRequest(
                    title="Refresh marketing portal typography tokens",
                    description_md="Audit heading hierarchy and contrast tokens for Q1 portal refresh.",
                    type="DESIGN",
                    priority="HIGH",
                    status_key="TODO",
                    assignee_id=elena.id,
                    due_date=today + timedelta(days=4),
                ),
            )
            des_ticket = await _get_ticket(session, t_des.id)
            await transition_ticket(
                session,
                ticket=des_ticket,
                project=des,
                role="CONTRIBUTOR",
                actor=_actor_for(elena),
                payload=TicketTransitionRequest(to_status="IN_PROGRESS"),
                if_match=f'"{des_ticket.version}"',
            )
            created += 1

    ops = await get_project_by_key(session, org_id, "OPS")
    if ops is not None and maya is not None:
        ops_count = (
            await session.scalar(select(func.count(Ticket.id)).where(Ticket.project_id == ops.id)) or 0
        )
        if ops_count == 0:
            await create_ticket(
                session,
                project=ops,
                role="CONTRIBUTOR",
                actor=_actor_for(maya),
                payload=TicketCreateRequest(
                    title="Provision LAN backup UPS monitoring",
                    description_md="Configure SNMP health checks for server rack UPS units.",
                    type="OPS",
                    priority="MEDIUM",
                    status_key="TODO",
                    assignee_id=maya.id,
                    due_date=today + timedelta(days=7),
                ),
            )
            created += 1

    return created
