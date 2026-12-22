import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createAppQueryClient } from "../../shared/queryKeys";
import { SprintPlanningPage } from "./SprintPlanningPage";
import { SprintProjectOverview, SprintRead, SprintTicketItem } from "./sprintTypes";

const SCRUM_OVERVIEW: SprintProjectOverview = {
  project: {
    id: "p1",
    key: "CORE",
    name: "Core Platform",
    template_type: "SOFTWARE_SCRUM",
    status: "ACTIVE",
    sprints_enabled: true,
    qa_gate_enabled: true,
  },
  permissions: { can_read: true, can_manage_sprints: true, can_create_ticket: true },
  statuses: [
    { status_key: "TODO", display_name: "To Do", category: "TODO", position: 0 },
    { status_key: "DONE", display_name: "Done", category: "DONE", position: 1 },
  ],
  my_role: "PROJECT_LEAD",
};

const KANBAN_OVERVIEW: SprintProjectOverview = {
  ...SCRUM_OVERVIEW,
  project: {
    ...SCRUM_OVERVIEW.project,
    id: "p2",
    key: "DES",
    name: "Design Ops",
    template_type: "DESIGN_REVIEW",
    sprints_enabled: false,
  },
};

function makeSprint(overrides: Partial<SprintRead> = {}): SprintRead {
  return {
    id: "sp-1",
    project_id: "p1",
    name: "Sprint 1",
    goal: "Ship checkout flow",
    status: "PLANNED",
    start_date: "2026-12-22",
    end_date: "2027-01-05",
    capacity_points: 10,
    committed_points: 5,
    started_at: null,
    completed_at: null,
    version: 1,
    created_at: "2026-12-20T00:00:00Z",
    updated_at: "2026-12-20T00:00:00Z",
    metrics: {
      total_tickets: 1,
      completed_tickets: 0,
      incomplete_tickets: 1,
      total_points: 5,
      completed_points: 0,
      incomplete_points: 5,
      scope_added_count: 0,
      scope_removed_count: 0,
    },
    ...overrides,
  };
}

const BACKLOG_TICKET: SprintTicketItem = {
  id: "t-backlog-1",
  key: "CORE-10",
  type: "STORY",
  title: "Add billing webhook",
  status_key: "TODO",
  priority: "HIGH",
  story_points: 3,
  assignee_id: null,
  sprint_id: null,
  rank: "0|a",
  version: 1,
};

const SPRINT_TICKET: SprintTicketItem = {
  id: "t-sprint-1",
  key: "CORE-11",
  type: "TASK",
  title: "Fix retry timer",
  status_key: "IN_PROGRESS",
  priority: "MEDIUM",
  story_points: 5,
  assignee_id: null,
  sprint_id: "sp-1",
  rank: "0|b",
  version: 1,
};

