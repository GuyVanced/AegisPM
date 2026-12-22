"""FastAPI application entrypoint for AegisPM."""

from __future__ import annotations

import pathlib
import time
from collections.abc import Awaitable, Callable

import structlog
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import text

from aegispm.attachments.router import router as attachments_router
from aegispm.audit.router import router as audit_router
from aegispm.diagnostics.router import router as diagnostics_router
from aegispm.diagnostics.service import get_outbox_counts, record_app_error
from aegispm.identity.admin_router import router as admin_users_router
from aegispm.identity.router import router as auth_router
from aegispm.identity.setup_router import router as setup_router
from aegispm.imports.router import router as imports_router
from aegispm.notifications.router import router as notifications_router
from aegispm.notifications.slack_router import router as slack_router
from aegispm.projects.feature_flags_router import router as feature_flags_router
from aegispm.projects.members_router import router as project_members_router
from aegispm.projects.router import router as projects_router
from aegispm.reports import models as _reports_models  # noqa: F401
from aegispm.reports.router import router as reports_router
from aegispm.shared.config import get_settings
from aegispm.shared.db import get_engine, get_session_factory
from aegispm.shared.errors import register_exception_handlers
from aegispm.shared.ids import new_uuid7
from aegispm.shared.logging import configure_logging
from aegispm.shared.metrics import record_http_request, render_prometheus_metrics
from aegispm.sprints.router import router as sprints_router
from aegispm.tickets.collaboration_router import router as ticket_collaboration_router
from aegispm.tickets.router import router as tickets_router
from aegispm.tickets.search_router import router as ticket_search_router

configure_logging()
log = structlog.get_logger(__name__)

app = FastAPI(
    title="AegisPM API",
    version="0.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)
register_exception_handlers(app)
app.include_router(auth_router)
app.include_router(admin_users_router)
app.include_router(setup_router)
app.include_router(projects_router)
app.include_router(project_members_router)
app.include_router(feature_flags_router)
app.include_router(audit_router)
app.include_router(tickets_router)
app.include_router(ticket_collaboration_router)
app.include_router(ticket_search_router)
app.include_router(attachments_router)
app.include_router(notifications_router)
app.include_router(slack_router)
app.include_router(sprints_router)
app.include_router(reports_router)
app.include_router(imports_router)
app.include_router(diagnostics_router)


class HealthResponse(BaseModel):
    status: str
    version: str


class ReadyResponse(BaseModel):
    status: str
    db: str
    migrations: str
    storage: str
    slack_mode: str


class SetupStatusResponse(BaseModel):
    initialized: bool
    app_name: str


@app.middleware("http")
async def request_context_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    req_id = request.headers.get("X-Request-ID") or f"req_{new_uuid7()}"
    request.state.request_id = req_id
    start = time.perf_counter()
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=req_id, route=request.url.path, method=request.method)
    try:
        response = await call_next(request)
    except Exception as exc:
        elapsed_sec = time.perf_counter() - start
        record_http_request(request.method, 500, elapsed_sec)
        try:
            async with get_session_factory()() as err_session:
                await record_app_error(
                    err_session,
                    route=request.url.path,
                    error_type=type(exc).__name__,
                    message=str(exc),
                    request_id=req_id,
                )
                await err_session.commit()
        except Exception:
            log.warning("app_error_capture_failed", request_id=req_id)
        raise
    elapsed_sec = time.perf_counter() - start
    elapsed_ms = round(elapsed_sec * 1000, 2)
    record_http_request(request.method, response.status_code, elapsed_sec)
    response.headers["X-Request-ID"] = req_id
    log.info("http_request", status_code=response.status_code, duration_ms=elapsed_ms)
    return response


def _expected_alembic_head() -> str | None:
    root = pathlib.Path(__file__).resolve().parents[2]
    ini_path = root / "alembic.ini"
    if not ini_path.is_file():
        return None
    cfg = Config(str(ini_path))
    cfg.set_main_option("script_location", str(root / "alembic"))
    return ScriptDirectory.from_config(cfg).get_current_head()


@app.get("/healthz", response_model=HealthResponse, tags=["system"])
async def healthz() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(status="ok", version=settings.app_version)


@app.get("/readyz", response_model=ReadyResponse, tags=["system"])
async def readyz() -> JSONResponse:
    settings = get_settings()
    db_status = "error"
    mig_status = "unknown"
    storage_status = "error"

    try:
        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            db_status = "ok"
            rev_row = await conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1"))
            current_rev = rev_row.scalar_one_or_none()
            expected_head = _expected_alembic_head()
            if expected_head is None:
                mig_status = "current" if current_rev else "uninitialized"
            elif current_rev == expected_head:
                mig_status = "current"
            else:
                mig_status = f"drift({current_rev}!={expected_head})"
    except Exception as exc:
        log.warning("readyz_db_failed", error=str(exc))

    try:
        settings.blob_storage_dir.mkdir(parents=True, exist_ok=True)
        probe = settings.blob_storage_dir / ".readyz_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        storage_status = "ok"
    except Exception as exc:
        log.warning("readyz_storage_failed", error=str(exc))

    is_ready = db_status == "ok" and mig_status == "current" and storage_status == "ok"
    payload = ReadyResponse(
        status="ready" if is_ready else "not_ready",
        db=db_status,
        migrations=mig_status,
        storage=storage_status,
        slack_mode=settings.slack_mode,
    )
    return JSONResponse(status_code=200 if is_ready else 503, content=payload.model_dump())


@app.get("/api/v1/setup/status", response_model=SetupStatusResponse, tags=["setup"])
async def setup_status() -> SetupStatusResponse:
    settings = get_settings()
    initialized = False
    try:
        engine = get_engine()
        async with engine.connect() as conn:
            count = await conn.scalar(text("SELECT count(*) FROM organizations"))
            initialized = bool(count and int(count) > 0)
    except Exception:
        initialized = False
    return SetupStatusResponse(initialized=initialized, app_name=settings.app_name)


@app.get("/metrics", include_in_schema=False)
async def metrics() -> PlainTextResponse:
    settings = get_settings()
    outbox_counts: dict[str, int] = {}
    err_count = 0
    try:
        async with get_session_factory()() as session:
            outbox_counts, _ = await get_outbox_counts(session)
            err_res = await session.execute(text("SELECT count(*) FROM app_errors"))
            err_count = int(err_res.scalar_one_or_none() or 0)
    except Exception as exc:
        log.warning("metrics_db_query_failed", error=str(exc))
    body = render_prometheus_metrics(
        app_version=settings.app_version,
        git_sha=settings.app_git_sha,
        outbox_counts=outbox_counts,
        error_count=err_count,
    )
    return PlainTextResponse(content=body, media_type="text/plain; version=0.0.4")
