"""Attachments API routes: upload, list, authenticated download, thumbnails, and delete."""

from __future__ import annotations

import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.attachments.blob_store import MAX_FILE_SIZE_BYTES, LocalBlobStore
from aegispm.attachments.schemas import AttachmentListResponse, AttachmentRead
from aegispm.attachments.service import (
    delete_attachment,
    list_ticket_attachments,
    load_and_authorize_attachment,
    upload_ticket_attachment,
)
from aegispm.rbac.dependencies import require_project_policy
from aegispm.rbac.schemas import Actor
from aegispm.shared.db import get_db_session
from aegispm.shared.errors import AegisError
from aegispm.tickets.service import load_and_authorize_ticket

router = APIRouter(prefix="/api/v1", tags=["attachments"])


def _attachment_content_disposition(filename: str) -> str:
    ascii_fallback = (
        filename.encode("ascii", errors="ignore").decode("ascii").replace('"', "").replace("\\", "").strip()
        or "attachment"
    )
    utf8_encoded = quote(filename, safe="")
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{utf8_encoded}"


@router.get("/tickets/{ticket_key}/attachments", response_model=AttachmentListResponse)
async def list_ticket_attachments_route(
    ticket_key: str,
    actor: Annotated[Actor, Depends(require_project_policy("ticket:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AttachmentListResponse:
    ticket, _project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="ticket:read",
    )
    return await list_ticket_attachments(session, ticket=ticket)


@router.post("/tickets/{ticket_key}/attachments", response_model=AttachmentRead, status_code=201)
async def upload_ticket_attachment_route(
    ticket_key: str,
    request: Request,
    file: Annotated[UploadFile, File(...)],
    actor: Annotated[Actor, Depends(require_project_policy("attachment:upload"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    comment_id: Annotated[uuid.UUID | None, Form()] = None,
) -> AttachmentRead:
    ticket, project, _role = await load_and_authorize_ticket(
        session,
        actor=actor,
        ticket_key=ticket_key,
        action="attachment:upload",
    )
    data = await file.read(MAX_FILE_SIZE_BYTES + 1)
    if len(data) > MAX_FILE_SIZE_BYTES:
        raise AegisError(
            status=413,
            title="Attachment too large",
            detail=f"Attachment exceeds the {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB maximum size.",
            error_code="ATTACHMENT_TOO_LARGE",
        )
    return await upload_ticket_attachment(
        session,
        ticket=ticket,
        project=project,
        actor=actor,
        filename=file.filename or "",
        data=data,
        comment_id=comment_id,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )


@router.get("/attachments/{attachment_id}/download")
async def download_attachment_route(
    attachment_id: uuid.UUID,
    actor: Annotated[Actor, Depends(require_project_policy("project:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> Response:
    attachment, blob, _project = await load_and_authorize_attachment(
        session,
        actor=actor,
        attachment_id=attachment_id,
        action="project:read",
    )
    raw = LocalBlobStore().read_bytes(blob.sha256)
    return Response(
        content=raw,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": _attachment_content_disposition(attachment.original_filename),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/attachments/{attachment_id}/thumbnail")
async def thumbnail_attachment_route(
    attachment_id: uuid.UUID,
    actor: Annotated[Actor, Depends(require_project_policy("project:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> Response:
    _attachment, blob, _project = await load_and_authorize_attachment(
        session,
        actor=actor,
        attachment_id=attachment_id,
        action="project:read",
    )
    thumb_bytes, thumb_mime = LocalBlobStore().get_or_create_thumbnail(blob.sha256, blob.mime_type)
    return Response(
        content=thumb_bytes,
        media_type=thumb_mime,
        headers={
            "Content-Disposition": 'inline; filename="thumbnail.png"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.delete("/attachments/{attachment_id}", status_code=204)
async def delete_attachment_route(
    attachment_id: uuid.UUID,
    request: Request,
    actor: Annotated[Actor, Depends(require_project_policy("attachment:upload"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    attachment, blob, project = await load_and_authorize_attachment(
        session,
        actor=actor,
        attachment_id=attachment_id,
        action="attachment:upload",
    )
    await delete_attachment(
        session,
        attachment=attachment,
        blob=blob,
        project=project,
        actor=actor,
        actor_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )
