# AegisPM Compact Code Map (Auto-Generated — Do Not Edit Manually)
<!-- Regenerate: uv run --directory apps/api python ../../scripts/gen_code_map.py -->

## 1. Public Service & PDP Signatures
### `attachments/service.py`
- `async list_ticket_attachments(session: Session, *, ticket: Ticket) -> AttachmentListResponse`
- `async upload_ticket_attachment(session: Session, *, ticket: Ticket, project: Project, actor: Actor, filename: str, data: bytes, comment_id: UUID | None=…, actor_ip: str | None=…, request_id: str | None=…) -> AttachmentRead`
- `async load_and_authorize_attachment(session: Session, *, actor: Actor, attachment_id: UUID, action: str) -> tuple[Attachment, FileBlob, Project]`
- `async delete_attachment(session: Session, *, attachment: Attachment, blob: FileBlob, project: Project, actor: Actor, actor_ip: str | None=…, request_id: str | None=…) -> None`
### `audit/service.py`
- `async record_audit_event(session: Session, *, org_id: UUID, action: str, resource_type: str, resource_id: str, actor_id: UUID | None=…, project_id: UUID | None=…, actor_ip: str | None=…, request_id: str | None=…, override_flag: bool=…, before_json: dict[str, Any] | None=…, after_json: dict[str, Any] | None=…) -> AuditEvent`
### `diagnostics/service.py`
- `async record_app_error(session: Session, *, route: str, error_type: str, message: str, request_id: str | None=…) -> AppError`
- `async upsert_worker_heartbeat(session: Session, *, worker_id: str=…, details: dict[str, Any] | None=…) -> SystemMaintenanceRun`
- `async record_maintenance_run(session: Session, *, run_type: str, status: str, label: str | None=…, artifact_path: str | None=…, size_bytes: int | None=…, details: dict[str, Any] | None=…) -> SystemMaintenanceRun`
- `async get_outbox_counts(session: Session) -> tuple[dict[str, int], int]`
- `async get_admin_diagnostics(session: Session, *, org_id: UUID) -> DiagnosticsResponse`
### `identity/service.py`
- `hash_password(plaintext: str) -> str`
- `verify_password(password_hash: str, plaintext: str) -> bool`
- `sha256_hex(raw: str) -> str`
- `async ensure_org_and_admin(session: Session, *, org_name: str, org_slug: str, timezone: str, admin_email: str, admin_name: str, admin_password: str) -> BootstrapResult`
- `async ensure_user(session: Session, *, org_id: object, email: str, display_name: str, global_role: str, status: str, password: str, timezone: str=…, slack_user_id: str | None=…) -> bool`
- `async authenticate_and_create_session(session: Session, *, email: str, password: str, ip_address: str | None, user_agent: str | None, request_id: str | None) -> tuple[User, UserSession, str]`
- `async resolve_session_token(session: Session, raw_token: str) -> tuple[User, UserSession] | None`
- `async resolve_pat_token(session: Session, raw_pat: str) -> tuple[User, ApiToken] | None`
- `async create_pat(session: Session, *, user: User, name: str, scopes: list[str], expires_days: int, actor_ip: str | None, request_id: str | None) -> tuple[ApiToken, str]`
- `async revoke_all_user_credentials(session: Session, user_id: UUID) -> None`
- `async issue_one_time_token(session: Session, *, user_id: UUID, purpose: str, created_by: UUID | None, ttl_hours: int=…) -> tuple[str, OneTimeToken]`
- `async redeem_one_time_token(session: Session, *, raw_token: str, new_password: str, actor_ip: str | None, request_id: str | None) -> User`
- `validate_timezone(tz: str) -> str`
### `imports/service.py`
- `async dry_run_import(session: Session, *, project: Project, payload: ImportRequest) -> ImportDryRunResponse`
- `async execute_import(session: Session, *, project: Project, actor: Actor, payload: ImportRequest, actor_ip: str | None=…, request_id: str | None=…) -> ImportExecuteResponse`
### `notifications/service.py`
- `async create_in_app_notification(session: Session, *, recipient_user_id: UUID, project_id: UUID, ticket_id: UUID | None, event_type: str, title: str, body: str, actor_id: UUID | None=…) -> InAppNotification`
- `async notify_ticket_event(session: Session, *, project_id: UUID, ticket_id: UUID, actor_id: UUID, event_type: str, recipient_ids: Iterable[UUID], title: str, body: str) -> int`
- `async list_notifications(session: Session, *, actor: Actor, unread_only: bool=…, event_type: str | None=…, cursor: str | None=…, limit: int=…) -> NotificationListResponse`
- `async mark_notification_read(session: Session, *, actor: Actor, notification_id: UUID) -> NotificationRead`
- `async mark_all_notifications_read(session: Session, *, actor: Actor) -> MarkAllReadResponse`
### `projects/service.py`
- `load_template(template_type: str) -> dict[str, Any]`
- `to_project_context(project: Project) -> ProjectContext`
- `async get_project_by_key(session: Session, org_id: UUID, key: str) -> Project | None`
- `async get_membership_role(session: Session, project_id: UUID, user_id: UUID) -> str | None`
- `async create_project(session: Session, *, org_id: UUID, creator_id: UUID, key: str, name: str, description: str | None, template_type: str, auditor_visible: bool=…, is_demo: bool=…, actor_ip: str | None=…, request_id: str | None=…) -> Project`
- `async count_project_members(session: Session, project_id: UUID) -> int`
- `async list_project_labels(session: Session, project_id: UUID) -> list[Label]`
- `async archive_project(session: Session, *, project: Project, actor_id: UUID, actor_ip: str | None, request_id: str | None) -> Project`
- `async unarchive_project(session: Session, *, project: Project, actor_id: UUID, override_flag: bool, actor_ip: str | None, request_id: str | None) -> Project`
### `rbac/membership_service.py`
- `async list_members(session: Session, project_id: UUID) -> list[MemberRead]`
- `async add_or_update_member(session: Session, *, project: ProjectContext, target_user_id: UUID, role: str, actor_id: UUID, override_flag: bool, actor_ip: str | None, request_id: str | None) -> MemberRead`
- `async remove_member(session: Session, *, project: ProjectContext, target_user_id: UUID, actor_id: UUID, override_flag: bool, actor_ip: str | None, request_id: str | None) -> None`
### `rbac/pdp.py`
- `authorize_global(actor: Actor, action: str, *, target_user_id: UUID | None=…, members_can_create_projects: bool=…) -> None`
- `authorize_project(actor: Actor, action: str, project: ProjectContext | None, membership_role: str | None, *, override: bool=…) -> bool`
- `compute_project_permissions(actor: Actor, project: ProjectContext, membership_role: str | None) -> PermissionSummary`
### `reports/service.py`
- `async capture_all_active_sprint_burndowns(session: Session) -> int`
- `async get_cycle_time_report(session: Session, *, project: Project, days: int=…, aging_threshold_days: int=…) -> CycleTimeReportResponse`
- `async get_portfolio_summary(session: Session, *, actor: Actor) -> PortfolioResponse`
- `async get_sprint_burndown(session: Session, *, project: Project, sprint_id: UUID | None=…) -> SprintBurndownResponse`
- `async get_sprint_velocity(session: Session, *, project: Project, limit: int=…) -> SprintVelocityResponse`
- `async get_workload_report(session: Session, *, project: Project, overload_ticket_threshold: int=…, overload_points_threshold: int=…) -> WorkloadReportResponse`
- `async record_daily_burndown_snapshot(session: Session, *, sprint: Sprint, point_date: date | None=…) -> DailyBurndownPoint`
### `sprints/service.py`
- `async list_project_sprints(session: Session, *, project: Project, include_archived: bool=…) -> SprintListResponse`
- `async get_sprint_detail(session: Session, *, project: Project, sprint_id: UUID) -> SprintRead`
- `async create_sprint(session: Session, *, project: Project, actor: Actor, payload: SprintCreateRequest, actor_ip: str | None=…, request_id: str | None=…) -> SprintRead`
- `async update_sprint(session: Session, *, project: Project, sprint_id: UUID, actor: Actor, payload: SprintUpdateRequest, actor_ip: str | None=…, request_id: str | None=…) -> SprintRead`
### `tickets/collaboration_service.py`
- `async list_ticket_links(session: Session, *, ticket: Ticket, actor: Actor) -> TicketLinkListResponse`
- `async create_ticket_link(session: Session, *, ticket: Ticket, project: Project, actor: Actor, payload: TicketLinkCreateRequest, actor_ip: str | None=…, request_id: str | None=…) -> TicketLinkRead`
- `async delete_ticket_link(session: Session, *, ticket: Ticket, project: Project, actor: Actor, link_id: UUID, actor_ip: str | None=…, request_id: str | None=…) -> None`
- `async list_ticket_watchers(session: Session, *, ticket: Ticket, actor_id: UUID) -> TicketWatcherListResponse`
- `async set_ticket_watch(session: Session, *, ticket: Ticket, project: Project, actor: Actor, watching: bool) -> WatchToggleResponse`
- `async list_ticket_comments(session: Session, *, ticket: Ticket, include_deleted: bool=…) -> CommentListResponse`
- `async create_ticket_comment(session: Session, *, ticket: Ticket, project: Project, actor: Actor, payload: CommentCreateRequest, actor_ip: str | None=…, request_id: str | None=…) -> CommentRead`
- `async update_ticket_comment(session: Session, *, ticket: Ticket, project: Project, actor: Actor, comment_id: UUID, payload: CommentUpdateRequest, actor_ip: str | None=…, request_id: str | None=…) -> CommentRead`
- `async soft_delete_ticket_comment(session: Session, *, ticket: Ticket, project: Project, role: str | None, actor: Actor, comment_id: UUID, actor_ip: str | None=…, request_id: str | None=…) -> None`
- `async list_ticket_activity(session: Session, *, ticket: Ticket, project: Project, actor: Actor, limit: int=…) -> TicketActivityListResponse`
### `tickets/service.py`
- `async allocate_next_ticket_number(session: Session, project_id: UUID) -> int`
- `async bulk_mutate_tickets(session: Session, *, project: Project, role: str | None, actor: Actor, payload: TicketBulkMutateRequest, actor_ip: str | None=…, request_id: str | None=…) -> TicketBulkMutateResponse`
- `async create_ticket(session: Session, *, project: Project, role: str | None, actor: Actor, payload: TicketCreateRequest, actor_ip: str | None=…, request_id: str | None=…) -> TicketDetailResponse`
- `async get_ticket_allowed_transitions(session: Session, *, ticket: Ticket, project: Project, role: str | None, actor: Actor) -> AllowedTransitionsResponse`
- `async hydrate_ticket_detail(session: Session, *, ticket: Ticket, project_key: str, actor_id: UUID) -> TicketDetailResponse`
- `async hydrate_tickets(session: Session, *, tickets: list[Ticket], project_key: str, actor_id: UUID) -> list[TicketRead]`
- `async list_project_tickets(session: Session, *, project: Project, actor_id: UUID, statuses: list[str] | None=…, priorities: list[str] | None=…, types: list[str] | None=…, assignee_id: UUID | None=…, unassigned: bool=…, label_id: UUID | None=…, epic_id: UUID | None=…, parent_ticket_id: UUID | None=…, sprint_id: UUID | None=…, backlog_only: bool=…, top_level_only: bool=…, q: str | None=…, sort: TicketSortField=…, order: SortOrder=…, cursor: str | None=…, limit: int=…) -> TicketListResponse`
- `async load_and_authorize_ticket(session: Session, *, actor: Actor, ticket_key: str, action: str) -> tuple[Ticket, Project, str | None]`
- `async rebalance_project_ranks(session: Session, project_id: UUID) -> None`
- `async soft_delete_ticket(session: Session, *, ticket: Ticket, project: Project, role: str | None, actor: Actor, if_match: str | None=…, actor_ip: str | None=…, request_id: str | None=…) -> None`
- `async transition_ticket(session: Session, *, ticket: Ticket, project: Project, role: str | None, actor: Actor, payload: TicketTransitionRequest, if_match: str | None, actor_ip: str | None=…, request_id: str | None=…) -> TicketTransitionResponse`
- `async update_ticket(session: Session, *, ticket: Ticket, project: Project, role: str | None, actor: Actor, payload: TicketUpdateRequest, if_match: str | None, actor_ip: str | None=…, request_id: str | None=…) -> TicketDetailResponse`
### `workflows/service.py`
- `async instantiate_workflow_for_project(session: Session, *, project_id: UUID, template_data: dict[str, Any]) -> WorkflowConfig`
- `async get_workflow_statuses(session: Session, project_id: UUID) -> list[WorkflowStatus]`

