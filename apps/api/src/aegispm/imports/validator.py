"""Row-level validation & alias mapping for backlog imports."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Literal

from aegispm.imports.parsers import RawImportRow
from aegispm.imports.schemas import ImportRequest, ImportRowError

PRIORITY_ALIASES: dict[str, str] = {
    "URGENT": "URGENT",
    "HIGHEST": "URGENT",
    "CRITICAL": "URGENT",
    "P0": "URGENT",
    "HIGH": "HIGH",
    "P1": "HIGH",
    "MEDIUM": "MEDIUM",
    "NORMAL": "MEDIUM",
    "P2": "MEDIUM",
    "LOW": "LOW",
    "LOWEST": "LOW",
    "P3": "LOW",
}

TYPE_ALIASES: dict[str, str] = {
    "EPIC": "EPIC",
    "STORY": "STORY",
    "USER STORY": "STORY",
    "TASK": "TASK",
    "SUB-TASK": "TASK",
    "SUBTASK": "TASK",
    "BUG": "BUG",
    "DEFECT": "BUG",
    "DESIGN": "DESIGN",
    "OPS": "OPS",
    "INCIDENT": "OPS",
}

STATUS_ALIASES: dict[str, str] = {
    "BACKLOG": "BACKLOG",
    "TO DO": "TODO",
    "TODO": "TODO",
    "OPEN": "TODO",
    "BRIEF": "BRIEF",
    "TRIAGE": "TRIAGE",
    "DOING": "IN_PROGRESS",
    "IN PROGRESS": "IN_PROGRESS",
    "IN_PROGRESS": "IN_PROGRESS",
    "WORKING": "WORKING",
    "DESIGNING": "DESIGNING",
    "BLOCKED": "BLOCKED",
    "IN REVIEW": "IN_REVIEW",
    "IN_REVIEW": "IN_REVIEW",
    "CODE REVIEW": "IN_REVIEW",
    "REVIEW": "IN_REVIEW",
    "DESIGN REVIEW": "DESIGN_REVIEW",
    "DESIGN_REVIEW": "DESIGN_REVIEW",
    "QA": "IN_REVIEW",
    "DONE": "DONE",
    "CLOSED": "DONE",
    "APPROVED": "DONE",
    "RESOLVED": "DONE",
    "CANCELLED": "CANCELLED",
    "CANCELED": "CANCELLED",
}


@dataclass(slots=True)
class ValidatedRow:
    row_number: int
    external_ref: str | None
    title: str
    description_md: str
    ticket_type: str
    status_key: str
    priority: str
    assignee_id: uuid.UUID | None
    assignee_email: str | None
    story_points: int | None
    due_date: date | None
    action: Literal["CREATE", "SKIP_DUPLICATE", "ERROR"]


def validate_single_row(
    *,
    raw: RawImportRow,
    payload: ImportRequest,
    valid_statuses: set[str],
    default_status: str,
    norm_status_map: dict[str, str],
    by_email: dict[str, tuple[uuid.UUID, str]],
    by_name: dict[str, tuple[uuid.UUID, str]],
    existing_refs: set[str | None],
    seen_refs: set[str],
    unmapped_assignees: set[str],
) -> tuple[ValidatedRow, list[ImportRowError]]:
    errs: list[ImportRowError] = []
    title = raw.title.strip()
    if not title:
        errs.append(
            ImportRowError(
                row_number=raw.row_number,
                field="title",
                message="Title is required.",
                external_ref=raw.external_ref,
            )
        )
    elif len(title) > 300:
        errs.append(
            ImportRowError(
                row_number=raw.row_number,
                field="title",
                message="Title exceeds 300 characters.",
                external_ref=raw.external_ref,
            )
        )

    t_type: str = payload.default_type
    if raw.raw_type:
        mapped_t = TYPE_ALIASES.get(raw.raw_type.strip().upper())
        if mapped_t is None:
            errs.append(
                ImportRowError(
                    row_number=raw.row_number,
                    field="type",
                    message=f"Unsupported ticket type '{raw.raw_type}'.",
                    external_ref=raw.external_ref,
                )
            )
        else:
            t_type = mapped_t

    priority = "MEDIUM"
    if raw.raw_priority:
        mapped_p = PRIORITY_ALIASES.get(raw.raw_priority.strip().upper())
        if mapped_p is None:
            errs.append(
                ImportRowError(
                    row_number=raw.row_number,
                    field="priority",
                    message=f"Invalid priority '{raw.raw_priority}'.",
                    external_ref=raw.external_ref,
                )
            )
        else:
            priority = mapped_p

    status_key = default_status
    if raw.raw_status:
        rs_lower = raw.raw_status.strip().lower()
        rs_upper = raw.raw_status.strip().upper()
        candidate = norm_status_map.get(rs_lower) or STATUS_ALIASES.get(rs_upper) or rs_upper
        if candidate not in valid_statuses:
            errs.append(
                ImportRowError(
                    row_number=raw.row_number,
                    field="status",
                    message=f"Unmapped status '{raw.raw_status}' for this project workflow.",
                    external_ref=raw.external_ref,
                )
            )
        else:
            status_key = candidate

    story_points: int | None = None
    if raw.raw_story_points:
        try:
            pts_float = float(raw.raw_story_points)
            pts_int = int(pts_float)
            if pts_int < 0 or pts_int != pts_float:
                raise ValueError("must be non-negative integer")
            story_points = pts_int
        except ValueError:
            errs.append(
                ImportRowError(
                    row_number=raw.row_number,
                    field="story_points",
                    message=f"Invalid story points '{raw.raw_story_points}'.",
                    external_ref=raw.external_ref,
                )
            )

    due_d: date | None = None
    if raw.raw_due_date:
        try:
            due_d = date.fromisoformat(raw.raw_due_date.strip()[:10])
        except ValueError:
            errs.append(
                ImportRowError(
                    row_number=raw.row_number,
                    field="due_date",
                    message=f"Invalid ISO due date '{raw.raw_due_date}' (expected YYYY-MM-DD).",
                    external_ref=raw.external_ref,
                )
            )

    assignee_id: uuid.UUID | None = None
    assignee_email: str | None = None
    if raw.raw_assignee:
        lookup = raw.raw_assignee.strip().lower()
        found = by_email.get(lookup) or by_name.get(lookup)
        if found is not None:
            assignee_id, assignee_email = found
        else:
            unmapped_assignees.add(raw.raw_assignee.strip())

    action: Literal["CREATE", "SKIP_DUPLICATE", "ERROR"] = "CREATE"
    if errs:
        action = "ERROR"
    elif raw.external_ref and (raw.external_ref in existing_refs or raw.external_ref in seen_refs):
        action = "SKIP_DUPLICATE"
    elif raw.external_ref:
        seen_refs.add(raw.external_ref)

    return (
        ValidatedRow(
            row_number=raw.row_number,
            external_ref=raw.external_ref,
            title=title or "(missing title)",
            description_md=raw.description_md,
            ticket_type=t_type,
            status_key=status_key,
            priority=priority,
            assignee_id=assignee_id,
            assignee_email=assignee_email,
            story_points=story_points,
            due_date=due_d,
            action=action,
        ),
        errs,
    )
