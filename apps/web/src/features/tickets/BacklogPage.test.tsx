import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createAppQueryClient } from "../../shared/queryKeys";
import { BacklogPage } from "./BacklogPage";
import type { ProjectMemberItem, ProjectOverviewSummary, SavedViewListResponse, TicketItem, TicketListResponse } from "./backlogFilters";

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
    { status_key: "BACKLOG", display_name: "Backlog", category: "TODO", position: 0 },
    { status_key: "TODO", display_name: "To Do", category: "TODO", position: 1 },
    { status_key: "IN_PROGRESS", display_name: "In Progress", category: "IN_PROGRESS", position: 2 },
    { status_key: "BLOCKED", display_name: "Blocked", category: "BLOCKED", position: 3 },
    { status_key: "DONE", display_name: "Done", category: "DONE", position: 4 },
  ],
  member_count: 2,
  labels: [{ id: "lbl-1", name: "backend", color_token: "indigo" }],
  my_role: "PROJECT_LEAD",
};

const MEMBERS: ProjectMemberItem[] = [
  { id: "m1", user_id: "u1", email: "alice@example.com", display_name: "Alice", role: "PROJECT_LEAD" },
  { id: "m2", user_id: "u2", email: "bob@example.com", display_name: "Bob", role: "CONTRIBUTOR" },
];

const SAVED_VIEWS: SavedViewListResponse = {
  items: [
    {
      id: "sv-1",
      project_id: "p1",
      owner_user_id: "u1",
      name: "Urgent Active",
      scope: "PROJECT",
      query_params: { status: ["IN_PROGRESS"], priority: ["URGENT"] },
      created_at: "2026-12-20T00:00:00Z",
      updated_at: "2026-12-20T00:00:00Z",
    },
  ],
  total_count: 1,
};

function makeTicket(overrides: Partial<TicketItem>): TicketItem {
  return {
    id: "t1",
    org_id: "o1",
    project_id: "p1",
    project_key: "CORE",
    ticket_number: 1,
    key: "CORE-1",
    type: "TASK",
    title: "Implement auth middleware",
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
    due_date: "2026-12-30",
    rank: "0|hzzzzz:",
    blocker_reason: null,
    resolution: null,
    started_at: null,
    completed_at: null,
    blocked_since: null,
    blocked_duration_sec: 0,
    version: 3,
    created_at: "2026-12-20T00:00:00Z",
    updated_at: "2026-12-20T00:00:00Z",
    labels: [],
    subtask_summary: { total: 0, completed: 0, in_progress: 0, blocked: 0, percent_complete: 0 },
    watcher_count: 1,
    is_watching: true,
    ...overrides,
  };
}

const TICKETS_LIST: TicketListResponse = {
  items: [
    makeTicket({ id: "t1", ticket_number: 1, key: "CORE-1", title: "First item", version: 3 }),
    makeTicket({ id: "t2", ticket_number: 2, key: "CORE-2", title: "Second item", version: 2, priority: "HIGH" }),
  ],
  next_cursor: null,
  total_count: 2,
  total_estimate: 6,
};

function jsonResp(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function setupBaseFetch(
  customHandler?: (url: string, init?: RequestInit) => Response | Promise<Response> | null
) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    if (customHandler) {
      const handled = await customHandler(url, init);
      if (handled) return handled;
    }
    if (url.endsWith("/api/v1/projects/CORE/overview")) return jsonResp(OVERVIEW);
    if (url.endsWith("/api/v1/projects/CORE/members")) return jsonResp(MEMBERS);
    if (url.endsWith("/api/v1/projects/CORE/saved-views") && (!init?.method || init.method === "GET")) {
      return jsonResp(SAVED_VIEWS);
    }
    if (url.startsWith("/api/v1/projects/CORE/tickets")) return jsonResp(TICKETS_LIST);
    return jsonResp({ title: "Not found", status: 404, detail: `Unexpected ${url}` }, 404);
  });
}

