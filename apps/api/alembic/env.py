"""Alembic migration environment (async psycopg3)."""

from __future__ import annotations

import asyncio
import selectors
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

# Import all M0+M1+M2+M3+M4 ORM models so Base.metadata is complete for alembic check
from aegispm.attachments.models import Attachment, FileBlob  # noqa: F401
from aegispm.audit.models import AuditEvent  # noqa: F401
from aegispm.identity.models import (  # noqa: F401
    ApiToken,
    OneTimeToken,
    Organization,
    User,
    UserIdentity,
    UserSession,
)
from aegispm.notifications.models import (  # noqa: F401
    InAppNotification,
    NotificationDelivery,
    NotificationOutbox,
    NotificationRule,
    ProjectSlackBinding,
)
from aegispm.projects.models import FeatureFlag, Label, Project  # noqa: F401
from aegispm.rbac.models import ProjectMembership  # noqa: F401
from aegispm.reports.models import DailyBurndownPoint, SprintReportSnapshot  # noqa: F401
from aegispm.shared.config import get_settings
from aegispm.shared.db import Base
from aegispm.shared.models import AppError, IdempotencyKey, SystemMaintenanceRun  # noqa: F401
from aegispm.sprints.models import Sprint, SprintScopeEvent  # noqa: F401
from aegispm.tickets.models import (  # noqa: F401
    Comment,
    ProjectCounter,
    SavedView,
    Ticket,
    TicketLabel,
    TicketLink,
    TicketWatcher,
)
from aegispm.workflows.models import (  # noqa: F401
    WorkflowConfig,
    WorkflowStatus,
    WorkflowTransition,
)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> str:
    return get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    cfg_section = config.get_section(config.config_ini_section, {})
    cfg_section["sqlalchemy.url"] = _database_url()
    connectable = async_engine_from_config(
        cfg_section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    if sys.platform == "win32":
        asyncio.run(
            run_async_migrations(),
            loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()),
        )
    else:
        asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
