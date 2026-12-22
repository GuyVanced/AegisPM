import { ApiError } from "../../shared/apiClient";

export type SprintStatus = "PLANNED" | "ACTIVE" | "COMPLETED" | "ARCHIVED";
export type RolloverDestination = "BACKLOG" | "NEXT_SPRINT";
export type ScopeChangeType = "ADDED" | "REMOVED";

export interface SprintSummaryMetrics {
  total_tickets: number;
  completed_tickets: number;
  incomplete_tickets: number;
  total_points: number;
  completed_points: number;
  incomplete_points: number;
  scope_added_count: number;
  scope_removed_count: number;
}

export interface SprintRead {
  id: string;
  project_id: string;
  name: string;
  goal: string;
  status: SprintStatus;
  start_date: string | null;
  end_date: string | null;
  capacity_points: number | null;
  committed_points: number;
  started_at: string | null;
  completed_at: string | null;
  version: number;
  created_at: string;
  updated_at: string;
  metrics: SprintSummaryMetrics;
}

export interface SprintListResponse {
  items: SprintRead[];
  total: number;
}

export interface SprintCreatePayload {
  name: string;
  goal?: string;
  start_date?: string | null;
  end_date?: string | null;
  capacity_points?: number | null;
}

export interface SprintUpdatePayload {
  name?: string;
  goal?: string;
  start_date?: string | null;
  end_date?: string | null;
  capacity_points?: number | null;
}

export interface SprintStartPayload {
  start_date?: string | null;
  end_date?: string | null;
  goal?: string | null;
}

export interface SprintCompletePayload {
  rollover_destination: RolloverDestination;
  target_sprint_id?: string | null;
}

export interface SprintSnapshotRead {
  id: string;
  sprint_id: string;
  project_id: string;
  snapshot_date: string;
  total_points: number;
  completed_points: number;
  scope_added_points: number;
  scope_removed_points: number;
  metrics_json: Record<string, unknown>;
  created_at: string;
}

export interface SprintCompleteResponse {
  sprint: SprintRead;
  snapshot: SprintSnapshotRead;
  rolled_over_ticket_count: number;
  rolled_over_ticket_keys: string[];
  rollover_destination: RolloverDestination;
  target_sprint_id: string | null;
}

export interface SprintScopeEventRead {
  id: string;
  sprint_id: string;
  project_id: string;
  ticket_id: string;
  ticket_key: string | null;
  change_type: ScopeChangeType;
  story_points_at_change: number | null;
  actor_id: string | null;
  created_at: string;
}

export interface SprintScopeEventListResponse {
  items: SprintScopeEventRead[];
}

export interface SprintTicketItem {
  id: string;
  key: string;
  type: string;
  title: string;
  status_key: string;
  priority: string;
  story_points: number | null;
  assignee_id: string | null;
  sprint_id: string | null;
  rank: string;
  version: number;
}

export interface SprintTicketListResponse {
  items: SprintTicketItem[];
  next_cursor: string | null;
  total_estimate: number;
}

export interface SprintProjectOverview {
  project: {
    id: string;
    key: string;
    name: string;
    template_type: string;
    status: string;
    sprints_enabled: boolean;
    qa_gate_enabled: boolean;
  };
  permissions: Record<string, boolean>;
  statuses: Array<{
    status_key: string;
    display_name: string;
    category: string;
    position: number;
  }>;
  my_role: string | null;
}

export function computeTicketTotals(items: SprintTicketItem[]): { count: number; points: number } {
  let points = 0;
  for (const item of items) {
    points += item.story_points ?? 0;
  }
  return { count: items.length, points };
}

export function formatSprintError(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return `${err.title}: ${err.detail}`;
  }
  return fallback;
}
