import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createAppQueryClient } from "../../shared/queryKeys";
import type { ProjectMemberItem, ProjectOverviewSummary } from "./backlogFilters";
import { TicketDetailDrawer } from "./TicketDetailDrawer";
import { TicketDetailView } from "./TicketDetailView";
import type {
  AllowedTransitionsResponse,
  AttachmentListResponse,
  CommentListResponse,
  TicketActivityListResponse,
  TicketDetailResponse,
  TicketLinkListResponse,
  TicketWatcherListResponse,
} from "./ticketDetailTypes";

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
    { status_key: "TODO", display_name: "To Do", category: "TODO", position: 0 },
    { status_key: "IN_PROGRESS", display_name: "In Progress", category: "IN_PROGRESS", position: 1 },
    { status_key: "BLOCKED", display_name: "Blocked", category: "BLOCKED", position: 2 },
    { status_key: "DONE", display_name: "Done", category: "DONE", position: 3 },
  ],
  member_count: 2,
  labels: [{ id: "lbl-1", name: "backend", color_token: "indigo" }],
  my_role: "PROJECT_LEAD",
};

const MEMBERS: ProjectMemberItem[] = [
  { id: "m1", user_id: "u1", email: "alice@example.com", display_name: "Alice", role: "PROJECT_LEAD" },
  { id: "m2", user_id: "u2", email: "bob@example.com", display_name: "Bob", role: "CONTRIBUTOR" },
];

function makeTicket(overrides: Partial<TicketDetailResponse> = {}): TicketDetailResponse {
  return {
    id: "t1",
    org_id: "o1",
    project_id: "p1",
    project_key: "CORE",
    ticket_number: 142,
    key: "CORE-142",
    type: "TASK",
    title: "Implement ticket detail view",
    description_md: "Initial description body",
    status_key: "TODO",
    priority: "HIGH",
    assignee_id: "u1",
    reporter_id: "u1",
    epic_id: null,
    parent_ticket_id: null,
    sprint_id: null,
    story_points: 5,
    rollover_count: 0,
    due_date: "2026-12-30",
    rank: "0|hzzzzz:",
    blocker_reason: null,
    resolution: null,
    started_at: "2026-12-20T08:00:00Z",
    completed_at: null,
    blocked_since: null,
    blocked_duration_sec: 3600,
    version: 5,
    created_at: "2026-12-19T08:00:00Z",
    updated_at: "2026-12-20T09:00:00Z",
    labels: [{ id: "lbl-1", project_id: "p1", name: "backend", color_token: "indigo", created_at: "2026-12-19T00:00:00Z" }],
    subtask_summary: { total: 2, completed: 1, in_progress: 1, blocked: 0, percent_complete: 50 },
    watcher_count: 1,
    is_watching: true,
    subtasks: [
      {
        id: "st1",
        key: "CORE-143",
        type: "TASK",
        title: "Build conflict banner",
        status_key: "DONE",
        priority: "MEDIUM",
        assignee_id: "u1",
        story_points: 2,
        due_date: null,
        rank: "0|hzzzzz:",
        version: 1,
      },
    ],
    ...overrides,
  };
}

const TRANSITIONS: AllowedTransitionsResponse = {
  current_status: "TODO",
  transitions: [
    { to_status: "IN_PROGRESS", requires_blocker_reason: false, requires_resolution: false, requires_reason: false, requires_fast_close: false },
    { to_status: "BLOCKED", requires_blocker_reason: true, requires_resolution: false, requires_reason: false, requires_fast_close: false },
  ],
};

const LINKS: TicketLinkListResponse = {
  items: [
    {
      id: "lnk-1",
      link_type: "BLOCKS",
      direction: "OUTGOING",
      ticket: { id: "t2", key: "CORE-200", project_key: "CORE", title: "Release checklist", type: "TASK", status_key: "TODO", priority: "MEDIUM" },
      created_by: "u1",
      created_at: "2026-12-20T08:30:00Z",
    },
  ],
};

const WATCHERS: TicketWatcherListResponse = {
  ticket_key: "CORE-142",
  watcher_count: 1,
  is_watching: true,
  items: [{ user_id: "u1", display_name: "Alice", email: "alice@example.com", created_at: "2026-12-19T08:00:00Z" }],
};

const COMMENTS: CommentListResponse = {
  items: [
    {
      id: "c1",
      ticket_id: "t1",
      project_id: "p1",
      author_id: "u1",
      author_display_name: "Alice",
      author_email: "alice@example.com",
      body_md: "Ready for @bob@example.com review",
      mentioned_user_ids: ["u2"],
      is_edited: false,
      edited_at: null,
      created_at: "2026-12-20T09:15:00Z",
      deleted_at: null,
    },
  ],
};

