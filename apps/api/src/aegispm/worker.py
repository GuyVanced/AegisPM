"""Background worker entrypoint (heartbeat, outbox loop placeholder, Slack Socket probe)."""

from __future__ import annotations

import asyncio
import contextlib
import pathlib
import signal
import tempfile
import time

import httpx
import structlog

from aegispm.shared.config import get_settings
from aegispm.shared.logging import configure_logging

configure_logging()
log = structlog.get_logger(__name__)
HEARTBEAT_PATH = pathlib.Path(tempfile.gettempdir()) / "aegis_worker_heartbeat"


def _write_heartbeat() -> None:
    HEARTBEAT_PATH.write_text(str(time.time()), encoding="utf-8")


async def _run_worker() -> None:
    settings = get_settings()
    stop_event = asyncio.Event()

    def _handle_signal() -> None:
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, _handle_signal)

    log.info("worker_started", slack_mode=settings.slack_mode)
    while not stop_event.is_set():
        await asyncio.to_thread(_write_heartbeat)
        if settings.slack_mode == "fake":
            try:
                async with httpx.AsyncClient(timeout=3.0) as client:
                    resp = await client.get(f"{settings.slack_api_base_url}/auth.test")
                    if resp.status_code != 200:
                        log.warning("fake_slack_probe_non_200", status_code=resp.status_code)
            except Exception as exc:
                log.warning("fake_slack_probe_failed", error=str(exc))
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=5.0)
        except TimeoutError:
            continue

    log.info("worker_stopped")


def main() -> None:
    asyncio.run(_run_worker())


if __name__ == "__main__":
    main()
