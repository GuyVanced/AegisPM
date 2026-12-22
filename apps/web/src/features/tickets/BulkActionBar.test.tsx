import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createAppQueryClient } from "../../shared/queryKeys";
import { BacklogPage } from "./BacklogPage";
import type {
  BacklogSprintListResponse,
  ProjectMemberItem,
  ProjectOverviewSummary,
  SavedViewListResponse,
  TicketBulkMutateResponse,
  TicketItem,
  TicketListResponse,
} from "./backlogFilters";

const OVERVIEW: ProjectOverviewSummary = {
  project: {
    id: "p1",
    key: "CORE",
    name: "Core Platform",
    description: null,
    template_type: "SOFTWARE_SCRUM",
    status: "ACTIVE",
    sprints_enabled: true,
    qa_gate_enabled: true,
    auditor_visible: false,
  },
  permissions: { can_read: true, can_create_ticket: true, can_update_settings: true },
  statuses: [
    { status_key: "TODO", display_name: "To Do", category: "TODO", position: 1 },
    { status_key: "IN_PROGRESS", display_name: "In Progress", category: "IN_PROGRESS", position: 2 },
    { status_key: "DONE", display_name: "Done", category: "DONE", position: 3 },
  ],
  member_count: 2,
  labels: [{ id: "lbl-1", name: "backend", color_token: "slate" }],
  my_role: "PROJECT_LEAD",
};

const MEMBERS: ProjectMemberItem[] = [
  { id: "m1", user_id: "u1", email: "alice@office.local", display_name: "Alice", role: "PROJECT_LEAD" },
  { id: "m2", user_id: "u2", email: "bob@office.local", display_name: "Bob", role: "CONTRIBUTOR" },
];

const SPRINTS: BacklogSprintListResponse = {
  items: [{ id: "sp-1", name: "Sprint 14", status: "ACTIVE" }],
  total: 1,
};

const SAVED_VIEWS: SavedViewListResponse = { items: [], total_count: 0 };

function makeTicket(overrides: Partial<TicketItem>): TicketItem {
  return {
    id: "t1",
    org_id: "o1",
    project_id: "p1",
    project_key: "CORE",
    ticket_number: 1,
    key: "CORE-1",
    type: "TASK",
    title: "First ticket",
    description_md: "",
    status_key: "TODO",
    priority: "MEDIUM",
    assignee_id: "u1",
    reporter_id: "u1",
    epic_id: null,
    parent_ticket_id: null,
    sprint_id: null,
    rollover_count: 0,
    story_points: 3,
    due_date: null,
    rank: "0|hzzzzz:",
    blocker_reason: null,
    resolution: null,
    started_at: null,
    completed_at: null,
    blocked_since: null,
    blocked_duration_sec: 0,
    version: 1,
    created_at: "2026-12-20T00:00:00Z",
    updated_at: "2026-12-20T00:00:00Z",
    labels: [],
    subtask_summary: { total: 0, completed: 0, in_progress: 0, blocked: 0, percent_complete: 0 },
    watcher_count: 1,
    is_watching: true,
    ...overrides,
  };
}

