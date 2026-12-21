import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { NavProject, NavUser } from "../../shared/AppShell";
import { createAppQueryClient } from "../../shared/queryKeys";
import { MyWorkPage, MyWorkResponse } from "./MyWorkPage";

const USER: NavUser = {
  id: "u-arjun",
  email: "dev.arjun@office.local",
  display_name: "Arjun Dev",
  global_role: "ORG_MEMBER",
  timezone: "Asia/Kathmandu",
  preferences_json: {},
};

const PROJECTS: NavProject[] = [
  {
    id: "p-core",
    key: "CORE",
    name: "Internal Billing Platform",
    template_type: "SOFTWARE_SCRUM",
    status: "ACTIVE",
    sprints_enabled: true,
    qa_gate_enabled: true,
  },
];

const MY_WORK_PAYLOAD: MyWorkResponse = {
  urgent_or_blocked: [
    {
      id: "t-3",
      key: "CORE-3",
      project_id: "p-core",
      project_key: "CORE",
      project_name: "Internal Billing Platform",
      type: "BUG",
      title: "Fix duplicate invoice webhook delivery",
      status_key: "BLOCKED",
      priority: "URGENT",
      assignee_id: "u-arjun",
      due_date: "2026-12-18",
      is_overdue: true,
      blocker_reason: "Waiting on staging webhook credentials",
      updated_at: "2026-12-20T09:00:00Z",
      is_watching: true,
    },
  ],
  assigned_active: [
    {
      id: "t-1",
      key: "CORE-1",
      project_id: "p-core",
      project_key: "CORE",
      project_name: "Internal Billing Platform",
      type: "STORY",
      title: "Implement webhook retry queue",
      status_key: "IN_PROGRESS",
      priority: "HIGH",
      assignee_id: "u-arjun",
      due_date: "2026-12-25",
      is_overdue: false,
      blocker_reason: null,
      updated_at: "2026-12-20T08:00:00Z",
      is_watching: true,
    },
  ],
  watched: [
    {
      id: "t-4",
      key: "CORE-4",
      project_id: "p-core",
      project_key: "CORE",
      project_name: "Internal Billing Platform",
      type: "TASK",
      title: "Add ledger reconciliation endpoint",
      status_key: "IN_REVIEW",
      priority: "MEDIUM",
      assignee_id: "u-maya",
      due_date: null,
      is_overdue: false,
      blocker_reason: null,
      updated_at: "2026-12-20T07:00:00Z",
      is_watching: true,
    },
  ],
  summary: {
    urgent_or_blocked_count: 1,
    assigned_active_count: 1,
    watched_count: 1,
    overdue_count: 1,
    unread_mentions_count: 2,
    unread_notifications_count: 3,
  },
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("MyWorkPage", () => {
  it("renders Urgent/Blocked, Assigned Active, and Watching bands and navigates on click", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(MY_WORK_PAYLOAD), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );
    const onNavigate = vi.fn();
    const onOpenQuickCreate = vi.fn();

    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <MyWorkPage
          user={USER}
          projects={PROJECTS}
          onNavigate={onNavigate}
          onOpenQuickCreate={onOpenQuickCreate}
        />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Fix duplicate invoice webhook delivery")).toBeInTheDocument();
    });

    expect(fetchSpy).toHaveBeenCalledWith("/api/v1/my-work", expect.objectContaining({ credentials: "include" }));
    expect(screen.getByText(/Waiting on staging webhook credentials/)).toBeInTheDocument();
    expect(screen.getAllByText("Overdue").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("Implement webhook retry queue")).toBeInTheDocument();
    expect(screen.getByText("Add ledger reconciliation endpoint")).toBeInTheDocument();
    expect(screen.getByTestId("my-work-band-urgent")).toBeInTheDocument();
    expect(screen.getByTestId("my-work-band-assigned")).toBeInTheDocument();
    expect(screen.getByTestId("my-work-band-watching")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Implement webhook retry queue"));
    expect(onNavigate).toHaveBeenCalledWith("/p/CORE/tickets/CORE-1");

    fireEvent.click(screen.getByLabelText("Preview CORE-3 in drawer"));
    expect(onNavigate).toHaveBeenCalledWith("/my-work?ticket=CORE-3");

    fireEvent.click(screen.getByRole("button", { name: /New Ticket/i }));
    expect(onOpenQuickCreate).toHaveBeenCalledTimes(1);
  });

  it("shows empty band copy and project membership empty state when no tickets exist", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          urgent_or_blocked: [],
          assigned_active: [],
          watched: [],
          summary: {
            urgent_or_blocked_count: 0,
            assigned_active_count: 0,
            watched_count: 0,
            overdue_count: 0,
            unread_mentions_count: 0,
            unread_notifications_count: 0,
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <MyWorkPage user={USER} projects={[]} onNavigate={vi.fn()} onOpenQuickCreate={vi.fn()} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("No urgent or blocked tickets right now.")).toBeInTheDocument();
    });
    expect(screen.getByText("No active assigned tickets.")).toBeInTheDocument();
    expect(screen.getByText("No project memberships yet")).toBeInTheDocument();
  });
});
