import type { components } from "../../api/generated";
import { ApiError } from "../../shared/apiClient";
import type { TicketFilterParams } from "../../shared/queryKeys";

export type TicketItem = components["schemas"]["TicketRead"];
export type TicketListResponse = components["schemas"]["TicketListResponse"];
export type SavedViewItem = components["schemas"]["SavedViewRead"];
export type SavedViewListResponse = components["schemas"]["SavedViewListResponse"];
export type TicketUpdatePayload = components["schemas"]["TicketUpdateRequest"];
export type TicketTransitionPayload = components["schemas"]["TicketTransitionRequest"];
export type TicketBulkMutatePayload = components["schemas"]["TicketBulkMutateRequest"];
export type TicketBulkMutateResponse = components["schemas"]["TicketBulkMutateResponse"];
export type BulkTicketFailure = components["schemas"]["BulkTicketFailure"];

export interface BacklogSprintSummary {
  id: string;
  name: string;
  status: "PLANNED" | "ACTIVE" | "COMPLETED" | "ARCHIVED";
}

export interface BacklogSprintListResponse {
  items: BacklogSprintSummary[];
  total: number;
}

export interface ProjectMemberItem {
  id: string;
  user_id: string;
  email: string;
  display_name: string;
  role: string;
}

export interface ProjectOverviewSummary {
  project: {
    id: string;
    key: string;
    name: string;
    description: string | null;
    template_type: string;
    status: string;
    sprints_enabled: boolean;
    qa_gate_enabled: boolean;
    auditor_visible: boolean;
  };
  permissions: Record<string, boolean>;
  statuses: Array<{ status_key: string; display_name: string; category: string; position: number }>;
  member_count: number;
  labels: Array<{ id: string; name: string; color_token: string }>;
  my_role: string | null;
}

export const DEFAULT_SORT = "rank";
export const DEFAULT_ORDER = "asc";
export const ALLOWED_SORTS = ["rank", "priority", "updated_at", "created_at", "due_date", "ticket_number"] as const;
export const TICKET_PRIORITIES = ["URGENT", "HIGH", "MEDIUM", "LOW"] as const;
export const TICKET_TYPES = ["EPIC", "STORY", "TASK", "BUG", "DESIGN", "OPS"] as const;

export const FALLBACK_STATUSES = [
  { status_key: "BACKLOG", display_name: "Backlog" },
  { status_key: "TODO", display_name: "To Do" },
  { status_key: "IN_PROGRESS", display_name: "In Progress" },
  { status_key: "IN_REVIEW", display_name: "In Review" },
  { status_key: "BLOCKED", display_name: "Blocked" },
  { status_key: "DONE", display_name: "Done" },
];

export function parseBacklogFilters(searchQueryString: string): TicketFilterParams {
  const qs = searchQueryString.startsWith("?") ? searchQueryString.slice(1) : searchQueryString;
  const params = new URLSearchParams(qs);
  const filters: TicketFilterParams = {};

  const statuses = params.getAll("status").filter(Boolean);
  if (statuses.length > 0) filters.status = statuses;
  const priorities = params.getAll("priority").filter(Boolean);
  if (priorities.length > 0) filters.priority = priorities;
  const types = params.getAll("type").filter(Boolean);
  if (types.length > 0) filters.type = types;

  const assigneeId = params.get("assignee_id")?.trim();
  if (assigneeId) filters.assignee_id = assigneeId;
  if (params.get("unassigned") === "true") filters.unassigned = true;

  const labelId = params.get("label_id")?.trim();
  if (labelId) filters.label_id = labelId;
  if (params.get("top_level_only") === "true") filters.top_level_only = true;

  const q = params.get("q");
  if (q && q.length > 0) filters.q = q;

  const sort = params.get("sort");
  if (sort && (ALLOWED_SORTS as readonly string[]).includes(sort)) filters.sort = sort;

  const order = params.get("order");
  if (order === "asc" || order === "desc") filters.order = order;

  return filters;
}

function appendFilterParams(params: URLSearchParams, filters: TicketFilterParams, trimQ: boolean): void {
  for (const s of filters.status ?? []) if (s) params.append("status", s);
  for (const p of filters.priority ?? []) if (p) params.append("priority", p);
  for (const t of filters.type ?? []) if (t) params.append("type", t);
  if (filters.unassigned) params.set("unassigned", "true");
  else if (filters.assignee_id) params.set("assignee_id", filters.assignee_id);
  if (filters.label_id) params.set("label_id", filters.label_id);
  if (filters.top_level_only) params.set("top_level_only", "true");
  const qVal = trimQ ? filters.q?.trim() : filters.q;
  if (qVal) params.set("q", qVal);
}

