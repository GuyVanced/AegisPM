"""Background worker entrypoint (heartbeat, transactional outbox worker, Slack Socket Mode)."""

from __future__ import annotations

import asyncio
import contextlib
import pathlib
import selectors
import signal
import sys
import tempfile
import time

import structlog

from aegispm.notifications.outbox_worker import OutboxWorker
from aegispm.shared.config import get_settings
from aegispm.shared.logging import configure_logging

configure_logging()
log = structlog.get_logger(__name__)
HEARTBEAT_PATH = pathlib.Path(tempfile.gettempdir()) / "aegis_worker_heartbeat"


def _write_heartbeat() -> None:
    HEARTBEAT_PATH.write_text(str(time.time()), encoding="utf-8")


async def _heartbeat_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        await asyncio.to_thread(_write_heartbeat)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop_event.wait(), timeout=5.0)


async def _run_worker() -> None:
    settings = get_settings()
    stop_event = asyncio.Event()

    def _handle_signal() -> None:
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, _handle_signal)

    worker = OutboxWorker()
    log.info("worker_started", slack_mode=settings.slack_mode)
    await asyncio.gather(
        _heartbeat_loop(stop_event),
        worker.run_forever(stop_event),
    )
    log.info("worker_stopped")


def main() -> None:
    if sys.platform == "win32":
        asyncio.run(
            _run_worker(),
            loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()),
        )
    else:
        asyncio.run(_run_worker())


if __name__ == "__main__":
    main()
