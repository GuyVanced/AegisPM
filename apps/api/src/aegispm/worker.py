"""Background worker entrypoint (heartbeat, burndown snapshotter, transactional outbox worker)."""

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

from aegispm.diagnostics.service import upsert_worker_heartbeat
from aegispm.notifications.outbox_worker import OutboxWorker
from aegispm.reports.burndown_service import capture_all_active_sprint_burndowns
from aegispm.shared.config import get_settings
from aegispm.shared.db import get_session_factory
from aegispm.shared.logging import configure_logging

configure_logging()
log = structlog.get_logger(__name__)
HEARTBEAT_PATH = pathlib.Path(tempfile.gettempdir()) / "aegis_worker_heartbeat"


def _write_heartbeat() -> None:
    HEARTBEAT_PATH.write_text(str(time.time()), encoding="utf-8")


async def _heartbeat_loop(stop_event: asyncio.Event) -> None:
    settings = get_settings()
    tick = 0
    while not stop_event.is_set():
        await asyncio.to_thread(_write_heartbeat)
        if tick % 2 == 0:
            try:
                async with get_session_factory()() as session:
                    await upsert_worker_heartbeat(
                        session,
                        details={"slack_mode": settings.slack_mode, "version": settings.app_version},
                    )
                    await session.commit()
            except Exception as exc:
                log.warning("worker_db_heartbeat_failed", error=str(exc))
        tick += 1
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop_event.wait(), timeout=5.0)


async def _burndown_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            async with get_session_factory()() as session:
                captured = await capture_all_active_sprint_burndowns(session)
                await session.commit()
                if captured:
                    log.info("daily_burndown_captured", sprint_count=captured)
        except Exception as exc:
            log.warning("daily_burndown_capture_failed", error=str(exc))
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop_event.wait(), timeout=1800.0)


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
        _burndown_loop(stop_event),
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
