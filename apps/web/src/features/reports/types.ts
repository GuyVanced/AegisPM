export interface BurndownPoint {
  point_date: string;
  ideal_points: number;
  remaining_points: number;
  completed_points: number;
  total_points: number;
  remaining_tickets: number;
  total_tickets: number;
  scope_added_points: number;
  scope_removed_points: number;
}

export interface BurndownScopeMarker {
  event_date: string;
  change_type: string;
  ticket_key: string;
  story_points: number;
}

export interface SprintBurndownResponse {
  project_key: string;
  sprint_id: string | null;
  sprint_name: string | null;
  sprint_status: string | null;
  start_date: string | null;
  end_date: string | null;
  committed_points: number;
  points: BurndownPoint[];
  scope_markers: BurndownScopeMarker[];
}

export interface VelocitySprintBar {
  sprint_id: string;
  sprint_name: string;
  snapshot_date: string;
  committed_points: number;
  completed_points: number;
  scope_added_points: number;
  scope_removed_points: number;
  rollover_count: number;
}

export interface SprintVelocityResponse {
  project_key: string;
  sprints: VelocitySprintBar[];
  average_committed_points: number;
  average_completed_points: number;
  completion_rate_pct: number;
}

export interface AgingTicketItem {
  ticket_id: string;
  key: string;
  title: string;
  status_key: string;
  priority: string;
  assignee_name: string | null;
  days_in_status: number;
  is_blocked: boolean;
}

export interface StatusAgingBucket {
  status_key: string;
  ticket_count: number;
  avg_days: number;
  max_days: number;
}

export interface CycleTimeReportResponse {
  project_key: string;
  window_days: number;
  aging_threshold_days: number;
  sample_size: number;
  median_days: number;
  p85_days: number;
  status_buckets: StatusAgingBucket[];
  stuck_tickets: AgingTicketItem[];
}

export interface WorkloadMemberRow {
  user_id: string | null;
  display_name: string;
  email: string | null;
  role: string | null;
  active_tickets: number;
  in_progress_tickets: number;
  blocked_tickets: number;
  story_points: number;
  overloaded: boolean;
}

export interface WorkloadReportResponse {
  project_key: string;
  overload_ticket_threshold: number;
  overload_points_threshold: number;
  members: WorkloadMemberRow[];
}

export interface PortfolioProjectSummary {
  project_id: string;
  project_key: string;
  project_name: string;
  template_type: string;
  sprints_enabled: boolean;
  total_active_tickets: number;
  todo_count: number;
  in_progress_count: number;
  blocked_count: number;
  in_review_count: number;
  done_count: number;
  overdue_count: number;
  active_sprint_name: string | null;
  active_sprint_progress_pct: number | null;
  slack_status: string;
}

export interface PortfolioResponse {
  projects: PortfolioProjectSummary[];
  total_projects: number;
  total_active_tickets: number;
  total_blocked_tickets: number;
  total_overdue_tickets: number;
}
