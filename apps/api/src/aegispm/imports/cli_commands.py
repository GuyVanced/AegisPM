"""Typer CLI command for idempotent CSV / Jira CSV / Trello JSON imports (`aegis-cli import`)."""

from __future__ import annotations

import asyncio
import json
import pathlib
import selectors
import sys
from collections.abc import Coroutine
from typing import Annotated, Any

import typer
from sqlalchemy import select

from aegispm.identity.models import Organization, User
from aegispm.imports.schemas import ImportFormat, ImportRequest
from aegispm.imports.service import dry_run_import, execute_import
from aegispm.projects.service import get_project_by_key
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_session_factory


def _run_async(coro: Coroutine[Any, Any, None]) -> None:
    if sys.platform == "win32":
        asyncio.run(coro, loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()))
    else:
        asyncio.run(coro)


def register_import_commands(app: typer.Typer) -> None:
    @app.command("import")
    def import_backlog(
        project: Annotated[str, typer.Option("--project", help="Target project key (e.g. CORE)")],
        file: Annotated[pathlib.Path, typer.Option("--file", exists=True, readable=True)],
        fmt: Annotated[
            str, typer.Option("--format", help="aegis-csv | jira-csv | trello-json")
        ] = "aegis-csv",
        status_map: Annotated[
            pathlib.Path | None, typer.Option("--status-map", exists=True, readable=True)
        ] = None,
        dry_run: Annotated[
            bool, typer.Option("--dry-run", help="Validate without mutating database")
        ] = False,
        execute: Annotated[bool, typer.Option("--execute", help="Execute idempotent import")] = False,
    ) -> None:
        """Validate or execute a backlog import from CSV, Jira CSV, or Trello JSON."""
        if fmt not in ("aegis-csv", "jira-csv", "trello-json"):
            typer.echo(f"ERROR: unsupported format '{fmt}'", err=True)
            raise typer.Exit(code=2)
        if dry_run == execute:
            typer.echo("ERROR: specify exactly one of --dry-run or --execute", err=True)
            raise typer.Exit(code=2)

        raw_content = file.read_text(encoding="utf-8")
        s_map: dict[str, str] = {}
        if status_map is not None:
            parsed_map = json.loads(status_map.read_text(encoding="utf-8"))
            if not isinstance(parsed_map, dict):
                typer.echo("ERROR: --status-map must contain a JSON object", err=True)
                raise typer.Exit(code=2)
            s_map = {str(k): str(v) for k, v in parsed_map.items()}

        import_fmt: ImportFormat = fmt  # type: ignore[assignment]
        req = ImportRequest(format=import_fmt, content=raw_content, status_map=s_map)

        async def _run() -> None:
            async with get_session_factory()() as session:
                org = await session.scalar(select(Organization).limit(1))
                if org is None:
                    typer.echo("ERROR: organization not bootstrapped", err=True)
                    raise typer.Exit(code=1)
                proj = await get_project_by_key(session, org.id, project.upper())
                if proj is None:
                    typer.echo(f"ERROR: project '{project}' not found", err=True)
                    raise typer.Exit(code=1)
                admin = await session.scalar(
                    select(User).where(User.org_id == org.id, User.global_role == "ORG_ADMIN").limit(1)
                )
                if admin is None:
                    typer.echo("ERROR: ORG_ADMIN user not found", err=True)
                    raise typer.Exit(code=1)

                if dry_run:
                    res = await dry_run_import(session, project=proj, payload=req)
                    typer.echo(res.model_dump_json(indent=2))
                    if res.error_count > 0:
                        raise typer.Exit(code=1)
                    return

                actor = Actor(
                    user_id=admin.id,
                    org_id=org.id,
                    email=admin.email,
                    display_name=admin.display_name,
                    global_role=admin.global_role,
                    auth_method="session",
                )
                exec_res = await execute_import(session, project=proj, actor=actor, payload=req)
                typer.echo(exec_res.model_dump_json(indent=2))

        _run_async(_run())
