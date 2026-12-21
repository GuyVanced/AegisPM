"""RFC 9457 Problem Details error model and FastAPI exception handlers."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ProblemDetails(BaseModel):
    type: str
    title: str
    status: int
    detail: str
    error_code: str
    request_id: str | None = None


class AegisError(Exception):
    def __init__(
        self,
        status: int,
        title: str,
        detail: str,
        error_code: str,
        error_type: str = "https://aegispm.local/errors/application",
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.title = title
        self.detail = detail
        self.error_code = error_code
        self.error_type = error_type
        self.extra = extra


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AegisError)
    async def handle_aegis_error(request: Request, exc: AegisError) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None)
        body: dict[str, Any] = ProblemDetails(
            type=exc.error_type,
            title=exc.title,
            status=exc.status,
            detail=exc.detail,
            error_code=exc.error_code,
            request_id=req_id,
        ).model_dump()
        if exc.extra:
            body.update(exc.extra)
        return JSONResponse(status_code=exc.status, content=body, media_type="application/problem+json")
