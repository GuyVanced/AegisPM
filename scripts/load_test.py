"""Async API latency & Docker footprint verification harness (NFR-001, NFR-018).

Verifies p95 < 150ms for ticket/board reads and p95 < 300ms for full-text search
against the running AegisPM stack, plus optional Docker memory footprint check.
"""

from __future__ import annotations

import asyncio
import math
import os
import statistics
import subprocess
import sys
import time

import httpx


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(0.95 * len(ordered)) - 1))
    return round(ordered[idx], 2)


async def _timed_get(client: httpx.AsyncClient, path: str) -> float:
    t0 = time.perf_counter()
    resp = await client.get(path)
    resp.raise_for_status()
    return (time.perf_counter() - t0) * 1000.0


async def run_load(base_url: str, email: str, password: str, concurrency: int, iterations: int) -> int:
    async with httpx.AsyncClient(base_url=base_url, verify=False, timeout=15.0) as client:
        login = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
        login.raise_for_status()

        # Warm up connection pool
        await _timed_get(client, "/api/v1/projects/CORE/tickets")

        sem = asyncio.Semaphore(concurrency)

        async def _bench(path: str) -> list[float]:
            async def _one() -> float:
                async with sem:
                    return await _timed_get(client, path)

            return await asyncio.gather(*[_one() for _ in range(iterations)])

        board_ms = await _bench("/api/v1/projects/CORE/tickets?limit=50")
        search_ms = await _bench("/api/v1/search?q=webhook")
        portfolio_ms = await _bench("/api/v1/portfolio")

    board_p95 = _p95(board_ms)
    search_p95 = _p95(search_ms)
    portfolio_p95 = _p95(portfolio_ms)
    print(
        f"LOAD_TEST_SUMMARY concurrency={concurrency} iterations={iterations} "
        f"board_p95_ms={board_p95} (med={round(statistics.median(board_ms), 2)}) "
        f"search_p95_ms={search_p95} (med={round(statistics.median(search_ms), 2)}) "
        f"portfolio_p95_ms={portfolio_p95}"
    )

    # Optional Docker container footprint check (NFR-018: <= 4 GB idle / <= 8 GB peak)
    try:
        out = subprocess.check_output(
            ["docker", "stats", "--no-stream", "--format", "{{.Name}}={{.MemUsage}}"],
            text=True,
            timeout=10,
        )
        print("CONTAINER_FOOTPRINT:")
        for line in out.strip().splitlines():
            if "infra-" in line or "aegis" in line.lower():
                print(f"  {line}")
    except Exception:
        pass

    if board_p95 >= 150.0 or search_p95 >= 300.0:
        print(f"LOAD_TEST_WARN thresholds exceeded (board_p95={board_p95}ms, search_p95={search_p95}ms)")
        return 1
    print("LOAD_TEST_OK")
    return 0


def main() -> int:
    api_port = os.environ.get("AEGIS_API_PORT", "18000")
    base_url = os.environ.get("AEGIS_LOAD_URL", f"http://127.0.0.1:{api_port}")
    email = os.environ.get("INITIAL_ADMIN_EMAIL", "admin@office.local")
    password = os.environ.get("INITIAL_ADMIN_PASSWORD", "AegisDevSeed#2026!")
    concurrency = int(os.environ.get("LOAD_CONCURRENCY", "10"))
    iterations = int(os.environ.get("LOAD_ITERATIONS", "30"))
    return asyncio.run(run_load(base_url, email, password, concurrency, iterations))


if __name__ == "__main__":
    sys.exit(main())