const ACTIVITY: TicketActivityListResponse = {
  ticket_key: "CORE-142",
  items: [
    {
      id: "act-1",
      kind: "status_change",
      action: "ticket.transition",
      actor_id: "u1",
      actor_display_name: "Alice",
      created_at: "2026-12-20T08:05:00Z",
      before: { status_key: "BACKLOG" },
      after: { status_key: "TODO" },
    },
  ],
};

const ATTACHMENTS: AttachmentListResponse = {
  items: [
    {
      id: "att-1",
      project_id: "p1",
      ticket_id: "t1",
      comment_id: null,
      original_filename: "spec.png",
      mime_type: "image/png",
      size_bytes: 2048,
      sha256: "abc123",
      uploaded_by: "u1",
      is_image: true,
      download_url: "/api/v1/attachments/att-1/download",
      thumbnail_url: "/api/v1/attachments/att-1/thumbnail",
      created_at: "2026-12-20T09:00:00Z",
    },
  ],
};

function jsonResp(body: unknown, status = 200): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function setupMockFetch(
  overrides: Partial<{
    ticket: TicketDetailResponse;
    onPatch: (init?: RequestInit) => Response;
    onTransition: (init?: RequestInit) => Response;
    onPostSubtask: (init?: RequestInit) => Response;
    onPostLink: (init?: RequestInit) => Response;
    onPostComment: (init?: RequestInit) => Response;
    onUploadAttachment: (init?: RequestInit) => Response;
    onWatchToggle: (method: string) => Response;
  }> = {}
) {
  const currentTicket = overrides.ticket ?? makeTicket();
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = (init?.method ?? "GET").toUpperCase();

    if (url.endsWith("/projects/CORE/overview")) return jsonResp(OVERVIEW);
    if (url.endsWith("/projects/CORE/members")) return jsonResp(MEMBERS);
    if (url.endsWith("/tickets/CORE-142/transitions")) return jsonResp(TRANSITIONS);
    if (url.endsWith("/tickets/CORE-142/links") && method === "GET") return jsonResp(LINKS);
    if (url.endsWith("/tickets/CORE-142/links") && method === "POST") {
      return overrides.onPostLink ? overrides.onPostLink(init) : jsonResp(LINKS.items[0], 201);
    }
    if (url.endsWith("/tickets/CORE-142/watchers")) return jsonResp(WATCHERS);
    if (url.endsWith("/tickets/CORE-142/watch")) {
      return overrides.onWatchToggle
        ? overrides.onWatchToggle(method)
        : jsonResp({ ticket_key: "CORE-142", is_watching: method === "POST", watcher_count: method === "POST" ? 1 : 0 });
    }
    if (url.endsWith("/tickets/CORE-142/comments") && method === "GET") return jsonResp(COMMENTS);
    if (url.endsWith("/tickets/CORE-142/comments") && method === "POST") {
      return overrides.onPostComment ? overrides.onPostComment(init) : jsonResp(COMMENTS.items[0], 201);
    }
    if (url.endsWith("/tickets/CORE-142/activity")) return jsonResp(ACTIVITY);
    if (url.endsWith("/tickets/CORE-142/attachments") && method === "GET") return jsonResp(ATTACHMENTS);
    if (url.endsWith("/tickets/CORE-142/attachments") && method === "POST") {
      return overrides.onUploadAttachment ? overrides.onUploadAttachment(init) : jsonResp(ATTACHMENTS.items[0], 201);
    }
    if (url.endsWith("/tickets/CORE-142/subtasks") && method === "POST") {
      return overrides.onPostSubtask ? overrides.onPostSubtask(init) : jsonResp(currentTicket, 201);
    }
    if (url.endsWith("/tickets/CORE-142/transition") && method === "POST") {
      return overrides.onTransition
        ? overrides.onTransition(init)
        : jsonResp({ ...currentTicket, status_key: "IN_PROGRESS", version: currentTicket.version + 1, warnings: [] });
    }
    if (url.endsWith("/tickets/CORE-142") && method === "GET") return jsonResp(currentTicket);
    if (url.endsWith("/tickets/CORE-142") && method === "PATCH") {
      if (overrides.onPatch) return overrides.onPatch(init);
      const parsed = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
      return jsonResp({ ...currentTicket, ...parsed, version: currentTicket.version + 1 });
    }
    return jsonResp({ title: "Not found", status: 404, detail: `Unhandled ${method} ${url}` }, 404);
  });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("TicketDetailView", () => {
  it("renders detail sections, respects allowed transitions, and shows chronological activity", async () => {
    setupMockFetch();
    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <TicketDetailView ticketKey="CORE-142" projectKey="CORE" currentUserId="u1" onNavigate={vi.fn()} />
      </QueryClientProvider>
    );

    expect(await screen.findByDisplayValue("Implement ticket detail view")).toBeInTheDocument();
    expect(screen.getByText("Build conflict banner")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Subtask progress" })).toHaveAttribute("aria-valuenow", "50");
    expect(screen.getByText("CORE-200")).toBeInTheDocument();
    expect(screen.getByText("spec.png")).toBeInTheDocument();
    expect(screen.getByText(/Ready for @bob@example.com review/)).toBeInTheDocument();
    expect(screen.getByText("ticket.transition")).toBeInTheDocument();

    const statusSelect = screen.getByLabelText("Ticket status") as HTMLSelectElement;
    const optionValues = Array.from(statusSelect.options).map((o) => o.value);
    expect(optionValues).toEqual(["TODO", "IN_PROGRESS", "BLOCKED"]);
    expect(optionValues).not.toContain("DONE");
  });

  it("handles 409 Conflict without losing unsaved text and supports review diff & force save", async () => {
    const serverV6 = makeTicket({
      version: 6,
      description_md: "Server updated description by teammate",
    });
    const patchCalls: Array<{ ifMatch: string | null; body: Record<string, unknown> }> = [];
    let attempt = 0;

    setupMockFetch({
      onPatch: (init) => {
        attempt += 1;
        const headers = new Headers(init?.headers);
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        patchCalls.push({ ifMatch: headers.get("If-Match"), body });
        if (attempt === 1) {
          return jsonResp(
            {
              title: "Version conflict",
              status: 409,
              detail: "Ticket version mismatch.",
              error_code: "VERSION_CONFLICT",
              latest_server_state: serverV6,
            },
            409
          );
        }
        return jsonResp({ ...serverV6, ...body, version: 7 });
      },
    });

    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <TicketDetailView ticketKey="CORE-142" projectKey="CORE" currentUserId="u1" onNavigate={vi.fn()} />
      </QueryClientProvider>
    );

    const descBox = await screen.findByLabelText("Ticket description");
    fireEvent.change(descBox, { target: { value: "My unsaved local edit" } });
    fireEvent.click(screen.getByRole("button", { name: /Save Changes/i }));

    expect(await screen.findByTestId("conflict-banner")).toBeInTheDocument();
    expect((screen.getByLabelText("Ticket description") as HTMLTextAreaElement).value).toBe("My unsaved local edit");
    expect(screen.getByRole("button", { name: /Reload latest \(copy my text\)/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Review diff & force save/i }));
    expect(screen.getByText(/Server updated description by teammate/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Force save as version 7/i }));
    await waitFor(() => expect(patchCalls).toHaveLength(2));
    expect(patchCalls[0]?.ifMatch).toBe('W/"5"');
    expect(patchCalls[1]?.ifMatch).toBe('W/"6"');
    expect(patchCalls[1]?.body.version).toBe(6);
    await waitFor(() => expect(screen.queryByTestId("conflict-banner")).not.toBeInTheDocument());
  });

  it("supports reloading latest server state and copying unsaved text on 409 Conflict", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });
    const serverV6 = makeTicket({ version: 6, description_md: "Fresh server text" });

    setupMockFetch({
      onPatch: () =>
        jsonResp(
          {
            title: "Version conflict",
            status: 409,
            detail: "Stale edit",
            error_code: "VERSION_CONFLICT",
            latest_server_state: serverV6,
          },
          409
        ),
    });

    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <TicketDetailView ticketKey="CORE-142" projectKey="CORE" currentUserId="u1" onNavigate={vi.fn()} />
      </QueryClientProvider>
    );

    const descBox = await screen.findByLabelText("Ticket description");
    fireEvent.change(descBox, { target: { value: "Draft to preserve" } });
    fireEvent.click(screen.getByRole("button", { name: /Save Changes/i }));

    await screen.findByTestId("conflict-banner");
    fireEvent.click(screen.getByRole("button", { name: /Reload latest \(copy my text\)/i }));

    await waitFor(() => expect(writeText).toHaveBeenCalled());
    expect(writeText.mock.calls[0]?.[0]).toContain("Draft to preserve");
    await waitFor(() =>
      expect((screen.getByLabelText("Ticket description") as HTMLTextAreaElement).value).toBe("Fresh server text")
    );
  });

  it("supports guarded transitions, subtasks, links, @mention comments, and attachment upload", async () => {
    let transitionBody: Record<string, unknown> | null = null;
    let subtaskBody: Record<string, unknown> | null = null;
    let linkBody: Record<string, unknown> | null = null;
    let commentBody: Record<string, unknown> | null = null;
    let uploadedFormData = false;

    setupMockFetch({
      onTransition: (init) => {
        transitionBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        return jsonResp({ ...makeTicket(), status_key: "BLOCKED", blocker_reason: "Waiting on vendor", version: 6, warnings: [] });
      },
      onPostSubtask: (init) => {
        subtaskBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        return jsonResp(makeTicket(), 201);
      },
      onPostLink: (init) => {
        linkBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        return jsonResp(LINKS.items[0], 201);
      },
      onPostComment: (init) => {
        commentBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        return jsonResp(COMMENTS.items[0], 201);
      },
      onUploadAttachment: (init) => {
        uploadedFormData = init?.body instanceof FormData;
        return jsonResp(ATTACHMENTS.items[0], 201);
      },
    });

    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <TicketDetailView ticketKey="CORE-142" projectKey="CORE" currentUserId="u1" onNavigate={vi.fn()} />
      </QueryClientProvider>
    );

    await screen.findByDisplayValue("Implement ticket detail view");

    fireEvent.change(screen.getByLabelText("Ticket status"), { target: { value: "BLOCKED" } });
    fireEvent.change(screen.getByLabelText("Blocker reason"), { target: { value: "Waiting on vendor" } });
    fireEvent.click(screen.getByRole("button", { name: /Confirm Transition/i }));
    await waitFor(() => expect(transitionBody).toMatchObject({ to_status: "BLOCKED", blocker_reason: "Waiting on vendor" }));

    fireEvent.change(screen.getByLabelText("New subtask title"), { target: { value: "Add E2E test" } });
    fireEvent.click(screen.getByRole("button", { name: /Add Subtask/i }));
    await waitFor(() => expect(subtaskBody).toEqual({ title: "Add E2E test" }));

    fireEvent.change(screen.getByLabelText("Target ticket key"), { target: { value: "core-300" } });
    fireEvent.click(screen.getByRole("button", { name: /Add Link/i }));
    await waitFor(() => expect(linkBody).toEqual({ link_type: "RELATES_TO", target_ticket_key: "CORE-300" }));

    fireEvent.click(screen.getByRole("button", { name: "@Bob" }));
    fireEvent.change(screen.getByLabelText("Add comment"), { target: { value: "@bob@example.com please check" } });
    fireEvent.click(screen.getByRole("button", { name: /Post Comment/i }));
    await waitFor(() => expect(commentBody).toEqual({ body_md: "@bob@example.com please check" }));

    const fileInput = screen.getByLabelText("Upload attachment");
    const sampleFile = new File(["hello"], "notes.txt", { type: "text/plain" });
    fireEvent.change(fileInput, { target: { files: [sampleFile] } });
    await waitFor(() => expect(uploadedFormData).toBe(true));
  });

  it("renders TicketDetailDrawer and closes on Close button and Escape key", async () => {
    setupMockFetch();
    const onClose = vi.fn();
    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <TicketDetailDrawer
          ticketKey="CORE-142"
          projectKey="CORE"
          currentUserId="u1"
          onClose={onClose}
          onNavigate={vi.fn()}
        />
      </QueryClientProvider>
    );

    expect(await screen.findByRole("dialog", { name: /Ticket detail CORE-142/i })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: /Close ticket drawer/i }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it("hides Story Points input when sprints_enabled=false", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/projects/CORE/overview")) {
        return jsonResp({ ...OVERVIEW, project: { ...OVERVIEW.project, sprints_enabled: false } });
      }
      if (url.endsWith("/projects/CORE/members")) return jsonResp(MEMBERS);
      if (url.endsWith("/tickets/CORE-142/transitions")) return jsonResp(TRANSITIONS);
      if (url.endsWith("/tickets/CORE-142/links")) return jsonResp(LINKS);
      if (url.endsWith("/tickets/CORE-142/watchers")) return jsonResp(WATCHERS);
      if (url.endsWith("/tickets/CORE-142/comments")) return jsonResp(COMMENTS);
      if (url.endsWith("/tickets/CORE-142/activity")) return jsonResp(ACTIVITY);
      if (url.endsWith("/tickets/CORE-142/attachments")) return jsonResp(ATTACHMENTS);
      if (url.endsWith("/tickets/CORE-142")) return jsonResp(makeTicket());
      return jsonResp({ title: "Not found", status: 404, detail: url }, 404);
    });

    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <TicketDetailView ticketKey="CORE-142" projectKey="CORE" currentUserId="u1" onNavigate={vi.fn()} />
      </QueryClientProvider>
    );

    await screen.findByText("CORE-142");
    expect(screen.queryByLabelText("Story points")).not.toBeInTheDocument();
  });
});
