"""Public facade re-exporting cohesive ticket domain services."""

from __future__ import annotations

from aegispm.tickets._helpers import allocate_next_ticket_number, rebalance_project_ranks
from aegispm.tickets.bulk_service import bulk_mutate_tickets
from aegispm.tickets.create_delete_service import create_ticket, soft_delete_ticket
from aegispm.tickets.hydration_service import (
    hydrate_ticket_detail,
    hydrate_tickets,
    load_and_authorize_ticket,
)
from aegispm.tickets.query_service import list_project_tickets
from aegispm.tickets.transition_service import get_ticket_allowed_transitions, transition_ticket
from aegispm.tickets.update_service import update_ticket

__all__ = [
    "allocate_next_ticket_number",
    "bulk_mutate_tickets",
    "create_ticket",
    "get_ticket_allowed_transitions",
    "hydrate_ticket_detail",
    "hydrate_tickets",
    "list_project_tickets",
    "load_and_authorize_ticket",
    "rebalance_project_ranks",
    "soft_delete_ticket",
    "transition_ticket",
    "update_ticket",
]
