"""Centralized Policy Decision Point (PDP) — deny by default, 404 on hidden projects."""

from __future__ import annotations

import uuid

from aegispm.rbac.policy_matrix import GLOBAL_MATRIX, MUTATING_PROJECT_ACTIONS, PROJECT_MATRIX
from aegispm.rbac.schemas import Actor, PermissionSummary, ProjectContext
from aegispm.shared.errors import AegisError


def authorize_global(
    actor: Actor,
    action: str,
    *,
    target_user_id: uuid.UUID | None = None,
    members_can_create_projects: bool = False,
) -> None:
    if action == "projects:create" and actor.global_role == "ORG_MEMBER" and members_can_create_projects:
        return

    row = GLOBAL_MATRIX.get(action)
    if row is None:
        raise AegisError(
            status=403,
            title="Forbidden",
            detail=f"Unknown or denied action: {action}",
            error_code="POLICY_DENIED",
        )
    decision = row.get(actor.global_role, "DENY")
    if decision == "ALLOW":
        return
    if decision == "OWN" and target_user_id is not None and target_user_id == actor.user_id:
        return
    raise AegisError(
        status=403,
        title="Insufficient permissions",
        detail=f"Role {actor.global_role} is not permitted to perform {action}.",
        error_code="FORBIDDEN",
    )


def authorize_project(
    actor: Actor,
    action: str,
    project: ProjectContext | None,
    membership_role: str | None,
    *,
    override: bool = False,
) -> bool:
    """Evaluate project-scoped access. Returns True if an ORG_ADMIN override was used.

    Raises 404 Not Found if project does not exist or actor is not a member (zero leakage).
    Raises 409 Conflict if project is ARCHIVED and action is mutating.
    Raises 403 Forbidden if member lacks role permission.
    """
    if project is None or project.org_id != actor.org_id:
        raise AegisError(
            status=404,
            title="Project not found",
            detail="The requested project does not exist or you do not have access.",
            error_code="PROJECT_NOT_FOUND",
        )

    # ORG_ADMIN unarchive allowed even when archived
    if action == "project:unarchive":
        if actor.global_role == "ORG_ADMIN":
            return membership_role is None
        raise AegisError(
            status=403,
            title="Insufficient permissions",
            detail="Only ORG_ADMIN can unarchive a project.",
            error_code="FORBIDDEN",
        )

    # ORG_AUDITOR read-only opt-in via auditor_visible=True
    if membership_role is None:
        if (
            actor.global_role == "ORG_AUDITOR"
            and project.auditor_visible
            and action in {"project:read", "reports:read", "membership:list"}
        ):
            return False

        row = PROJECT_MATRIX.get(action, {})
        if override and actor.global_role == "ORG_ADMIN" and row.get("NON_MEMBER") == "OVERRIDE":
            if project.status == "ARCHIVED" and action in MUTATING_PROJECT_ACTIONS:
                raise AegisError(
                    status=409,
                    title="Project is archived",
                    detail="Archived projects are read-only until unarchived by an ORG_ADMIN.",
                    error_code="PROJECT_ARCHIVED",
                )
            return True

        raise AegisError(
            status=404,
            title="Project not found",
            detail="The requested project does not exist or you do not have access.",
            error_code="PROJECT_NOT_FOUND",
        )

    if project.status == "ARCHIVED" and action in MUTATING_PROJECT_ACTIONS:
        raise AegisError(
            status=409,
            title="Project is archived",
            detail="Archived projects are read-only until unarchived by an ORG_ADMIN.",
            error_code="PROJECT_ARCHIVED",
        )

    proj_row = PROJECT_MATRIX.get(action)
    if proj_row is None:
        raise AegisError(
            status=403,
            title="Forbidden",
            detail=f"Denied action: {action}",
            error_code="POLICY_DENIED",
        )
    decision = proj_row.get(membership_role, "DENY")
    if decision == "ALLOW":
        return False

    raise AegisError(
        status=403,
        title="Insufficient project permissions",
        detail=f"Project role {membership_role} cannot perform {action}.",
        error_code="FORBIDDEN",
    )


def compute_project_permissions(
    actor: Actor,
    project: ProjectContext,
    membership_role: str | None,
) -> PermissionSummary:
    def _can(action: str) -> bool:
        try:
            authorize_project(actor, action, project, membership_role, override=False)
            return True
        except AegisError:
            return False

    return PermissionSummary(
        can_read=_can("project:read"),
        can_update_settings=_can("project:update_settings"),
        can_manage_labels=_can("project:manage_labels"),
        can_manage_members=_can("membership:manage"),
        can_archive=_can("project:archive"),
        can_unarchive=(actor.global_role == "ORG_ADMIN" and project.status == "ARCHIVED"),
        can_create_ticket=_can("ticket:create"),
        can_manage_sprints=_can("sprint:manage"),
        can_qa_approve=_can("ticket:transition_qa_approve")
        or (not project.qa_gate_enabled and _can("ticket:transition_work")),
        can_export_reports=_can("reports:read"),
    )
