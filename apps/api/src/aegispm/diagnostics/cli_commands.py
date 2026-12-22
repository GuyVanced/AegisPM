"""CLI command for backup/restore/deploy scripts to record runs in system_maintenance_runs."""

from __future__ import annotations

import asyncio
import json
import selectors
import sys
from collections.abc import Coroutine
from typing import Annotated, Any

import typer

from aegispm.diagnostics.service import record_maintenance_run
from aegispm.shared.db import get_session_factory


def _run_async(coro: Coroutine[Any, Any, None]) -> None:
    if sys.platform == "win32":
        asyncio.run(coro, loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()))
    else:
        asyncio.run(coro)


def register_diagnostics_commands(app: typer.Typer) -> None:
    @app.command("record-maintenance")
    def record_maintenance(
        run_type: Annotated[
            str, typer.Option("--type", help="BACKUP | RESTORE_VERIFY | DEPLOY | ROLLBACK")
        ],
        status: Annotated[str, typer.Option("--status", help="RUNNING | SUCCESS | FAILED")],
        label: Annotated[str | None, typer.Option("--label")] = None,
        artifact_path: Annotated[str | None, typer.Option("--artifact-path")] = None,
        size_bytes: Annotated[int | None, typer.Option("--size-bytes")] = None,
        details: Annotated[str, typer.Option("--details")] = "{}",
    ) -> None:
        """Record a backup, restore verification, deploy, or rollback event for Admin Diagnostics."""
        if run_type not in {"BACKUP", "RESTORE_VERIFY", "DEPLOY", "ROLLBACK"}:
            typer.echo(f"ERROR: invalid --type '{run_type}'", err=True)
            raise typer.Exit(code=2)
        if status not in {"RUNNING", "SUCCESS", "FAILED"}:
            typer.echo(f"ERROR: invalid --status '{status}'", err=True)
            raise typer.Exit(code=2)
        details_obj = json.loads(details)
        if not isinstance(details_obj, dict):
            typer.echo("ERROR: --details must be a JSON object", err=True)
            raise typer.Exit(code=2)

        async def _run() -> None:
            async with get_session_factory()() as session:
                row = await record_maintenance_run(
                    session,
                    run_type=run_type,
                    status=status,
                    label=label,
                    artifact_path=artifact_path,
                    size_bytes=size_bytes,
                    details=details_obj,
                )
                await session.commit()
                typer.echo(f"MAINTENANCE_RECORDED id={row.id} type={run_type} status={status}")

        _run_async(_run())