export function serializeBacklogFilters(filters: TicketFilterParams): string {
  const params = new URLSearchParams();
  appendFilterParams(params, filters, false);
  if (filters.sort && filters.sort !== DEFAULT_SORT) params.set("sort", filters.sort);
  if (filters.order && filters.order !== DEFAULT_ORDER) params.set("order", filters.order);
  const str = params.toString();
  return str ? `?${str}` : "";
}

export function buildBacklogUrl(projectKey: string, filters: TicketFilterParams): string {
  return `/p/${encodeURIComponent(projectKey)}/backlog${serializeBacklogFilters(filters)}`;
}

export function buildTicketsApiUrl(projectKey: string, filters: TicketFilterParams): string {
  const params = new URLSearchParams();
  appendFilterParams(params, filters, true);
  params.set("sort", filters.sort ?? DEFAULT_SORT);
  params.set("order", filters.order ?? DEFAULT_ORDER);
  return `/api/v1/projects/${encodeURIComponent(projectKey)}/tickets?${params.toString()}`;
}

export function filtersToSavedViewParams(
  filters: TicketFilterParams
): Record<string, string | string[] | boolean> {
  const out: Record<string, string | string[] | boolean> = {};
  if (filters.status?.length) out.status = filters.status;
  if (filters.priority?.length) out.priority = filters.priority;
  if (filters.type?.length) out.type = filters.type;
  if (filters.unassigned) out.unassigned = true;
  else if (filters.assignee_id) out.assignee_id = filters.assignee_id;
  if (filters.label_id) out.label_id = filters.label_id;
  if (filters.top_level_only) out.top_level_only = true;
  if (filters.q?.trim()) out.q = filters.q.trim();
  if (filters.sort && filters.sort !== DEFAULT_SORT) out.sort = filters.sort;
  if (filters.order && filters.order !== DEFAULT_ORDER) out.order = filters.order;
  return out;
}

function toStringArray(value: unknown): string[] | undefined {
  if (Array.isArray(value)) {
    const items = value.filter((v): v is string => typeof v === "string" && v.length > 0);
    return items.length > 0 ? items : undefined;
  }
  return typeof value === "string" && value.length > 0 ? [value] : undefined;
}

export function savedViewParamsToFilters(params: Record<string, unknown>): TicketFilterParams {
  const filters: TicketFilterParams = {};
  const status = toStringArray(params.status);
  if (status) filters.status = status;
  const priority = toStringArray(params.priority);
  if (priority) filters.priority = priority;
  const type = toStringArray(params.type);
  if (type) filters.type = type;
  if (params.unassigned === true || params.unassigned === "true") filters.unassigned = true;
  else if (typeof params.assignee_id === "string" && params.assignee_id) filters.assignee_id = params.assignee_id;
  if (typeof params.label_id === "string" && params.label_id) filters.label_id = params.label_id;
  if (params.top_level_only === true || params.top_level_only === "true") filters.top_level_only = true;
  if (typeof params.q === "string" && params.q) filters.q = params.q;
  if (typeof params.sort === "string" && (ALLOWED_SORTS as readonly string[]).includes(params.sort)) {
    filters.sort = params.sort;
  }
  if (params.order === "asc" || params.order === "desc") filters.order = params.order;
  return filters;
}

export function hasActiveFilters(filters: TicketFilterParams): boolean {
  return Boolean(
    filters.status?.length ||
      filters.priority?.length ||
      filters.type?.length ||
      filters.assignee_id ||
      filters.unassigned ||
      filters.label_id ||
      filters.top_level_only ||
      filters.q ||
      (filters.sort && filters.sort !== DEFAULT_SORT) ||
      (filters.order && filters.order !== DEFAULT_ORDER)
  );
}

export function reorderItems<T>(items: T[], fromIndex: number, toIndex: number): T[] {
  const next = [...items];
  const [moved] = next.splice(fromIndex, 1);
  if (moved !== undefined) next.splice(toIndex, 0, moved);
  return next;
}

export function computeReorderPayload(
  items: TicketItem[],
  fromIndex: number,
  toIndex: number,
  sortOrder: string
): TicketUpdatePayload {
  const nextItems = reorderItems(items, fromIndex, toIndex);
  const prevNeighbor = nextItems[toIndex - 1];
  const nextNeighbor = nextItems[toIndex + 1];
  const afterKey = sortOrder === "asc" ? prevNeighbor?.key : nextNeighbor?.key;
  const beforeKey = sortOrder === "asc" ? nextNeighbor?.key : prevNeighbor?.key;
  const body: TicketUpdatePayload = {};
  if (afterKey) body.after_ticket_key = afterKey;
  if (beforeKey) body.before_ticket_key = beforeKey;
  return body;
}

export function formatMutationError(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    if (err.status === 409) {
      return `Conflict: ${err.detail || "Ticket was updated elsewhere. Reloaded latest server state."}`;
    }
    return err.detail || err.title || fallback;
  }
  return fallback;
}
