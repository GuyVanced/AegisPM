"""Attachments domain service: upload, deduplication, RBAC lookup, and soft deletion."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.attachments.blob_store import (
    MAX_TICKET_ATTACHMENTS_BYTES,
    RASTER_THUMBNAIL_MIMES,
    LocalBlobStore,
    detect_and_validate_mime,
    sanitize_filename,
)
from aegispm.attachments.models import Attachment, FileBlob
from aegispm.attachments.schemas import AttachmentListResponse, AttachmentRead
from aegispm.audit.service import record_audit_event
from aegispm.projects.models import Project
from aegispm.projects.service import get_membership_role, to_project_context
from aegispm.rbac.pdp import authorize_project
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError
from aegispm.tickets.models import Comment, Ticket


def _to_attachment_read(attachment: Attachment, blob: FileBlob) -> AttachmentRead:
    is_image = blob.mime_type in RASTER_THUMBNAIL_MIMES
    return AttachmentRead(
        id=attachment.id,
        project_id=attachment.project_id,
        ticket_id=attachment.ticket_id,
        comment_id=attachment.comment_id,
        original_filename=attachment.original_filename,
        mime_type=blob.mime_type,
        size_bytes=int(blob.size_bytes),
        sha256=blob.sha256,
        uploaded_by=attachment.uploaded_by,
        is_image=is_image,
        download_url=f"/api/v1/attachments/{attachment.id}/download",
        thumbnail_url=f"/api/v1/attachments/{attachment.id}/thumbnail" if is_image else None,
        created_at=attachment.created_at,
    )


async def list_ticket_attachments(
    session: AsyncSession,
    *,
    ticket: Ticket,
) -> AttachmentListResponse:
    rows = (
        await session.execute(
            select(Attachment, FileBlob)
            .join(FileBlob, FileBlob.sha256 == Attachment.blob_sha256)
            .where(Attachment.ticket_id == ticket.id, Attachment.deleted_at.is_(None))
            .order_by(Attachment.created_at.asc(), Attachment.id.asc())
        )
    ).all()
    return AttachmentListResponse(items=[_to_attachment_read(att, blob) for att, blob in rows])


async def upload_ticket_attachment(
    session: AsyncSession,
    *,
    ticket: Ticket,
    project: Project,
    actor: Actor,
    filename: str,
    data: bytes,
    comment_id: uuid.UUID | None = None,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> AttachmentRead:
    if comment_id is not None:
        comment = await session.scalar(
            select(Comment).where(
                Comment.id == comment_id,
                Comment.ticket_id == ticket.id,
                Comment.deleted_at.is_(None),
            )
        )
        if comment is None:
            raise AegisError(
                status=404,
                title="Comment not found",
                detail="Target comment was not found on this ticket.",
                error_code="COMMENT_NOT_FOUND",
            )

    safe_name = sanitize_filename(filename)
    mime_type = detect_and_validate_mime(safe_name, data)

    current_total_raw = await session.scalar(
        select(func.coalesce(func.sum(FileBlob.size_bytes), 0))
        .select_from(Attachment)
        .join(FileBlob, FileBlob.sha256 == Attachment.blob_sha256)
        .where(Attachment.ticket_id == ticket.id, Attachment.deleted_at.is_(None))
    )
    current_total = int(current_total_raw or 0)
    if current_total + len(data) > MAX_TICKET_ATTACHMENTS_BYTES:
        raise AegisError(
            status=422,
            title="Ticket attachment quota exceeded",
            detail=(
                f"Uploading this file would exceed the "
                f"{MAX_TICKET_ATTACHMENTS_BYTES // (1024 * 1024)} MB per-ticket attachment cap."
            ),
            error_code="TICKET_ATTACHMENT_CAP_EXCEEDED",
        )

    store = LocalBlobStore()
    sha256, rel_path, size_bytes = store.put(data)

    upsert_stmt = (
        pg_insert(FileBlob)
        .values(
            sha256=sha256,
            storage_path=rel_path,
            size_bytes=size_bytes,
            mime_type=mime_type,
            ref_count=1,
        )
        .on_conflict_do_update(
            index_elements=[FileBlob.sha256],
            set_={"ref_count": FileBlob.ref_count + 1},
        )
    )
    await session.execute(upsert_stmt)

    attachment = Attachment(
        project_id=project.id,
        ticket_id=ticket.id,
        comment_id=comment_id,
        blob_sha256=sha256,
        original_filename=safe_name,
        uploaded_by=actor.user_id,
    )
    session.add(attachment)
    await session.flush()

    blob = await session.get(FileBlob, sha256)
    assert blob is not None

    await record_audit_event(
        session,
        org_id=project.org_id,
        action="attachment.uploaded",
        resource_type="attachment",
        resource_id=str(attachment.id),
        actor_id=actor.user_id,
        project_id=project.id,
        actor_ip=actor_ip,
        request_id=request_id,
        after_json={
            "ticket_key": ticket.key,
            "original_filename": safe_name,
            "mime_type": blob.mime_type,
            "size_bytes": int(blob.size_bytes),
            "sha256": sha256,
        },
    )
    await session.commit()
    await session.refresh(attachment)
    return _to_attachment_read(attachment, blob)


async def load_and_authorize_attachment(
    session: AsyncSession,
    *,
    actor: Actor,
    attachment_id: uuid.UUID,
    action: str,
) -> tuple[Attachment, FileBlob, Project]:
    row = (
        await session.execute(
            select(Attachment, FileBlob, Project)
            .join(FileBlob, FileBlob.sha256 == Attachment.blob_sha256)
            .join(Project, Project.id == Attachment.project_id)
            .join(Ticket, Ticket.id == Attachment.ticket_id)
            .where(
                Attachment.id == attachment_id,
                Attachment.deleted_at.is_(None),
                Ticket.deleted_at.is_(None),
                Project.org_id == actor.org_id,
            )
        )
    ).first()
    if row is None:
        raise AegisError(
            status=404,
            title="Attachment not found",
            detail="Attachment not found.",
            error_code="ATTACHMENT_NOT_FOUND",
        )
    attachment, blob, project = row[0], row[1], row[2]
    membership_role = await get_membership_role(session, project.id, actor.user_id)
    authorize_project(actor, action, to_project_context(project), membership_role)
    return attachment, blob, project


async def delete_attachment(
    session: AsyncSession,
    *,
    attachment: Attachment,
    blob: FileBlob,
    project: Project,
    actor: Actor,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> None:
    sha256 = blob.sha256
    attachment.deleted_at = datetime.now(UTC)

    remaining_refs = await session.scalar(
        update(FileBlob)
        .where(FileBlob.sha256 == sha256)
        .values(ref_count=func.greatest(FileBlob.ref_count - 1, 0))
        .returning(FileBlob.ref_count)
    )

    await record_audit_event(
        session,
        org_id=project.org_id,
        action="attachment.deleted",
        resource_type="attachment",
        resource_id=str(attachment.id),
        actor_id=actor.user_id,
        project_id=project.id,
        actor_ip=actor_ip,
        request_id=request_id,
        before_json={
            "original_filename": attachment.original_filename,
            "sha256": sha256,
        },
    )
    await session.commit()

    if remaining_refs is not None and int(remaining_refs) <= 0:
        LocalBlobStore().delete_blob_files(sha256)
