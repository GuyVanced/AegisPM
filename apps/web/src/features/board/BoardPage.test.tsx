import { QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createAppQueryClient } from "../../shared/queryKeys";
import { BoardPage } from "./BoardPage";
import type {
  BoardMember,
  BoardOverviewSummary,
  BoardSprintListResponse,
  BoardTicket,
  BoardTicketListResponse,
} from "./boardTypes";

class MockEventSource {
  static instances: MockEventSource[] = [];
  readonly url: string;
  readonly options?: EventSourceInit;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  closed = false;
  private listeners = new Map<string, Set<(ev: Event) => void>>();

  constructor(url: string, options?: EventSourceInit) {
    this.url = url;
    this.options = options;
    MockEventSource.instances.push(this);
  }

  addEventListener(type: string, listener: (ev: Event) => void) {
    const set = this.listeners.get(type) ?? new Set();
    set.add(listener);
    this.listeners.set(type, set);
  }

  removeEventListener(type: string, listener: (ev: Event) => void) {
    this.listeners.get(type)?.delete(listener);
  }

  emit(type: string, payload?: unknown) {
    const ev = new MessageEvent(type, {
      data: payload !== undefined ? JSON.stringify(payload) : "",
    });
    for (const fn of this.listeners.get(type) ?? []) {
      fn(ev);
    }
    if (type === "message" && this.onmessage) {
      this.onmessage(ev);
    }
  }

  triggerError() {
    this.onerror?.(new Event("error"));
  }

  close() {
    this.closed = true;
  }
}

const SCRUM_OVERVIEW: BoardOverviewSummary = {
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
    { status_key: "TODO", display_name: "To Do", category: "TODO", position: 1, wip_limit: null },
    { status_key: "IN_PROGRESS", display_name: "In Progress", category: "IN_PROGRESS", position: 2, wip_limit: 1 },
    { status_key: "BLOCKED", display_name: "Blocked", category: "BLOCKED", position: 3, wip_limit: null },
    { status_key: "DONE", display_name: "Done", category: "DONE", position: 4, wip_limit: null },
  ],
  member_count: 2,
  labels: [{ id: "lbl-1", name: "backend", color_token: "slate" }],
  my_role: "PROJECT_LEAD",
};

const MEMBERS: BoardMember[] = [
  { id: "m1", user_id: "u1", email: "alice@office.local", display_name: "Alice Lead", role: "PROJECT_LEAD" },
  { id: "m2", user_id: "u2", email: "bob@office.local", display_name: "Bob Dev", role: "CONTRIBUTOR" },
];

const SPRINTS: BoardSprintListResponse = {
  items: [
    {
      id: "sp-1",
      name: "Sprint 14",
      goal: "Board and SSE delivery",
      status: "ACTIVE",
      start_date: "2026-12-15",
      end_date: "2026-12-29",
    },
  ],
  total: 1,
};