## 2. RBAC Policy Matrix (`rbac/policy_matrix.py`)
- **Global Roles:** `ORG_ADMIN`, `ORG_AUDITOR`, `ORG_MEMBER`
- **Project Roles:** `PROJECT_ADMIN`, `PROJECT_LEAD`, `QA_REVIEWER`, `CONTRIBUTOR`, `VIEWER`, `NON_MEMBER`
- **Global Actions (18):** `org.settings:read`, `org.settings:write`, `users:list_directory`, `users:create`, `users:deactivate`, `users:reset_password`, `users:update_role`, `users:revoke_any_session`, `projects:create`, `projects:list_all_registry`, `audit_log:read`, `audit_log:export`, `diagnostics:read`, `slack_global:manage`, `feature_flags:read`, `feature_flags:write`, `profile:self`, `projects:list_mine`
- **Project Actions (22):** `project:read`, `project:update_settings`, `project:manage_labels`, `project:archive`, `project:unarchive`,
  `project:delete`, `membership:list`, `membership:manage`, `slack_binding:read`, `slack_binding:configure`,
  `sprint:read`, `sprint:manage`, `ticket:create`, `ticket:read`, `ticket:edit_core`, `ticket:transition_work`,
  `ticket:transition_qa_approve`, `ticket:bulk_mutate`, `comment:create`, `attachment:upload`, `reports:read`,
  `import:execute`

