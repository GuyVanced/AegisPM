"""Deterministic seed idempotency and cross-project isolation tests (REQ-003, REQ-029)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from aegispm.cli import seed_profile_async
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


def test_seed_idempotency_and_arjun_isolation(client: TestClient) -> None:
    login_ip_limiter.reset()

    async def _seed_twice() -> tuple[tuple[int, int], tuple[int, int]]:
        async with get_session_factory()() as s1:
            r1 = await seed_profile_async(s1, profile="ci")
        async with get_session_factory()() as s2:
            r2 = await seed_profile_async(s2, profile="ci")
        return r1, r2

    _first, second = run_async(_seed_twice())
    assert second == (0, 0), f"Second seed run was not idempotent: {second}"

    # Verify dev.arjun can read CORE but receives 404 for DES
    import os

    pw = os.environ.get("INITIAL_ADMIN_PASSWORD", "AegisDevSeed#2026!")
    login = client.post("/api/v1/auth/login", json={"email": "dev.arjun@office.local", "password": pw})
    assert login.status_code == 200
    assert client.get("/api/v1/projects/CORE").status_code == 200
    assert client.get("/api/v1/projects/DES").status_code == 404

    # Verify M2 deterministic seed tickets, subtasks, links, comments, My Work & Notifications
    core_tickets = client.get("/api/v1/projects/CORE/tickets")
    assert core_tickets.status_code == 200
    assert core_tickets.json()["total_count"] == 4

    # Cross-project ticket isolation: DES-1 must return 404 for dev.arjun
    assert client.get("/api/v1/tickets/DES-1").status_code == 404

    my_work = client.get("/api/v1/my-work")
    assert my_work.status_code == 200
    mw_data = my_work.json()
    assert len(mw_data["urgent_or_blocked"]) >= 1
    assert len(mw_data["assigned_active"]) >= 1
    assert len(mw_data["watched"]) >= 1

    inbox = client.get("/api/v1/notifications")
    assert inbox.status_code == 200
    assert inbox.json()["unread_count"] >= 1
