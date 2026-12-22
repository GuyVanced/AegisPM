"""Deterministic M3 seed sprints for CORE (active + planned) and DES Kanban check."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.identity.models import User
from aegispm.projects.service import get_project_by_key
from aegispm.rbac.schemas import Actor
from aegispm.sprints.models import Sprint
from aegispm.sprints.schemas import SprintCreateRequest, SprintStartRequest
from aegispm.sprints.service import assign_tickets_to_sprint, create_sprint, start_sprint
from aegispm.tickets.models import Ticket


def _actor_for(user: User) -> Actor:
    return Actor(
        user_id=user.id,
        org_id=user.org_id,
        email=user.email,
        display_name=user.display_name,
        global_role=user.global_role,
        auth_method="session",
    )


async def seed_m3_sprints_async(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    user_by_email: dict[str, User],
) -> int:
    """Idempotently seed CORE active + planned sprints and ensure DES stays in Kanban mode."""
    created = 0
    today = date.today()
    sara = user_by_email.get("pm.sara@office.local")

    core = await get_project_by_key(session, org_id, "CORE")
    if core is not None and core.sprints_enabled and sara is not None:
        sprint_count = (
            await session.scalar(select(func.count(Sprint.id)).where(Sprint.project_id == core.id)) or 0
        )
        if sprint_count == 0:
            sara_actor = _actor_for(sara)

            sprint_1 = await create_sprint(
                session,
                project=core,
                actor=sara_actor,
                payload=SprintCreateRequest(
                    name="Sprint 1 — Webhook Reliability",
                    goal="Stabilize billing webhooks, unblock staging credentials, and verify retries.",
                    start_date=today - timedelta(days=3),
                    end_date=today + timedelta(days=11),
                    capacity_points=20,
                ),
            )
            created += 1

            # Assign CORE-1 and CORE-3 to the active sprint; leave CORE-4 in Backlog for planning
            core_tickets = list(
                (
                    await session.scalars(
                        select(Ticket)
                        .where(
                            Ticket.project_id == core.id,
                            Ticket.deleted_at.is_(None),
                            Ticket.parent_ticket_id.is_(None),
                        )
                        .order_by(Ticket.ticket_number.asc())
                    )
                ).all()
            )
            active_ticket_ids = [t.id for t in core_tickets[:2]]
            if active_ticket_ids:
                await assign_tickets_to_sprint(
                    session,
                    project=core,
                    sprint_id=sprint_1.id,
                    ticket_ids=active_ticket_ids,
                    actor=sara_actor,
                )

            await start_sprint(
                session,
                project=core,
                sprint_id=sprint_1.id,
                actor=sara_actor,
                payload=SprintStartRequest(
                    start_date=today - timedelta(days=3),
                    end_date=today + timedelta(days=11),
                ),
            )

            await create_sprint(
                session,
                project=core,
                actor=sara_actor,
                payload=SprintCreateRequest(
                    name="Sprint 2 — Ledger Reconciliation",
                    goal="Complete daily ledger reconciliation and billing export verification.",
                    start_date=today + timedelta(days=12),
                    end_date=today + timedelta(days=26),
                    capacity_points=20,
                ),
            )
            created += 1

    # Verify DES remains Kanban-only (sprints_enabled=False, REQ-054)
    des = await get_project_by_key(session, org_id, "DES")
    if des is not None and des.sprints_enabled:
        des.sprints_enabled = False
        await session.flush()

    return created
