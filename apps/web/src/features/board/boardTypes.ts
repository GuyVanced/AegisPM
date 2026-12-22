import type { components } from "../../api/generated";
import { ApiError } from "../../shared/apiClient";

export type BoardTicket = components["schemas"]["TicketRead"];
export type BoardTicketListResponse = components["schemas"]["TicketListResponse"];
export type BoardTicketUpdatePayload = components["schemas"]["TicketUpdateRequest"];
export type BoardTicketTransitionPayload = components["schemas"]["TicketTransitionRequest"];

export interface BoardTransitionInput {
  to_status: string;
  blocker_reason?: string | null;
  resolution?: string | null;
  reason?: string | null;
  fast_close?: boolean;
  override_unfinished_subtasks?: boolean;
}

export type SwimlaneMode = "none" | "assignee" | "epic" | "priority";
export type DensityMode = "comfortable" | "compact";

export interface BoardWorkflowStatus {
  status_key: string;
  display_name: string;
  category: string;
  position: number;
  wip_limit: number | null;
}

export interface BoardOverviewSummary {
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
  statuses: BoardWorkflowStatus[];
  member_count: number;
  labels: Array<{ id: string; name: string; color_token: string }>;
  my_role: string | null;
}

export interface BoardMember {
  id: string;
  user_id: string;
  email: string;
  display_name: string;
  role: string;
}

export interface BoardSprintSummary {
  id: string;
  name: string;
  goal: string;
  status: "PLANNED" | "ACTIVE" | "COMPLETED" | "ARCHIVED";
  start_date: string | null;
  end_date: string | null;
}

export interface BoardSprintListResponse {
  items: BoardSprintSummary[];
  total: number;
}

export interface SwimlaneGroup {
  id: string;
  label: string;
  tickets: BoardTicket[];
}

export interface PendingGuardTransition {
  ticket: BoardTicket;
  targetStatus: string;
  targetDisplayName: string;
  requiresBlockerReason: boolean;
  requiresResolution: boolean;
  requiresReason: boolean;
  allowFastClose: boolean;
  unfinishedSubtasks: number;
}

export interface BoardToast {
  id: number;
  tone: "success" | "error";
  message: string;
  requestId?: string | null;
}

export const PRIORITY_ORDER = ["URGENT", "HIGH", "MEDIUM", "LOW"] as const;

export const FALLBACK_BOARD_STATUSES: BoardWorkflowStatus[] = [
  { status_key: "TODO", display_name: "To Do", category: "TODO", position: 1, wip_limit: null },
  { status_key: "IN_PROGRESS", display_name: "In Progress", category: "IN_PROGRESS", position: 2, wip_limit: null },
  { status_key: "IN_REVIEW", display_name: "In Review", category: "IN_PROGRESS", position: 3, wip_limit: null },
  { status_key: "BLOCKED", display_name: "Blocked", category: "BLOCKED", position: 4, wip_limit: null },
  { status_key: "DONE", display_name: "Done", category: "DONE", position: 5, wip_limit: null },
];

export function groupTicketsBySwimlane(
  tickets: BoardTicket[],
  mode: SwimlaneMode,
  members: BoardMember[]
): SwimlaneGroup[] {
  if (mode === "none") {
    return [{ id: "all", label: "All tickets", tickets }];
  }

  if (mode === "priority") {
    return PRIORITY_ORDER.map((priority) => ({
      id: `priority:${priority}`,
      label: priority.charAt(0) + priority.slice(1).toLowerCase(),
      tickets: tickets.filter((t) => t.priority === priority),
    })).filter((group) => group.tickets.length > 0);
  }

  if (mode === "assignee") {
    const memberMap = new Map(members.map((m) => [m.user_id, m.display_name]));
    const buckets = new Map<string, SwimlaneGroup>();
    for (const ticket of tickets) {
      const id = ticket.assignee_id ?? "__unassigned__";
      const label = ticket.assignee_id ? memberMap.get(ticket.assignee_id) ?? "Assigned member" : "Unassigned";
      const existing = buckets.get(id);
      if (existing) {
        existing.tickets.push(ticket);
      } else {
        buckets.set(id, { id: `assignee:${id}`, label, tickets: [ticket] });
      }
    }
    return [...buckets.values()].sort((a, b) => {
      if (a.id === "assignee:__unassigned__") return 1;
      if (b.id === "assignee:__unassigned__") return -1;
      return a.label.localeCompare(b.label);
    });
  }

  // Swimlane mode === "epic"
  const epicTitles = new Map<string, string>();
  for (const ticket of tickets) {
    if (ticket.type === "EPIC") {
      epicTitles.set(ticket.id, `${ticket.key}: ${ticket.title}`);
    }
  }
  const buckets = new Map<string, SwimlaneGroup>();
  for (const ticket of tickets) {
    const epicKey = ticket.type === "EPIC" ? ticket.id : ticket.epic_id ?? "__no_epic__";
    const label =
      epicKey === "__no_epic__"
        ? "No Epic"
        : epicTitles.get(epicKey) ?? `Epic ${epicKey.slice(0, 8)}`;
    const existing = buckets.get(epicKey);
    if (existing) {
      existing.tickets.push(ticket);
    } else {
      buckets.set(epicKey, { id: `epic:${epicKey}`, label, tickets: [ticket] });
    }
  }
  return [...buckets.values()].sort((a, b) => {
    if (a.id === "epic:__no_epic__") return 1;
    if (b.id === "epic:__no_epic__") return -1;
    return a.label.localeCompare(b.label);
  });
}