describe("BacklogPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("hydrates URL-as-state filters and serializes filter/sort/search changes into URL", async () => {
    const fetchMock = setupBaseFetch();
    const onNavigate = vi.fn();
    const qc = createAppQueryClient();

    render(
      <QueryClientProvider client={qc}>
        <BacklogPage
          projectKey="CORE"
          searchQueryString="?status=TODO&priority=URGENT&q=auth&sort=priority&order=desc"
          onNavigate={onNavigate}
        />
      </QueryClientProvider>
    );

    await waitFor(() => expect(screen.getByText("CORE-1")).toBeInTheDocument());

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/projects/CORE/tickets?status=TODO&priority=URGENT&q=auth&sort=priority&order=desc",
      expect.any(Object)
    );
    expect((screen.getByLabelText("Filter tickets by text") as HTMLInputElement).value).toBe("auth");
    expect((screen.getByLabelText("Filter by status") as HTMLSelectElement).value).toBe("TODO");

    fireEvent.change(screen.getByLabelText("Filter by priority"), { target: { value: "HIGH" } });
    expect(onNavigate).toHaveBeenCalledWith(
      "/p/CORE/backlog?status=TODO&priority=HIGH&q=auth&sort=priority&order=desc"
    );
  });

  it("loads and creates Saved Views via tabs and POST /saved-views", async () => {
    const fetchMock = setupBaseFetch((url, init) => {
      if (url === "/api/v1/projects/CORE/saved-views" && init?.method === "POST") {
        return jsonResp(
          {
            id: "sv-2",
            project_id: "p1",
            owner_user_id: "u1",
            name: "My Bugs",
            scope: "PERSONAL",
            query_params: { type: ["BUG"] },
            created_at: "2026-12-21T00:00:00Z",
            updated_at: "2026-12-21T00:00:00Z",
          },
          201
        );
      }
      return null;
    });
    const onNavigate = vi.fn();
    const qc = createAppQueryClient();

    render(
      <QueryClientProvider client={qc}>
        <BacklogPage projectKey="CORE" searchQueryString="?type=BUG" onNavigate={onNavigate} />
      </QueryClientProvider>
    );

    const viewTab = await screen.findByRole("button", { name: /^Urgent Active/i });
    fireEvent.click(viewTab);
    expect(onNavigate).toHaveBeenCalledWith("/p/CORE/backlog?status=IN_PROGRESS&priority=URGENT");

    fireEvent.click(screen.getByRole("button", { name: /Save View/i }));
    fireEvent.change(screen.getByLabelText("Saved view name"), { target: { value: "My Bugs" } });
    fireEvent.click(screen.getByRole("button", { name: /^Save$/i }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/projects/CORE/saved-views",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({ name: "My Bugs", scope: "PERSONAL", query_params: { type: ["BUG"] } }),
        })
      );
    });
  });

  it("applies optimistic inline priority and status edits and rolls back on server error", async () => {
    let rejectPatch!: (res: Response) => void;
    const fetchMock = setupBaseFetch((url, init) => {
      if (url === "/api/v1/tickets/CORE-1" && init?.method === "PATCH") {
        return new Promise<Response>((resolve) => {
          rejectPatch = resolve;
        });
      }
      if (url === "/api/v1/tickets/CORE-1/transition" && init?.method === "POST") {
        return jsonResp(
          { title: "Transition blocked", status: 422, detail: "Blocker reason is required." },
          422
        );
      }
      return null;
    });
    const qc = createAppQueryClient();

    render(
      <QueryClientProvider client={qc}>
        <BacklogPage projectKey="CORE" searchQueryString="" onNavigate={vi.fn()} />
      </QueryClientProvider>
    );

    const prioritySelect = (await screen.findByLabelText("Priority for CORE-1")) as HTMLSelectElement;
    expect(prioritySelect.value).toBe("MEDIUM");

    fireEvent.change(prioritySelect, { target: { value: "URGENT" } });
    await waitFor(() => expect(prioritySelect.value).toBe("URGENT"));

    const patchCall = fetchMock.mock.calls.find(
      ([u, init]) => u === "/api/v1/tickets/CORE-1" && init?.method === "PATCH"
    );
    expect(patchCall).toBeTruthy();
    const patchHeaders = new Headers(patchCall?.[1]?.headers);
    expect(patchHeaders.get("If-Match")).toBe('W/"3"');

    rejectPatch(jsonResp({ title: "Conflict", status: 409, detail: "Stale version" }, 409));

    await waitFor(() => expect(prioritySelect.value).toBe("MEDIUM"));
    expect(screen.getByRole("alert")).toHaveTextContent(/Conflict: Stale version/i);

    const statusSelect = screen.getByLabelText("Status for CORE-1") as HTMLSelectElement;
    fireEvent.change(statusSelect, { target: { value: "BLOCKED" } });
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/Blocker reason is required/i));
    expect(statusSelect.value).toBe("TODO");
  });

  it("reorders rows optimistically via Alt+ArrowUp and rolls back Alt+ArrowDown on server failure", async () => {
    let resolveUp!: (res: Response) => void;
    const fetchMock = setupBaseFetch((url, init) => {
      if (url === "/api/v1/tickets/CORE-2" && init?.method === "PATCH") {
        return new Promise<Response>((resolve) => {
          resolveUp = resolve;
        });
      }
      if (url === "/api/v1/tickets/CORE-1" && init?.method === "PATCH") {
        return jsonResp({ title: "Server error", status: 500, detail: "Rank write failed" }, 500);
      }
      return null;
    });
    const qc = createAppQueryClient();

    const { container } = render(
      <QueryClientProvider client={qc}>
        <BacklogPage projectKey="CORE" searchQueryString="" onNavigate={vi.fn()} />
      </QueryClientProvider>
    );

    await screen.findByText("CORE-2");
    const getOrder = () =>
      Array.from(container.querySelectorAll("tr[data-ticket-key]")).map((el) => el.getAttribute("data-ticket-key"));

    expect(getOrder()).toEqual(["CORE-1", "CORE-2"]);

    const secondRow = container.querySelector('tr[data-ticket-key="CORE-2"]')!;
    fireEvent.keyDown(secondRow, { key: "ArrowUp", altKey: true });

    await waitFor(() => expect(getOrder()).toEqual(["CORE-2", "CORE-1"]));
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/tickets/CORE-2",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({ version: 2, before_ticket_key: "CORE-1" }),
      })
    );

    resolveUp(jsonResp(makeTicket({ id: "t2", key: "CORE-2", version: 3 })));
    await waitFor(() => expect(getOrder()).toEqual(["CORE-1", "CORE-2"]));

    const firstRow = container.querySelector('tr[data-ticket-key="CORE-1"]')!;
    fireEvent.keyDown(firstRow, { key: "ArrowDown", altKey: true });

    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/Rank write failed/i));
    expect(getOrder()).toEqual(["CORE-1", "CORE-2"]);
  });

  it("hides Pts column and point estimate summary when sprints_enabled=false", async () => {
    setupBaseFetch((url) => {
      if (url === "/api/v1/projects/CORE/overview") {
        return jsonResp({
          ...OVERVIEW,
          project: { ...OVERVIEW.project, sprints_enabled: false },
        });
      }
      return null;
    });

    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <BacklogPage projectKey="CORE" searchQueryString="" onNavigate={vi.fn()} />
      </QueryClientProvider>
    );

    await screen.findByText("CORE-1");
    expect(screen.queryByRole("columnheader", { name: "Pts" })).not.toBeInTheDocument();
    expect(screen.queryByText(/\d+\s+pts/i)).not.toBeInTheDocument();
  });
});
