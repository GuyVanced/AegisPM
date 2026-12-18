"""RBAC domain types, actor context, and permission summaries."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal

GlobalRole = Literal["ORG_ADMIN", "ORG_AUDITOR", "ORG_MEMBER"]
ProjectRole = Literal["PROJECT_ADMIN", "PROJECT_LEAD", "QA_REVIEWER", "CONTRIBUTOR", "VIEWER"]
Decision = Literal["ALLOW", "OWN", "OVERRIDE", "DENY"]


@dataclass(frozen=True)
class Actor:
    user_id: uuid.UUID
    org_id: uuid.UUID
    email: str
    display_name: str
    global_role: str
    auth_method: Literal["session", "pat"]
    session_id: uuid.UUID | None = None
    token_scopes: tuple[str, ...] = ()


@dataclass(frozen=True)
class ProjectContext:
    id: uuid.UUID
    org_id: uuid.UUID
    key: str
    status: str
    sprints_enabled: bool
    qa_gate_enabled: bool
    auditor_visible: bool


@dataclass(frozen=True)
class PermissionSummary:
    can_read: bool
    can_update_settings: bool
    can_manage_labels: bool
    can_manage_members: bool
    can_archive: bool
    can_unarchive: bool
    can_create_ticket: bool
    can_manage_sprints: bool
    can_qa_approve: bool
    can_export_reports: bool

    def to_dict(self) -> dict[str, bool]:
        return {
            "can_read": self.can_read,
            "can_update_settings": self.can_update_settings,
            "can_manage_labels": self.can_manage_labels,
            "can_manage_members": self.can_manage_members,
            "can_archive": self.can_archive,
            "can_unarchive": self.can_unarchive,
            "can_create_ticket": self.can_create_ticket,
            "can_manage_sprints": self.can_manage_sprints,
            "can_qa_approve": self.can_qa_approve,
            "can_export_reports": self.can_export_reports,
        }
