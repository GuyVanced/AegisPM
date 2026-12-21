import type { components } from "../../api/generated";
import { ApiError } from "../../shared/apiClient";
import type { TicketTransitionPayload, TicketUpdatePayload } from "./backlogFilters";

export type TransitionInput = Pick<TicketTransitionPayload, "to_status"> &
  Partial<Omit<TicketTransitionPayload, "to_status" | "version">>;

export type TicketDetailResponse = components["schemas"]["TicketDetailResponse"];
export type AllowedTransitionRead = components["schemas"]["AllowedTransitionRead"];
export type AllowedTransitionsResponse = components["schemas"]["AllowedTransitionsResponse"];
export type TicketTransitionResponse = components["schemas"]["TicketTransitionResponse"];
export type TicketLinkRead = components["schemas"]["TicketLinkRead"];
export type TicketLinkListResponse = components["schemas"]["TicketLinkListResponse"];
export type TicketLinkCreateRequest = components["schemas"]["TicketLinkCreateRequest"];
export type TicketWatcherListResponse = components["schemas"]["TicketWatcherListResponse"];
export type WatchToggleResponse = components["schemas"]["WatchToggleResponse"];
export type CommentRead = components["schemas"]["CommentRead"];
export type CommentListResponse = components["schemas"]["CommentListResponse"];
export type TicketActivityItem = components["schemas"]["TicketActivityItem"];
export type TicketActivityListResponse = components["schemas"]["TicketActivityListResponse"];
export type AttachmentRead = components["schemas"]["AttachmentRead"];
export type AttachmentListResponse = components["schemas"]["AttachmentListResponse"];
export type SubtaskCreateRequest = components["schemas"]["SubtaskCreateRequest"];

export const LINK_CREATE_TYPES = [
  { value: "BLOCKS", label: "Blocks" },
  { value: "BLOCKED_BY", label: "Blocked by" },
  { value: "RELATES_TO", label: "Relates to" },
  { value: "DUPLICATES", label: "Duplicates" },
] as const;

export interface ConflictFieldDiff {
  field: string;
  label: string;
  localValue: string;
  serverValue: string;
}

export interface TicketConflictState {
  attemptedVersion: number;
  pendingPayload: TicketUpdatePayload;
  localDraft: {
    title?: string;
    description_md?: string;
  };
  serverState: TicketDetailResponse;
  detail: string;
}

export function isVersionConflictError(
  err: unknown
): err is ApiError & { latestServerState: TicketDetailResponse } {
  return (
    err instanceof ApiError &&
    err.status === 409 &&
    typeof err.latestServerState === "object" &&
    err.latestServerState !== null &&
    "version" in err.latestServerState &&
    "key" in err.latestServerState
  );
}

function displayValue(val: unknown): string {
  if (val === null || val === undefined || val === "") {
    return "(empty)";
  }
  if (Array.isArray(val)) {
    return val.length > 0 ? val.join(", ") : "(none)";
  }
  return String(val);
}

const DIFF_FIELDS: Array<{ key: keyof TicketUpdatePayload; label: string }> = [
  { key: "title", label: "Title" },
  { key: "description_md", label: "Description" },
  { key: "type", label: "Type" },
  { key: "priority", label: "Priority" },
  { key: "assignee_id", label: "Assignee" },
  { key: "story_points", label: "Story Points" },
  { key: "due_date", label: "Due Date" },
  { key: "label_ids", label: "Labels" },
];

export function computeConflictDiffs(
  pendingPayload: TicketUpdatePayload,
  serverState: TicketDetailResponse
): ConflictFieldDiff[] {
  const diffs: ConflictFieldDiff[] = [];
  for (const { key, label } of DIFF_FIELDS) {
    if (!(key in pendingPayload) || pendingPayload[key] === undefined) {
      continue;
    }
    const localVal = pendingPayload[key];
    const serverVal =
      key === "label_ids"
        ? serverState.labels.map((l) => l.id)
        : (serverState as Record<string, unknown>)[key];
    const localStr = displayValue(localVal);
    const serverStr = displayValue(serverVal);
    if (localStr !== serverStr) {
      diffs.push({
        field: key,
        label,
        localValue: localStr,
        serverValue: serverStr,
      });
    }
  }
  if (diffs.length === 0) {
    diffs.push({
      field: "version",
      label: "Version",
      localValue: `v${pendingPayload.version ?? "?"}`,
      serverValue: `v${serverState.version}`,
    });
  }
  return diffs;
}

export function formatDurationSeconds(sec: number): string {
  if (!Number.isFinite(sec) || sec <= 0) return "0m";
  const totalMinutes = Math.floor(sec / 60);
  const days = Math.floor(totalMinutes / (60 * 24));
  const hours = Math.floor((totalMinutes % (60 * 24)) / 60);
  const minutes = totalMinutes % 60;
  if (days > 0) return `${days}d ${hours}h`;
  if (hours > 0) return `${hours}h ${minutes}m`;
  return `${Math.max(1, minutes)}m`;
}

export function computeCycleAndLeadTime(ticket: TicketDetailResponse): {
  leadTime: string;
  cycleTime: string;
  blockedTime: string;
} {
  const createdMs = Date.parse(ticket.created_at);
  const startedMs = ticket.started_at ? Date.parse(ticket.started_at) : NaN;
  const completedMs = ticket.completed_at ? Date.parse(ticket.completed_at) : NaN;
  const endMs = Number.isFinite(completedMs) ? completedMs : Date.now();

  const leadSec = Number.isFinite(createdMs) ? Math.max(0, Math.floor((endMs - createdMs) / 1000)) : 0;
  const cycleSec = Number.isFinite(startedMs) ? Math.max(0, Math.floor((endMs - startedMs) / 1000)) : 0;

  return {
    leadTime: Number.isFinite(createdMs) ? formatDurationSeconds(leadSec) : "—",
    cycleTime: Number.isFinite(startedMs) ? formatDurationSeconds(cycleSec) : "Not started",
    blockedTime: ticket.blocked_duration_sec > 0 ? formatDurationSeconds(ticket.blocked_duration_sec) : "0m",
  };
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