## 3. FastAPI Routers (`main.py`)
- `identity.router` -> `/api/v1` tags=['auth']
- `identity.admin_router` -> `/api/v1/admin/users` tags=['admin-users']
- `identity.setup_router` -> `/api/v1/setup` tags=['setup']
- `projects.router` -> `/api/v1` tags=['projects']
- `projects.members_router` -> `/api/v1/projects/{key}/members` tags=['project-members']
- `projects.feature_flags_router` -> `/api/v1/admin/feature-flags` tags=['feature-flags']
- `audit.router` -> `/api/v1/admin/audit-events` tags=['audit']
- `tickets.router` -> `/api/v1` tags=['tickets']
- `tickets.collaboration_router` -> `/api/v1` tags=['tickets']
- `tickets.search_router` -> `/api/v1` tags=['search']
- `attachments.router` -> `/api/v1` tags=['attachments']
- `notifications.router` -> `/api/v1/notifications` tags=['notifications']
- `notifications.slack_router` -> `/api/v1` tags=['slack']
- `sprints.router` -> `/api/v1` tags=['sprints']
- `reports.router` -> `/api/v1` tags=['reports']
- `imports.router` -> `/api/v1` tags=['imports']
- `diagnostics.router` -> `/api/v1/admin` tags=['diagnostics']

## 4. Module Boundaries (`pyproject.toml` `import-linter`)
- `shared` !-> `identity, rbac, audit, projects, workflows, sprints, tickets, attachments, notifications, reports, imports`
- `audit` !-> `identity.models, projects, tickets`
- `identity` !-> `projects, workflows, sprints, tickets, attachments, notifications, reports, imports`
- `rbac` !-> `projects, workflows, tickets, sprints`
- `workflows` !-> `identity, rbac, projects, tickets`
