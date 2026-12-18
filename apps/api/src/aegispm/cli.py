"""AegisPM operational CLI (bootstrap-admin, seed, export-openapi)."""

from __future__ import annotations

import asyncio
import json
import os
import pathlib
import selectors
import sys
from collections.abc import Coroutine
from typing import Annotated, Any

import typer
from sqlalchemy import select

from aegispm.audit.service import record_audit_event
from aegispm.identity.models import Organization
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.main import app as fastapi_app
from aegispm.shared.config import get_settings
from aegispm.shared.db import get_session_factory

app = typer.Typer(name="aegis-cli", no_args_is_help=True)


def _run_async(coro: Coroutine[Any, Any, None]) -> None:
    if sys.platform == "win32":
        asyncio.run(coro, loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()))
    else:
        asyncio.run(coro)


@app.command("bootstrap-admin")
def bootstrap_admin(
    org_name: str = typer.Option("Office Engineering"),
    org_slug: str = typer.Option("office-engineering"),
    timezone: str = typer.Option("Asia/Kathmandu"),
    email: str = typer.Option("admin@office.local"),
    name: str = typer.Option("System Admin"),
    password_env: str = typer.Option("INITIAL_ADMIN_PASSWORD"),
) -> None:
    """Idempotently create the default organization and initial ORG_ADMIN user."""
    password = os.environ.get(password_env, "")
    if len(password) < 12:
        typer.echo(f"ERROR: env var {password_env} must be set and >= 12 characters", err=True)
        raise typer.Exit(code=1)

    async def _run() -> None:
        factory = get_session_factory()
        async with factory() as session:
            res = await ensure_org_and_admin(
                session,
                org_name=org_name,
                org_slug=org_slug,
                timezone=timezone,
                admin_email=email,
                admin_name=name,
                admin_password=password,
            )
            if res.created_admin:
                await record_audit_event(
                    session,
                    org_id=res.org_id,
                    actor_id=res.admin_user_id,
                    action="auth.bootstrap_admin",
                    resource_type="user",
                    resource_id=str(res.admin_user_id),
                    after_json={"email": email.lower(), "global_role": "ORG_ADMIN"},
                )
            await session.commit()
            typer.echo(f"BOOTSTRAP_ADMIN_OK created_org={res.created_org} created_admin={res.created_admin}")

    _run_async(_run())


@app.command("seed")
def seed(profile: str = typer.Option("dev")) -> None:
    """Idempotently seed baseline persona users for dev/ci profiles (M0 scope)."""
    if profile not in {"dev", "ci", "uat", "demo"}:
        typer.echo(f"ERROR: unknown seed profile {profile}", err=True)
        raise typer.Exit(code=1)

    settings = get_settings()
    default_pw = os.environ.get("INITIAL_ADMIN_PASSWORD", "AegisDevSeed#2026!")

    personas = [
        ("pm.sara@office.local", "Sara PM", "ORG_MEMBER", "ACTIVE", "U_SARA_01"),
        ("lead.kenji@office.local", "Kenji Lead", "ORG_MEMBER", "ACTIVE", "U_KENJI_01"),
        ("dev.arjun@office.local", "Arjun Dev", "ORG_MEMBER", "ACTIVE", "U_ARJUN_01"),
        ("dev.maya@office.local", "Maya Dev", "ORG_MEMBER", "ACTIVE", "U_MAYA_01"),
        ("qa.priya@office.local", "Priya QA", "ORG_MEMBER", "ACTIVE", "U_PRIYA_01"),
        ("design.elena@office.local", "Elena Design", "ORG_MEMBER", "ACTIVE", "U_ELENA_01"),
        ("exec.david@office.local", "David Auditor", "ORG_AUDITOR", "ACTIVE", "U_DAVID_01"),
        ("former.alex@office.local", "Alex Former", "ORG_MEMBER", "DEACTIVATED", None),
    ]

    async def _run() -> None:
        factory = get_session_factory()
        async with factory() as session:
            org = await session.scalar(select(Organization).limit(1))
            if org is None:
                res = await ensure_org_and_admin(
                    session,
                    org_name=settings.org_name,
                    org_slug="office-engineering",
                    timezone=settings.org_default_timezone,
                    admin_email=settings.initial_admin_email,
                    admin_name=settings.initial_admin_name,
                    admin_password=default_pw,
                )
                org_id = res.org_id
            else:
                org_id = org.id

            created = 0
            for email, display_name, role, status, slack_id in personas:
                if await ensure_user(
                    session,
                    org_id=org_id,
                    email=email,
                    display_name=display_name,
                    global_role=role,
                    status=status,
                    password=default_pw,
                    timezone=settings.org_default_timezone,
                    slack_user_id=slack_id,
                ):
                    created += 1
            await session.commit()
            typer.echo(f"SEED_OK profile={profile} users_total=9 users_created={created} mode=m0_baseline")

    _run_async(_run())


@app.command("export-openapi")
def export_openapi(
    out: Annotated[pathlib.Path, typer.Option()] = pathlib.Path("contracts/openapi.json"),
) -> None:
    """Export deterministic OpenAPI 3.1 schema JSON."""
    schema = fastapi_app.openapi()
    out.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    out.write_bytes(rendered.encode("utf-8"))
    typer.echo(f"OPENAPI_EXPORTED path={out}")


if __name__ == "__main__":
    sys.exit(app())