export function reorderBoardColumnItems(
  allItems: BoardTicket[],
  ticketKey: string,
  columnStatus: string,
  targetIndex: number
): BoardTicket[] {
  const columnItems = allItems.filter((t) => t.status_key === columnStatus);
  const fromIndex = columnItems.findIndex((t) => t.key === ticketKey);
  if (fromIndex < 0 || targetIndex < 0 || targetIndex >= columnItems.length || fromIndex === targetIndex) {
    return allItems;
  }
  const reorderedColumn = [...columnItems];
  const [moved] = reorderedColumn.splice(fromIndex, 1);
  if (!moved) return allItems;
  reorderedColumn.splice(targetIndex, 0, moved);

  let cursor = 0;
  return allItems.map((item) => {
    if (item.status_key !== columnStatus) return item;
    const nextItem = reorderedColumn[cursor];
    cursor += 1;
    return nextItem ?? item;
  });
}

export function computeColumnReorderPayload(
  columnItems: BoardTicket[],
  fromIndex: number,
  toIndex: number
): BoardTicketUpdatePayload {
  const next = [...columnItems];
  const [moved] = next.splice(fromIndex, 1);
  if (moved) next.splice(toIndex, 0, moved);
  const prevNeighbor = next[toIndex - 1];
  const nextNeighbor = next[toIndex + 1];
  const body: BoardTicketUpdatePayload = {};
  if (prevNeighbor) body.after_ticket_key = prevNeighbor.key;
  if (nextNeighbor) body.before_ticket_key = nextNeighbor.key;
  return body;
}

export function detectTransitionGuard(
  ticket: BoardTicket,
  targetStatus: string,
  targetDisplayName: string
): PendingGuardTransition | null {
  const unfinishedSubtasks = Math.max(
    0,
    ticket.subtask_summary.total - ticket.subtask_summary.completed
  );
  if (targetStatus === "BLOCKED") {
    return {
      ticket,
      targetStatus,
      targetDisplayName,
      requiresBlockerReason: true,
      requiresResolution: false,
      requiresReason: false,
      allowFastClose: false,
      unfinishedSubtasks: 0,
    };
  }
  if (targetStatus === "CANCELLED") {
    return {
      ticket,
      targetStatus,
      targetDisplayName,
      requiresBlockerReason: false,
      requiresResolution: true,
      requiresReason: true,
      allowFastClose: false,
      unfinishedSubtasks: 0,
    };
  }
  if (ticket.status_key === "DONE" || ticket.status_key === "CANCELLED") {
    return {
      ticket,
      targetStatus,
      targetDisplayName,
      requiresBlockerReason: false,
      requiresResolution: false,
      requiresReason: true,
      allowFastClose: false,
      unfinishedSubtasks: 0,
    };
  }
  if (targetStatus === "DONE") {
    const isDirectClose = ticket.status_key === "TODO" || ticket.status_key === "IN_PROGRESS";
    return {
      ticket,
      targetStatus,
      targetDisplayName,
      requiresBlockerReason: false,
      requiresResolution: true,
      requiresReason: false,
      allowFastClose: isDirectClose,
      unfinishedSubtasks,
    };
  }
  return null;
}

export function formatBoardError(err: unknown, fallback: string): { message: string; requestId: string | null } {
  if (err instanceof ApiError) {
    if (err.status === 409) {
      return {
        message: `Conflict: ${err.detail || "Ticket was updated elsewhere. Restored server state."}`,
        requestId: err.requestId,
      };
    }
    return {
      message: err.detail || err.title || fallback,
      requestId: err.requestId,
    };
  }
  return { message: fallback, requestId: null };
}
