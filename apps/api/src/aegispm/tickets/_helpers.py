"""Internal shared helpers for ticket domain services (keys, LexoRank, cursors, watchers)."""

from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import case, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.shared.errors import AegisError
from aegispm.shared.lexorank import rank_between, rebalance_ranks
from aegispm.tickets.models import Ticket, TicketWatcher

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


async def _ensure_watcher(session: AsyncSession, ticket_id: uuid.UUID, user_id: uuid.UUID) -> None:
    await session.execute(
        pg_insert(TicketWatcher)
        .values(ticket_id=ticket_id, user_id=user_id)
        .on_conflict_do_nothing(index_elements=["ticket_id", "user_id"])
    )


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
