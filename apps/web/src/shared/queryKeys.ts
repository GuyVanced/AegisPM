import { QueryClient } from "@tanstack/react-query";

export interface TicketFilterParams {
  status?: string[];
  priority?: string[];
  type?: string[];
  assignee_id?: string;
  unassigned?: boolean;
  label_id?: string;
  epic_id?: string;
  parent_ticket_id?: string;
  sprint_id?: string;
  backlog_only?: boolean;
  top_level_only?: boolean;
  q?: string;
  sort?: string;
  order?: string;
  cursor?: string;
  limit?: number;
}

export interface SearchQueryParams {
  q: string;
  project_key?: string;
  status?: string[];
  priority?: string[];
  type?: string[];
  cursor?: string;
  limit?: number;
}

export const queryKeys = {
  me: ["me"] as const,
  projects: {
    all: ["projects"] as const,
    detail: (projectKey: string) => ["projects", projectKey] as const,
    members: (projectKey: string) => ["projects", projectKey, "members"] as const,
    savedViews: (projectKey: string) => ["projects", projectKey, "saved-views"] as const,
  },
  tickets: {
    allForProject: (projectKey: string) => ["projects", projectKey, "tickets"] as const,
    list: (projectKey: string, filters: TicketFilterParams) =>
      ["projects", projectKey, "tickets", "list", filters] as const,
    detail: (projectKey: string, ticketKey: string) =>
      ["projects", projectKey, "tickets", "detail", ticketKey] as const,
    byKey: (ticketKey: string) => ["tickets", ticketKey] as const,
    transitions: (ticketKey: string) => ["tickets", ticketKey, "transitions"] as const,
    links: (ticketKey: string) => ["tickets", ticketKey, "links"] as const,
    watchers: (ticketKey: string) => ["tickets", ticketKey, "watchers"] as const,
    comments: (ticketKey: string) => ["tickets", ticketKey, "comments"] as const,
    activity: (ticketKey: string) => ["tickets", ticketKey, "activity"] as const,
    attachments: (ticketKey: string) => ["tickets", ticketKey, "attachments"] as const,
  },
  search: {
    query: (params: SearchQueryParams) => ["search", params] as const,
  },
  sprints: {
    allForProject: (projectKey: string) => ["projects", projectKey, "sprints"] as const,
    list: (projectKey: string, includeArchived = false) =>
      ["projects", projectKey, "sprints", "list", { includeArchived }] as const,
    detail: (projectKey: string, sprintId: string) =>
      ["projects", projectKey, "sprints", "detail", sprintId] as const,
    scopeEvents: (projectKey: string, sprintId: string) =>
      ["projects", projectKey, "sprints", sprintId, "scope-events"] as const,
    snapshot: (projectKey: string, sprintId: string) =>
      ["projects", projectKey, "sprints", sprintId, "snapshot"] as const,
  },
  myWork: ["my-work"] as const,
  notifications: {
    inbox: ["notifications", "inbox"] as const,
  },
  slack: {
    allForProject: (projectKey: string) => ["projects", projectKey, "slack"] as const,
    bindings: (projectKey: string) => ["projects", projectKey, "slack", "bindings"] as const,
    rules: (projectKey: string, bindingId: string | null) =>
      ["projects", projectKey, "slack", "rules", bindingId] as const,
    deliveries: (projectKey: string, filters: { status?: string; eventType?: string; limit?: number }) =>
      ["projects", projectKey, "slack", "deliveries", filters] as const,
  },
};

export function createAppQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        gcTime: 5 * 60_000,
        refetchOnWindowFocus: true,
        retry: 1,
      },
    },
  });
}

export function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }
  const tag = target.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || target.isContentEditable;
}
