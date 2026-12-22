"""Backlog importer dry-run preview and idempotent execution service."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.identity.models import User
from aegispm.imports.parsers import parse_import_payload
from aegispm.imports.schemas import (
    ImportDryRunResponse,
    ImportExecuteResponse,
    ImportRequest,
    ImportRowError,
    ImportRowPreview,
)
from aegispm.imports.validator import ValidatedRow, validate_single_row
from aegispm.projects.models import Project
from aegispm.rbac.models import ProjectMembership
from aegispm.rbac.schemas import Actor
from aegispm.shared.errors import AegisError
from aegispm.shared.lexorank import mid
from aegispm.tickets.models import Ticket
from aegispm.tickets.service import allocate_next_ticket_number
from aegispm.workflows.service import get_workflow_statuses


async def _validate_rows(
    session: AsyncSession,
    *,
    project: Project,
    payload: ImportRequest,
) -> tuple[list[ValidatedRow], list[ImportRowError], list[str]]:
    try:
        raw_rows = parse_import_payload(payload.format, payload.content)
    except ValueError as exc:
        raise AegisError(422, "Unprocessable Entity", str(exc), "IMPORT_PARSE_ERROR") from exc

    wf_statuses = await get_workflow_statuses(session, project.id)
    valid_statuses = {ws.status_key for ws in wf_statuses}
    default_status = next(
        (ws.status_key for ws in wf_statuses if ws.category == "TODO"),
        wf_statuses[0].status_key if wf_statuses else "TODO",
    )

    member_rows = (
        await session.execute(
            select(User.id, User.email, User.display_name)
            .join(ProjectMembership, ProjectMembership.user_id == User.id)
            .where(ProjectMembership.project_id == project.id, User.status == "ACTIVE")
        )
    ).all()
    by_email = {em.lower(): (uid, em) for uid, em, _ in member_rows}
    by_name = {name.lower(): (uid, em) for uid, em, name in member_rows}

    existing_refs = set(
        (
            await session.scalars(
                select(Ticket.external_ref).where(
                    Ticket.project_id == project.id,
                    Ticket.external_ref.is_not(None),
                    Ticket.deleted_at.is_(None),
                )
            )
        ).all()
    )
    seen_refs: set[str] = set()
    norm_status_map = {k.strip().lower(): v.strip().upper() for k, v in payload.status_map.items()}

    validated: list[ValidatedRow] = []
    errors: list[ImportRowError] = []
    unmapped_assignees: set[str] = set()

    for raw in raw_rows:
        v_row, errs = validate_single_row(
            raw=raw,
            payload=payload,
            valid_statuses=valid_statuses,
            default_status=default_status,
            norm_status_map=norm_status_map,
            by_email=by_email,
            by_name=by_name,
            existing_refs=existing_refs,
            seen_refs=seen_refs,
            unmapped_assignees=unmapped_assignees,
        )
        errors.extend(errs)
        validated.append(v_row)

    return validated, errors, sorted(unmapped_assignees)


async def dry_run_import(
    session: AsyncSession,
    *,
    project: Project,
    payload: ImportRequest,
) -> ImportDryRunResponse:
    validated, errors, unmapped = await _validate_rows(session, project=project, payload=payload)
    preview = [
        ImportRowPreview(
            row_number=r.row_number,
            external_ref=r.external_ref,
            title=r.title,
            type=r.ticket_type,
            status_key=r.status_key,
            priority=r.priority,
            assignee_email=r.assignee_email,
            story_points=r.story_points,
            due_date=r.due_date,
            action=r.action,
        )
        for r in validated[:200]
    ]
    return ImportDryRunResponse(
        project_key=project.key,
        format=payload.format,
        total_rows=len(validated),
        valid_count=sum(1 for r in validated if r.action == "CREATE"),
        duplicate_count=sum(1 for r in validated if r.action == "SKIP_DUPLICATE"),
        error_count=len(errors),
        unmapped_assignees=unmapped,
        errors=errors,
        preview=preview,
    )


async def execute_import(
    session: AsyncSession,
    *,
    project: Project,
    actor: Actor,
    payload: ImportRequest,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> ImportExecuteResponse:
    validated, errors, _ = await _validate_rows(session, project=project, payload=payload)
    if errors:
        raise AegisError(
            422,
            "Import Validation Failed",
            f"Import aborted with {len(errors)} validation error(s). Run dry-run to inspect rows.",
            "IMPORT_VALIDATION_FAILED",
            extra={"errors": [e.model_dump() for e in errors[:50]]},
        )

    last_rank = await session.scalar(
        select(Ticket.rank)
        .where(Ticket.project_id == project.id, Ticket.deleted_at.is_(None))
        .order_by(Ticket.rank.desc())
        .limit(1)
    )

    created_keys: list[str] = []
    skipped = 0
    for row in validated:
        if row.action == "SKIP_DUPLICATE":
            skipped += 1
            continue
        ticket_num = await allocate_next_ticket_number(session, project.id)
        ticket_key = f"{project.key}-{ticket_num}"
        next_rank = mid(last_rank, None)
        last_rank = next_rank
        session.add(
            Ticket(
                org_id=project.org_id,
                project_id=project.id,
                ticket_number=ticket_num,
                key=ticket_key,
                type=row.ticket_type,
                title=row.title,
                description_md=row.description_md,
                status_key=row.status_key,
                priority=row.priority,
                assignee_id=row.assignee_id,
                reporter_id=actor.user_id,
                story_points=row.story_points,
                due_date=row.due_date,
                rank=next_rank,
                external_ref=row.external_ref,
            )
        )
        created_keys.append(ticket_key)

    await session.flush()
    await record_audit_event(
        session,
        org_id=project.org_id,
        project_id=project.id,
        actor_id=actor.user_id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="ticket.bulk_imported",
        resource_type="project",
        resource_id=str(project.id),
        after_json={
            "format": payload.format,
            "created_count": len(created_keys),
            "skipped_duplicate_count": skipped,
            "slack_suppressed": True,
        },
    )
    await session.commit()
    return ImportExecuteResponse(
        project_key=project.key,
        format=payload.format,
        created_count=len(created_keys),
        skipped_duplicate_count=skipped,
        error_count=0,
        created_keys=created_keys,
        errors=[],
        slack_suppressed=True,
    )