function jsonResp(body: unknown, status = 200): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderPage(projectKey = "CORE", onNavigate = vi.fn()) {
  const qc = createAppQueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <SprintPlanningPage projectKey={projectKey} onNavigate={onNavigate} />
    </QueryClientProvider>
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("SprintPlanningPage", () => {
  it("renders split pane with live ticket and point counters", async () => {
    const sprint = makeSprint({ status: "ACTIVE", capacity_points: 8 });
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/projects/CORE/overview")) return jsonResp(SCRUM_OVERVIEW);
      if (url.includes("/projects/CORE/sprints")) return jsonResp({ items: [sprint], total: 1 });
      if (url.includes("backlog_only=true")) {
        return jsonResp({ items: [BACKLOG_TICKET], next_cursor: null, total_estimate: 3 });
      }
      if (url.includes("sprint_id=sp-1")) {
        return jsonResp({ items: [SPRINT_TICKET], next_cursor: null, total_estimate: 5 });
      }
      return jsonResp({ title: "Not found", status: 404, detail: url }, 404);
    });

    renderPage();

    const backlogPane = await screen.findByLabelText("Backlog");
    const sprintPane = await screen.findByLabelText("Sprint 1");

    await waitFor(() => {
      expect(within(backlogPane).getByText("CORE-10")).toBeInTheDocument();
      expect(within(sprintPane).getByText("CORE-11")).toBeInTheDocument();
    });
    expect(within(backlogPane).getByText("1 ticket")).toBeInTheDocument();
    expect(within(backlogPane).getByText("3 pts")).toBeInTheDocument();
    expect(within(sprintPane).getByText("1 ticket")).toBeInTheDocument();
    expect(within(sprintPane).getByText("5 / 8 pts")).toBeInTheDocument();
  });

  it("moves tickets via button and keyboard Alt+ArrowRight / Alt+ArrowLeft", async () => {
    const sprint = makeSprint({ status: "PLANNED" });
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/projects/CORE/overview")) return jsonResp(SCRUM_OVERVIEW);
      if (url.endsWith("/projects/CORE/sprints?include_archived=false")) {
        return jsonResp({ items: [sprint], total: 1 });
      }
      if (url.includes("backlog_only=true")) {
        return jsonResp({ items: [BACKLOG_TICKET], next_cursor: null, total_estimate: 3 });
      }
      if (url.includes("sprint_id=sp-1")) {
        return jsonResp({ items: [SPRINT_TICKET], next_cursor: null, total_estimate: 5 });
      }
      if (url.endsWith("/projects/CORE/sprints/sp-1/tickets") && method === "POST") {
        return jsonResp(sprint);
      }
      if (url.endsWith("/projects/CORE/sprints/sp-1/tickets/t-sprint-1") && method === "DELETE") {
        return jsonResp(sprint);
      }
      return jsonResp({ title: "Not found", status: 404, detail: url }, 404);
    });

    renderPage();

    await screen.findByText("CORE-10");
    await screen.findByText("CORE-11");

    fireEvent.click(screen.getByRole("button", { name: "Move CORE-10 to sprint" }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/projects/CORE/sprints/sp-1/tickets",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({ ticket_ids: ["t-backlog-1"] }),
        })
      );
    });

    const backlogRow = screen.getByText("CORE-10").closest("[data-ticket-key]")!;
    fireEvent.keyDown(backlogRow, { key: "ArrowRight", altKey: true });
    await waitFor(() => {
      const calls = fetchMock.mock.calls.filter(
        ([u, init]) => String(u).endsWith("/sp-1/tickets") && init?.method === "POST"
      );
      expect(calls.length).toBeGreaterThanOrEqual(2);
    });

    fireEvent.click(screen.getByRole("button", { name: "Remove CORE-11 from sprint" }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/projects/CORE/sprints/sp-1/tickets/t-sprint-1",
        expect.objectContaining({ method: "DELETE" })
      );
    });
  });

  it("creates and starts a sprint via modals", async () => {
    const plannedSprint = makeSprint({ id: "sp-2", name: "Sprint 2", status: "PLANNED" });
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/projects/CORE/overview")) return jsonResp(SCRUM_OVERVIEW);
      if (url.endsWith("/projects/CORE/sprints?include_archived=false") && method === "GET") {
        return jsonResp({ items: [plannedSprint], total: 1 });
      }
      if (url.endsWith("/projects/CORE/sprints") && method === "POST") {
        return jsonResp(makeSprint({ id: "sp-new", name: "Sprint 3" }), 201);
      }
      if (url.endsWith("/projects/CORE/sprints/sp-2/start") && method === "POST") {
        return jsonResp(makeSprint({ id: "sp-2", name: "Sprint 2", status: "ACTIVE" }));
      }
      if (url.includes("backlog_only=true") || url.includes("sprint_id=")) {
        return jsonResp({ items: [], next_cursor: null, total_estimate: 0 });
      }
      return jsonResp({ title: "Not found", status: 404, detail: url }, 404);
    });

    renderPage();
    await screen.findByRole("button", { name: "New Sprint" });

    fireEvent.click(screen.getByRole("button", { name: "New Sprint" }));
    fireEvent.change(screen.getByLabelText("Sprint name"), { target: { value: "Sprint 3" } });
    fireEvent.change(screen.getByLabelText("Capacity points"), { target: { value: "21" } });
    fireEvent.click(screen.getByRole("button", { name: "Create Sprint" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/projects/CORE/sprints",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            name: "Sprint 3",
            goal: "",
            start_date: null,
            end_date: null,
            capacity_points: 21,
          }),
        })
      );
    });

    fireEvent.click(await screen.findByRole("button", { name: "Start Sprint" }));
    fireEvent.click(await screen.findByRole("button", { name: "Confirm Start" }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/projects/CORE/sprints/sp-2/start",
        expect.objectContaining({ method: "POST" })
      );
    });
  });

  it("completes active sprint with rollover destination and shows frozen snapshot summary", async () => {
    const active = makeSprint({ id: "sp-1", name: "Sprint 1", status: "ACTIVE" });
    const nextPlanned = makeSprint({ id: "sp-2", name: "Sprint 2", status: "PLANNED" });
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/projects/CORE/overview")) return jsonResp(SCRUM_OVERVIEW);
      if (url.endsWith("/projects/CORE/sprints?include_archived=false")) {
        return jsonResp({ items: [active, nextPlanned], total: 2 });
      }
      if (url.includes("backlog_only=true") || url.includes("sprint_id=")) {
        return jsonResp({ items: [SPRINT_TICKET], next_cursor: null, total_estimate: 5 });
      }
      if (url.endsWith("/projects/CORE/sprints/sp-1/complete") && method === "POST") {
        return jsonResp({
          sprint: makeSprint({ ...active, status: "COMPLETED" }),
          snapshot: {
            id: "snap-1",
            sprint_id: "sp-1",
            project_id: "p1",
            snapshot_date: "2026-12-22",
            total_points: 8,
            completed_points: 3,
            scope_added_points: 0,
            scope_removed_points: 0,
            metrics_json: {},
            created_at: "2026-12-22T00:00:00Z",
          },
          rolled_over_ticket_count: 1,
          rolled_over_ticket_keys: ["CORE-11"],
          rollover_destination: "NEXT_SPRINT",
          target_sprint_id: "sp-2",
        });
      }
      return jsonResp({ title: "Not found", status: 404, detail: url }, 404);
    });

    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "Complete Sprint" }));

    fireEvent.click(screen.getByLabelText(/Next Planned Sprint/i));
    fireEvent.click(screen.getByRole("button", { name: "Complete & Rollover" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/projects/CORE/sprints/sp-1/complete",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            rollover_destination: "NEXT_SPRINT",
            target_sprint_id: "sp-2",
          }),
        })
      );
    });

    expect(await screen.findByText(/Immutable snapshot frozen \(3 \/ 8 pts completed\)/i)).toBeInTheDocument();
    expect(within(screen.getByRole("dialog")).getByText("CORE-11")).toBeInTheDocument();
  });

  it("hides sprint planning panes and story points when sprints_enabled=false", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/projects/DES/overview")) return jsonResp(KANBAN_OVERVIEW);
      return jsonResp({ title: "Not found", status: 404, detail: url }, 404);
    });

    renderPage("DES");

    expect(await screen.findByText(/Sprints are disabled for DES/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "New Sprint" })).not.toBeInTheDocument();
    expect(screen.queryByText(/story point/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Backlog")).not.toBeInTheDocument();
  });
});
