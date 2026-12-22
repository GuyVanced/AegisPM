"""AegisPM operational CLI (bootstrap-admin, seed, demo-project, export-openapi)."""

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
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.diagnostics.cli_commands import register_diagnostics_commands
from aegispm.identity.models import Organization, User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.imports.cli_commands import register_import_commands
from aegispm.main import app as fastapi_app
from aegispm.projects.models import Label
from aegispm.projects.service import create_project, get_project_by_key
from aegispm.rbac.models import ProjectMembership
from aegispm.seed_m2 import seed_m2_tickets_async
from aegispm.seed_m3 import seed_m3_sprints_async
from aegispm.seed_m4 import seed_m4_reports_async
from aegispm.shared.config import get_settings
from aegispm.shared.db import get_session_factory

app = typer.Typer(name="aegis-cli", no_args_is_help=True)
register_import_commands(app)
register_diagnostics_commands(app)


def _run_async(coro: Coroutine[Any, Any, None]) -> None:
    if sys.platform == "win32":
        asyncio.run(coro, loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()))
    else:
        asyncio.run(coro)


async def _ensure_membership(session: AsyncSession, project_id: Any, user_id: Any, role: str) -> None:
    existing = await session.scalar(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == user_id,
        )
    )
    if existing is None:
        session.add(ProjectMembership(project_id=project_id, user_id=user_id, role=role))


async def _ensure_label(session: AsyncSession, project_id: Any, name: str, color_token: str) -> None:
    existing = await session.scalar(select(Label).where(Label.project_id == project_id, Label.name == name))
    if existing is None:
        session.add(Label(project_id=project_id, name=name, color_token=color_token))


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


async def seed_profile_async(session: AsyncSession, profile: str = "dev") -> tuple[int, int]:
    """Idempotently seed 9 personas and 3 isolated projects (CORE, DES, OPS)."""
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
        admin_id = res.admin_user_id
    else:
        org_id = org.id
        admin_u = await session.scalar(
            select(User).where(User.org_id == org_id, User.global_role == "ORG_ADMIN").limit(1)
        )
        assert admin_u is not None
        admin_id = admin_u.id

    users_created = 0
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
            users_created += 1
    await session.flush()

    user_by_email: dict[str, User] = {}
    for u in (await session.scalars(select(User).where(User.org_id == org_id))).all():
        user_by_email[u.email.lower()] = u

    project_specs = [
        (
            "CORE",
            "Internal Billing Platform",
            "Core billing APIs, webhook reliability, and ledger reporting.",
            "SOFTWARE_SCRUM",
            [
                ("pm.sara@office.local", "PROJECT_LEAD"),
                ("lead.kenji@office.local", "PROJECT_LEAD"),
                ("dev.arjun@office.local", "CONTRIBUTOR"),
                ("dev.maya@office.local", "CONTRIBUTOR"),
                ("qa.priya@office.local", "QA_REVIEWER"),
            ],
            [("backend", "cobalt"), ("payments", "amber"), ("qa-blocked", "crimson")],
        ),
        (
            "DES",
            "Q1 Brand & Portal Refresh",
            "Design system refresh and marketing portal assets (isolated from CORE devs).",
            "DESIGN_REVIEW",
            [
                ("pm.sara@office.local", "PROJECT_LEAD"),
                ("design.elena@office.local", "CONTRIBUTOR"),
            ],
            [("figma", "sky"), ("brand", "slate")],
        ),
        (
            "OPS",
            "Office IT & Infrastructure",
            "Internal IT provisioning, LAN security, and hardware requests.",
            "GENERAL_OPS",
            [
                ("dev.maya@office.local", "CONTRIBUTOR"),
            ],
            [("hardware", "slate"), ("urgent-it", "amber")],
        ),
    ]

    projects_created = 0
    for key, name, desc, tpl, memberships, labels in project_specs:
        proj = await get_project_by_key(session, org_id, key)
        if proj is None:
            proj = await create_project(
                session,
                org_id=org_id,
                creator_id=admin_id,
                key=key,
                name=name,
                description=desc,
                template_type=tpl,
                auditor_visible=(key != "DES"),
            )
            projects_created += 1
        for em, role in memberships:
            member_u = user_by_email.get(em.lower())
            if member_u is not None:
                await _ensure_membership(session, proj.id, member_u.id, role)
        for lname, ctoken in labels:
            await _ensure_label(session, proj.id, lname, ctoken)

    await seed_m2_tickets_async(session, org_id=org_id, user_by_email=user_by_email)
    await seed_m3_sprints_async(session, org_id=org_id, user_by_email=user_by_email)
    await seed_m4_reports_async(session, org_id=org_id)
    await session.commit()
    return users_created, projects_created


@app.command("seed")
def seed(profile: str = typer.Option("dev")) -> None:
    """Idempotently seed baseline persona users and isolated CORE/DES/OPS projects."""
    if profile not in {"dev", "ci", "uat", "demo"}:
        typer.echo(f"ERROR: unknown seed profile {profile}", err=True)
        raise typer.Exit(code=1)

    async def _run() -> None:
        factory = get_session_factory()
        async with factory() as session:
            u_created, p_created = await seed_profile_async(session, profile=profile)
            typer.echo(
                f"SEED_OK profile={profile} users_total=9 users_created={u_created} "
                f"projects_total=3 projects_created={p_created}"
            )

    _run_async(_run())


@app.command("demo-project")
def demo_project(
    install: bool = typer.Option(False, "--install"),
    remove: bool = typer.Option(False, "--remove"),
) -> None:
    """Install or remove the optional DEMO sample project (REQ-029)."""
    if install == remove:
        typer.echo("ERROR: specify exactly one of --install or --remove", err=True)
        raise typer.Exit(code=1)

    async def _run() -> None:
        factory = get_session_factory()
        async with factory() as session:
            org = await session.scalar(select(Organization).limit(1))
            if org is None:
                typer.echo("ERROR: organization not initialized", err=True)
                raise typer.Exit(code=1)
            existing = await get_project_by_key(session, org.id, "DEMO")
            if install:
                if existing is None:
                    admin_u = await session.scalar(
                        select(User).where(User.org_id == org.id, User.global_role == "ORG_ADMIN").limit(1)
                    )
                    assert admin_u is not None
                    await create_project(
                        session,
                        org_id=org.id,
                        creator_id=admin_u.id,
                        key="DEMO",
                        name="Sample Onboarding Project",
                        description="Removable sample workspace for onboarding.",
                        template_type="SOFTWARE_KANBAN",
                        is_demo=True,
                    )
                    await session.commit()
                typer.echo("DEMO_PROJECT_INSTALLED key=DEMO")
            else:
                if existing is not None:
                    await session.delete(existing)
                    await session.commit()
                typer.echo("DEMO_PROJECT_REMOVED key=DEMO")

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
