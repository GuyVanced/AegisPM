"""UUIDv7 primary key generator for B-tree locality."""

from __future__ import annotations

import uuid

import uuid6


def new_uuid7() -> uuid.UUID:
    """Generate a time-ordered UUIDv7."""
    return uuid6.uuid7()