function jsonResp(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("BacklogPage BulkActionBar", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("submits bulk mutations and displays per-ticket partial-failure reasons while refreshing succeeded tickets", async () => {
    let ticketFetches = 0;
    const bulkRequests: Array<Record<string, unknown>> = [];

    const initialList: TicketListResponse = {
      items: [
        makeTicket({ id: "t1", key: "CORE-1", title: "First ticket", priority: "MEDIUM" }),
        makeTicket({ id: "t2", key: "CORE-2", title: "Second ticket", priority: "LOW" }),
      ],
      next_cursor: null,
      total_count: 2,
      total_estimate: 6,
    };

    const bulkResponse: TicketBulkMutateResponse = {
      succeeded: [makeTicket({ id: "t1", key: "CORE-1", title: "First ticket", priority: "URGENT", status_key: "DONE" })],
      succeeded_keys: ["CORE-1"],
      failures: [
        {
          ticket_key: "CORE-2",
          code: "QA_GATE_REQUIRED",
          reason: "QA gate requires ticket to pass QA_READY before DONE.",
          status: 422,
        },
      ],
      total_requested: 2,
      succeeded_count: 1,
      failed_count: 1,
    };

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = (init?.method ?? "GET").toUpperCase();
        if (url.endsWith("/overview")) return jsonResp(OVERVIEW);
        if (url.endsWith("/members")) return jsonResp(MEMBERS);
        if (url.endsWith("/saved-views")) return jsonResp(SAVED_VIEWS);
        if (url.endsWith("/sprints")) return jsonResp(SPRINTS);
        if (url.includes("/tickets/bulk") && method === "POST") {
          bulkRequests.push(JSON.parse(String(init?.body)) as Record<string, unknown>);
          return jsonResp(bulkResponse);
        }
        if (url.includes("/tickets?")) {
          ticketFetches += 1;
          return jsonResp(initialList);
        }
        return jsonResp({}, 404);
      })
    );

    const queryClient = createAppQueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <BacklogPage projectKey="CORE" searchQueryString="" onNavigate={vi.fn()} />
      </QueryClientProvider>
    );

    await waitFor(() => expect(screen.getByText("CORE-1")).toBeInTheDocument());

    fireEvent.click(screen.getByLabelText("Select CORE-1"));
    fireEvent.click(screen.getByLabelText("Select CORE-2"));

    expect(screen.getByTestId("bulk-action-bar")).toHaveTextContent("2 tickets selected");

    fireEvent.change(screen.getByLabelText("Bulk status"), { target: { value: "DONE" } });
    fireEvent.change(screen.getByLabelText("Bulk priority"), { target: { value: "URGENT" } });
    fireEvent.change(screen.getByLabelText("Bulk assignee"), { target: { value: "u2" } });
    fireEvent.change(screen.getByLabelText("Bulk sprint"), { target: { value: "sp-1" } });
    fireEvent.change(screen.getByLabelText("Bulk label"), { target: { value: "lbl-1" } });

    fireEvent.click(screen.getByRole("button", { name: /apply to 2 tickets/i }));

    await waitFor(() => expect(screen.getByTestId("bulk-result-report")).toBeInTheDocument());
    expect(bulkRequests).toHaveLength(1);
    expect(bulkRequests[0]).toMatchObject({
      ticket_keys: ["CORE-1", "CORE-2"],
      status_key: "DONE",
      resolution: "FIXED",
      priority: "URGENT",
      assignee_id: "u2",
      sprint_id: "sp-1",
      label_ids: ["lbl-1"],
      label_mode: "add",
    });

    const report = screen.getByTestId("bulk-result-report");
    expect(report).toHaveTextContent("Updated 1 of 2 tickets · 1 failed");
    expect(report).toHaveTextContent("CORE-2");
    expect(report).toHaveTextContent("QA_GATE_REQUIRED");
    expect(report).toHaveTextContent("QA gate requires ticket to pass QA_READY before DONE.");

    // Succeeded ticket deselected, failed ticket retained, and list refetched
    expect((screen.getByLabelText("Select CORE-1") as HTMLInputElement).checked).toBe(false);
    expect((screen.getByLabelText("Select CORE-2") as HTMLInputElement).checked).toBe(true);
    await waitFor(() => expect(ticketFetches).toBeGreaterThanOrEqual(2));
  });

  it("hides bulk Sprint selector when sprints_enabled is false", async () => {
    const kanbanOverview: ProjectOverviewSummary = {
      ...OVERVIEW,
      project: { ...OVERVIEW.project, key: "DES", sprints_enabled: false },
    };

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/overview")) return jsonResp(kanbanOverview);
        if (url.endsWith("/members")) return jsonResp(MEMBERS);
        if (url.endsWith("/saved-views")) return jsonResp(SAVED_VIEWS);
        if (url.includes("/tickets?")) {
          return jsonResp({
            items: [makeTicket({ id: "t1", key: "DES-1", project_key: "DES" })],
            next_cursor: null,
            total_count: 1,
            total_estimate: 0,
          });
        }
        return jsonResp({}, 404);
      })
    );

    const queryClient = createAppQueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <BacklogPage projectKey="DES" searchQueryString="" onNavigate={vi.fn()} />
      </QueryClientProvider>
    );

    await waitFor(() => expect(screen.getByText("DES-1")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("Select DES-1"));

    expect(screen.getByTestId("bulk-action-bar")).toBeInTheDocument();
    expect(screen.queryByLabelText("Bulk sprint")).not.toBeInTheDocument();
  });
});