function makeTicket(overrides: Partial<BoardTicket>): BoardTicket {
  return {
    id: "t1",
    org_id: "o1",
    project_id: "p1",
    project_key: "CORE",
    ticket_number: 1,
    key: "CORE-1",
    type: "TASK",
    title: "Build board columns",
    description_md: "",
    status_key: "TODO",
    priority: "HIGH",
    assignee_id: "u1",
    reporter_id: "u1",
    epic_id: "epic-1",
    parent_ticket_id: null,
    sprint_id: "sp-1",
    rollover_count: 0,
    story_points: 5,
    due_date: null,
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

function jsonResp(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderBoard(props?: Partial<Parameters<typeof BoardPage>[0]>) {
  const queryClient = createAppQueryClient();
  const onNavigate = props?.onNavigate ?? vi.fn();
  render(
    <QueryClientProvider client={queryClient}>
      <BoardPage projectKey="CORE" currentUserId="u1" onNavigate={onNavigate} {...props} />
    </QueryClientProvider>
  );
  return { onNavigate };
}

describe("BoardPage", () => {
  beforeEach(() => {
    MockEventSource.instances = [];
    vi.stubGlobal("EventSource", MockEventSource);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("renders columns, WIP limit warnings, and supports swimlane grouping", async () => {
    const tickets: BoardTicketListResponse = {
      items: [
        makeTicket({ id: "epic-1", key: "CORE-10", type: "EPIC", title: "Board Engine", status_key: "TODO", priority: "HIGH", assignee_id: "u1", epic_id: null }),
        makeTicket({ id: "t1", key: "CORE-1", title: "Wire SSE listener", status_key: "IN_PROGRESS", priority: "URGENT", assignee_id: "u1", epic_id: "epic-1" }),
        makeTicket({ id: "t2", key: "CORE-2", title: "Add WIP badge", status_key: "IN_PROGRESS", priority: "LOW", assignee_id: "u2", epic_id: "epic-1" }),
      ],
      next_cursor: null,
      total_count: 3,
      total_estimate: 15,
    };

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/overview")) return jsonResp(SCRUM_OVERVIEW);
        if (url.endsWith("/members")) return jsonResp(MEMBERS);
        if (url.endsWith("/sprints")) return jsonResp(SPRINTS);
        if (url.includes("/tickets?")) return jsonResp(tickets);
        return jsonResp({}, 404);
      })
    );

    renderBoard();

    await waitFor(() => expect(screen.getByText("CORE-1")).toBeInTheDocument());
    // IN_PROGRESS has wip_limit=1 and 2 tickets -> WIP exceeded warning appears
    expect(screen.getByTestId("wip-warning-IN_PROGRESS")).toHaveTextContent(/wip exceeded/i);
    expect(screen.getByText("2/1")).toBeInTheDocument();

    // Switch swimlanes to Assignee
    fireEvent.change(screen.getByLabelText("Swimlane grouping"), { target: { value: "assignee" } });
    expect(screen.getByRole("heading", { name: "Alice Lead" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Bob Dev" })).toBeInTheDocument();
    expect(screen.getByTestId("wip-warning-IN_PROGRESS")).toBeInTheDocument();

    // Switch swimlanes to Priority
    fireEvent.change(screen.getByLabelText("Swimlane grouping"), { target: { value: "priority" } });
    expect(screen.getByRole("heading", { name: "Urgent" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Low" })).toBeInTheDocument();

    // Switch swimlanes to Epic
    fireEvent.change(screen.getByLabelText("Swimlane grouping"), { target: { value: "epic" } });
    expect(screen.getByRole("heading", { name: "CORE-10: Board Engine" })).toBeInTheDocument();
  });

  it("prompts for blocker reason when moving to BLOCKED and rolls back optimistic moves on error", async () => {
    let ticketsState: BoardTicket[] = [
      makeTicket({ id: "t1", key: "CORE-1", title: "Ready task", status_key: "TODO", version: 3 }),
      makeTicket({ id: "t2", key: "CORE-2", title: "Active task", status_key: "IN_PROGRESS", version: 4 }),
    ];
    const transitionCalls: Array<{ url: string; body: Record<string, unknown>; ifMatch: string | null }> = [];

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = (init?.method ?? "GET").toUpperCase();
        if (url.endsWith("/overview")) return jsonResp(SCRUM_OVERVIEW);
        if (url.endsWith("/members")) return jsonResp(MEMBERS);
        if (url.endsWith("/sprints")) return jsonResp(SPRINTS);
        if (url.includes("/tickets?")) {
          return jsonResp({ items: ticketsState, next_cursor: null, total_count: ticketsState.length, total_estimate: 10 });
        }
        if (url.endsWith("/tickets/CORE-2/transition") && method === "POST") {
          const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
          const headers = new Headers(init?.headers);
          transitionCalls.push({ url, body, ifMatch: headers.get("If-Match") });
          ticketsState = ticketsState.map((t) =>
            t.key === "CORE-2" ? { ...t, status_key: "BLOCKED", blocker_reason: String(body.blocker_reason ?? ""), version: 5 } : t
          );
          return jsonResp(ticketsState[1]);
        }
        if (url.endsWith("/tickets/CORE-1/transition") && method === "POST") {
          return jsonResp(
            {
              title: "Conflict",
              status: 409,
              detail: "Ticket version mismatch",
              error_code: "VERSION_CONFLICT",
              request_id: "req-409",
            },
            409
          );
        }
        return jsonResp({}, 404);
      })
    );

    renderBoard();
    await waitFor(() => expect(screen.getByText("CORE-2")).toBeInTheDocument());

    // Keyboard Alt+ArrowRight on CORE-2 (IN_PROGRESS -> BLOCKED) opens guard modal
    const card2 = screen.getByRole("article", { name: /CORE-2/i });
    fireEvent.keyDown(card2, { key: "ArrowRight", altKey: true });

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: /move core-2 to blocked/i })).toBeInTheDocument();
    fireEvent.change(within(dialog).getByLabelText(/blocker reason/i), {
      target: { value: "Waiting on security review signoff" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: /confirm move/i }));

    await waitFor(() => expect(transitionCalls).toHaveLength(1));
    expect(transitionCalls[0]?.ifMatch).toBe('W/"4"');
    expect(transitionCalls[0]?.body).toMatchObject({
      to_status: "BLOCKED",
      blocker_reason: "Waiting on security review signoff",
      version: 4,
    });

    // Moving CORE-1 (TODO -> IN_PROGRESS) fails with 409 -> optimistic rollback restores CORE-1 to TODO column
    const card1 = screen.getByRole("article", { name: /CORE-1/i });
    fireEvent.keyDown(card1, { key: "ArrowRight", altKey: true });

    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/Conflict: Ticket version mismatch/i));
    const todoColumn = screen.getByRole("region", { name: "To Do column" });
    expect(within(todoColumn).getByText("CORE-1")).toBeInTheDocument();
  });

  it("refreshes board in real time on SSE event from another user and shows offline banner on error", async () => {
    let ticketFetches = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/overview")) return jsonResp(SCRUM_OVERVIEW);
        if (url.endsWith("/members")) return jsonResp(MEMBERS);
        if (url.endsWith("/sprints")) return jsonResp(SPRINTS);
        if (url.includes("/tickets?")) {
          ticketFetches += 1;
          const title = ticketFetches === 1 ? "Initial title" : "Updated by teammate";
          return jsonResp({
            items: [makeTicket({ id: "t1", key: "CORE-1", title, status_key: "TODO" })],
            next_cursor: null,
            total_count: 1,
            total_estimate: 5,
          });
        }
        return jsonResp({}, 404);
      })
    );

    renderBoard();
    await waitFor(() => expect(screen.getByText("Initial title")).toBeInTheDocument());

    const sse = MockEventSource.instances[0];
    expect(sse?.url).toBe("/api/v1/projects/CORE/events/stream");

    act(() => {
      sse?.emit("connected", { status: "connected", project_key: "CORE" });
    });
    expect(screen.getByTestId("sse-status-pill")).toHaveTextContent("Live");

    act(() => {
      sse?.emit("ticket.updated", {
        event: "ticket.updated",
        project_key: "CORE",
        ticket_key: "CORE-1",
        version: 4,
        actor_id: "u2",
      });
    });

    await waitFor(() => expect(screen.getByText("Updated by teammate")).toBeInTheDocument());

    act(() => {
      sse?.triggerError();
    });
    expect(screen.getByTestId("sse-offline-banner")).toHaveTextContent(/connection lost/i);
  });

  it("hides sprint controls and story points in non-dev Kanban mode (sprints_enabled=false)", async () => {
    const kanbanOverview: BoardOverviewSummary = {
      ...SCRUM_OVERVIEW,
      project: { ...SCRUM_OVERVIEW.project, key: "DES", name: "Design Ops", sprints_enabled: false },
    };

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/overview")) return jsonResp(kanbanOverview);
        if (url.endsWith("/members")) return jsonResp(MEMBERS);
        if (url.includes("/tickets?")) {
          return jsonResp({
            items: [makeTicket({ id: "t1", key: "DES-1", project_key: "DES", story_points: 8, sprint_id: null })],
            next_cursor: null,
            total_count: 1,
            total_estimate: 8,
          });
        }
        return jsonResp({}, 404);
      })
    );

    renderBoard({ projectKey: "DES" });
    await waitFor(() => expect(screen.getByText("DES-1")).toBeInTheDocument());
    expect(screen.queryByLabelText("Sprint scope")).not.toBeInTheDocument();
    expect(screen.queryByTestId("card-points-DES-1")).not.toBeInTheDocument();
  });

  it("supports drag-and-drop with resolution guard and keyboard LexoRank reorder within a column", async () => {
    const patchCalls: Array<{ url: string; body: Record<string, unknown>; ifMatch: string | null }> = [];
    const transitionCalls: Array<{ url: string; body: Record<string, unknown> }> = [];

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = (init?.method ?? "GET").toUpperCase();
        if (url.endsWith("/overview")) return jsonResp(SCRUM_OVERVIEW);
        if (url.endsWith("/members")) return jsonResp(MEMBERS);
        if (url.endsWith("/sprints")) return jsonResp(SPRINTS);
        if (url.includes("/tickets?")) {
          return jsonResp({
            items: [
              makeTicket({ id: "t1", key: "CORE-1", title: "First todo", status_key: "TODO", rank: "0|h00001:", version: 2 }),
              makeTicket({ id: "t2", key: "CORE-2", title: "Second todo", status_key: "TODO", rank: "0|h00002:", version: 3 }),
            ],
            next_cursor: null,
            total_count: 2,
            total_estimate: 10,
          });
        }
        if (url.endsWith("/tickets/CORE-1") && method === "PATCH") {
          const headers = new Headers(init?.headers);
          patchCalls.push({ url, body: JSON.parse(String(init?.body)) as Record<string, unknown>, ifMatch: headers.get("If-Match") });
          return jsonResp(makeTicket({ id: "t1", key: "CORE-1", version: 3 }));
        }
        if (url.endsWith("/tickets/CORE-2/transition") && method === "POST") {
          transitionCalls.push({ url, body: JSON.parse(String(init?.body)) as Record<string, unknown> });
          return jsonResp(makeTicket({ id: "t2", key: "CORE-2", status_key: "DONE", resolution: "FIXED", version: 4 }));
        }
        return jsonResp({}, 404);
      })
    );

    renderBoard();
    await waitFor(() => expect(screen.getByText("CORE-1")).toBeInTheDocument());

    // Keyboard Alt+ArrowDown on CORE-1 reorders below CORE-2
    const card1 = screen.getByRole("article", { name: /CORE-1/i });
    fireEvent.keyDown(card1, { key: "ArrowDown", altKey: true });

    await waitFor(() => expect(patchCalls).toHaveLength(1));
    expect(patchCalls[0]?.ifMatch).toBe('W/"2"');
    expect(patchCalls[0]?.body).toMatchObject({ after_ticket_key: "CORE-2", version: 2 });

    // Drag CORE-2 onto DONE column prompts for resolution guard
    const doneColumn = screen.getByRole("region", { name: "Done column" });
    fireEvent.drop(doneColumn, {
      dataTransfer: { getData: () => "CORE-2" },
    });

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: /move core-2 to done/i })).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: /confirm move/i }));

    await waitFor(() => expect(transitionCalls).toHaveLength(1));
    expect(transitionCalls[0]?.body).toMatchObject({
      to_status: "DONE",
      resolution: "FIXED",
      fast_close: true,
      version: 3,
    });
  });
});
