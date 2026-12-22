export interface QuietHoursConfig {
  enabled?: boolean;
  start?: string;
  end?: string;
  timezone?: string;
  weekends?: boolean;
  urgent_bypass?: boolean;
}

export interface SlackBindingRead {
  id: string;
  project_id: string;
  slack_channel_id: string;
  slack_channel_name: string;
  is_private: boolean;
  allow_public_channel: boolean;
  status: "ACTIVE" | "DEGRADED" | "DISABLED" | string;
  token_configured: boolean;
  token_fingerprint: string | null;
  quiet_hours_json: QuietHoursConfig;
  digest_time_local: string;
  last_verified_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface SlackBindingListResponse {
  items: SlackBindingRead[];
}

export interface SlackBindingCreateRequest {
  slack_channel_id: string;
  allow_public_channel: boolean;
  override_bot_token?: string | null;
  quiet_hours_json: QuietHoursConfig;
  digest_time_local: string;
}

export interface SlackBindingUpdateRequest {
  allow_public_channel?: boolean;
  status?: "ACTIVE" | "DISABLED";
  override_bot_token?: string | null;
  clear_override_token?: boolean;
  quiet_hours_json?: QuietHoursConfig;
  digest_time_local?: string;
}

export interface NotificationRuleRead {
  id: string | null;
  binding_id: string;
  event_type: string;
  enabled: boolean;
  delivery_mode: "REALTIME" | "DIGEST";
  filter_json: Record<string, unknown>;
  coalesce_sec: number;
}

export interface NotificationRuleListResponse {
  items: NotificationRuleRead[];
}

export interface NotificationRuleItemUpdate {
  event_type: string;
  enabled: boolean;
  delivery_mode: "REALTIME" | "DIGEST";
  filter_json: Record<string, unknown>;
}

export interface SlackTestRequest {
  binding_id?: string | null;
  slack_channel_id?: string | null;
  allow_public_channel?: boolean;
  override_bot_token?: string | null;
}

export interface SlackTestResponse {
  ok: boolean;
  channel_id: string;
  channel_name: string | null;
  is_private: boolean | null;
  is_member: boolean | null;
  verified_at: string;
  message_ts: string | null;
}

export interface SlackDeliveryRead {
  id: string;
  outbox_id: string;
  project_id: string;
  binding_id: string;
  event_type: string;
  outbox_status: string;
  attempt_number: number;
  status: string;
  http_status: number | null;
  latency_ms: number | null;
  error_code: string | null;
  error_message: string | null;
  provider_message_ts: string | null;
  created_at: string;
}

export interface SlackDeliveryListResponse {
  items: SlackDeliveryRead[];
  total_count: number;
}

export interface OutboxRetryResponse {
  outbox_id: string;
  status: string;
  attempts: number;
  next_attempt_at: string;
}

export interface SlackProjectOverview {
  project: {
    id: string;
    key: string;
    name: string;
    status: string;
    sprints_enabled: boolean;
  };
  permissions: Record<string, boolean>;
  my_role: string | null;
}

export const EVENT_CATALOGUE_META: Record<string, { label: string; description: string }> = {
  "ticket.blocked": {
    label: "Ticket Blocked",
    description: "Immediate alert when a ticket enters BLOCKED with blocker reason.",
  },
  "ticket.unblocked": {
    label: "Ticket Unblocked",
    description: "Notify when a previously blocked ticket resumes active work.",
  },
  "ticket.assigned": {
    label: "Ticket Assigned",
    description: "High-signal assignment alerts (default: URGENT & HIGH priority).",
  },
  "ticket.mentioned": {
    label: "User @Mentioned",
    description: "Alert when a member is mentioned in comments or descriptions.",
  },
  "ticket.status_changed": {
    label: "Milestone Status Transition",
    description: "Notify on review/QA/completion transitions (IN_REVIEW, QA_READY, DONE).",
  },
  "sprint.started": {
    label: "Sprint Started",
    description: "Post sprint goal, duration, and committed scope on sprint start.",
  },
  "sprint.completed": {
    label: "Sprint Completed",
    description: "Post completion summary and rollover count when a sprint closes.",
  },
  "ticket.overdue_digest": {
    label: "Daily Overdue & Blocked Digest",
    description: "Single daily summary at configured local digest time.",
  },
  "ticket.comment_added": {
    label: "Comment Added",
    description: "Optional comment notifications (off by default to prevent noise).",
  },
};
