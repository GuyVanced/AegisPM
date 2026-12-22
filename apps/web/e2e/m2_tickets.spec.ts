import { expect, Page, test } from "@playwright/test";

const USER = {
  id: "u-arjun",
  email: "dev.arjun@office.local",
  display_name: "Arjun Dev",
  global_role: "ORG_MEMBER",
  timezone: "Asia/Kathmandu",
  preferences_json: {},
};

const PROJECTS = [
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

function buildTicket(overrides: Record<string, unknown> = {}) {
  return {
    id: "t-1",
    org_id: "o-1",
    project_id: "p-core",
    project_key: "CORE",
    ticket_number: 1,
    key: "CORE-1",
    type: "STORY",
    title: "Implement webhook retry queue",
    description_md: "Initial retry specification.",
    status_key: "IN_PROGRESS",
    priority: "HIGH",
    assignee_id: "u-arjun",
    reporter_id: "u-sara",
    epic_id: null,
    parent_ticket_id: null,
    story_points: 5,
    due_date: "2026-12-25",
    rank: "0|hzzzzz:",
    blocker_reason: null,
    resolution: null,
    started_at: "2026-12-20T08:00:00Z",
    completed_at: null,
    blocked_since: null,
    blocked_duration_sec: 0,
    version: 1,
    created_at: "2026-12-19T08:00:00Z",
    updated_at: "2026-12-20T08:00:00Z",
    labels: [],
    subtask_summary: { total: 1, completed: 0, in_progress: 1, blocked: 0, percent_complete: 0 },
    watcher_count: 1,
    is_watching: true,
    subtasks: [],
    ...overrides,
  };
}

async function mockAuthBootstrap(page: Page) {
  await page.route("**/api/v1/setup/status", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ initialized: true }) })
  );
  await page.route("**/api/v1/auth/me", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(USER) })
  );
  await page.route("**/api/v1/auth/csrf", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ csrf_token: "e2e-csrf" }) })
  );
  await page.route("**/api/v1/projects", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(PROJECTS) })
  );
}

test.describe("M2 Tickets, Conflict Recovery, My Work & Inbox", () => {
  test("supports keyboard-only ticket creation (C -> type -> Ctrl+Enter)", async ({ page }) => {
    await mockAuthBootstrap(page);
    await page.route("**/api/v1/my-work", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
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
      })
    );

    let createdPayload: Record<string, unknown> | null = null;
    await page.route("**/api/v1/projects/CORE/tickets", async (route) => {
      if (route.request().method() === "POST") {
        createdPayload = route.request().postDataJSON() as Record<string, unknown>;
        await route.fulfill({
          status: 201,
          contentType: "application/json",
          body: JSON.stringify(buildTicket({ key: "CORE-99", ticket_number: 99, title: createdPayload.title })),
        });
        return;
      }
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [], total_count: 0, total_estimate: 0, next_cursor: null }) });
    });

    await page.goto("/my-work");
    await expect(page.getByRole("heading", { name: "My Work" })).toBeVisible();

    await page.keyboard.press("c");
    const dialog = page.getByRole("dialog", { name: /quick create ticket/i });
    await expect(dialog).toBeVisible();

    const titleInput = dialog.getByPlaceholder(/summarize the work item/i);
    await expect(titleInput).toBeFocused();
    await page.keyboard.type("Keyboard created E2E ticket");
    await page.keyboard.press("Control+Enter");

    await expect(dialog).toBeHidden();
    expect(createdPayload).not.toBeNull();
    expect(createdPayload?.title).toBe("Keyboard created E2E ticket");
  });

  test("displays 409 Conflict banner with preserved draft and supports Force Save", async ({ page }) => {
    await mockAuthBootstrap(page);
    let serverTicket = buildTicket({ version: 1 });
    let patchCount = 0;
    const seenIfMatches: Array<string | undefined> = [];

    await page.route("**/api/v1/projects/CORE", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          project: { ...PROJECTS[0], description: null, auditor_visible: true },
          permissions: { can_read: true, can_create_ticket: true, can_update_settings: false },
          statuses: [
            { status_key: "TODO", display_name: "To Do", category: "TODO", position: 0 },
            { status_key: "IN_PROGRESS", display_name: "In Progress", category: "IN_PROGRESS", position: 1 },
            { status_key: "BLOCKED", display_name: "Blocked", category: "BLOCKED", position: 2 },
            { status_key: "DONE", display_name: "Done", category: "DONE", position: 3 },
          ],
          member_count: 2,
          labels: [],
          my_role: "CONTRIBUTOR",
        }),
      })
    );
    await page.route("**/api/v1/projects/CORE/members", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([{ id: "m1", user_id: "u-arjun", email: USER.email, display_name: USER.display_name, role: "CONTRIBUTOR" }]),
      })
    );
    await page.route("**/api/v1/tickets/CORE-1/transitions", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ current_status: "IN_PROGRESS", transitions: [] }) })
    );
    await page.route("**/api/v1/tickets/CORE-1/links", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [] }) })
    );
    await page.route("**/api/v1/tickets/CORE-1/watchers", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ticket_key: "CORE-1", watcher_count: 1, is_watching: true, items: [] }) })
    );
    await page.route("**/api/v1/tickets/CORE-1/comments*", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [] }) })
    );
    await page.route("**/api/v1/tickets/CORE-1/activity*", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [] }) })
    );
    await page.route("**/api/v1/tickets/CORE-1/attachments", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [] }) })
    );
    await page.route("**/api/v1/tickets/CORE-1", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(serverTicket) });
        return;
      }
      if (route.request().method() === "PATCH") {
        patchCount += 1;
        seenIfMatches.push(route.request().headers()["if-match"]);
        if (patchCount === 1) {
          serverTicket = buildTicket({ version: 2, title: "Teammate updated title" });
          await route.fulfill({
            status: 409,
            contentType: "application/problem+json",
            body: JSON.stringify({
              title: "Version Conflict",
              status: 409,
              detail: "Ticket was modified by another user.",
              error_code: "VERSION_CONFLICT",
              latest_server_state: serverTicket,
            }),
          });
          return;
        }
        const body = route.request().postDataJSON() as { title?: string };
        serverTicket = buildTicket({ version: 3, title: body.title ?? serverTicket.title });
        await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(serverTicket) });
      }
    });

    await page.goto("/p/CORE/tickets/CORE-1");
    const titleInput = page.getByLabel("Ticket title");
    await expect(titleInput).toHaveValue("Implement webhook retry queue");

    await titleInput.fill("My concurrent title edit");
    await page.getByRole("button", { name: "Save Changes" }).click();

    const banner = page.getByTestId("conflict-banner");
    await expect(banner).toBeVisible();
    await expect(banner).toContainText("version 2");
    await expect(titleInput).toHaveValue("My concurrent title edit");

    await banner.getByRole("button", { name: /review diff & force save/i }).click();
    await banner.getByRole("button", { name: /force save as version 3/i }).click();

    await expect(banner).toBeHidden();
    await expect(titleInput).toHaveValue("My concurrent title edit");
    expect(seenIfMatches).toEqual(['W/"1"', 'W/"2"']);
  });

  test("renders My Work bands and marks Inbox notifications read", async ({ page }) => {
    await mockAuthBootstrap(page);
    await page.route("**/api/v1/my-work", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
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
            unread_mentions_count: 1,
            unread_notifications_count: 1,
          },
        }),
      })
    );

    let notifReadAt: string | null = null;
    await page.route("**/api/v1/notifications/stream", (route) =>
      route.fulfill({
        status: 200,
        contentType: "text/event-stream",
        body: 'event: connected\ndata: {"status":"connected"}\n\n',
      })
    );
    await page.route("**/api/v1/notifications?*", (route) => {
      const items = [
        {
          id: "n-1",
          user_id: "u-arjun",
          project_id: "p-core",
          project_key: "CORE",
          ticket_id: "t-3",
          ticket_key: "CORE-3",
          event_type: "comment.mention",
          title: "Mentioned on CORE-3",
          body: "@dev.arjun please verify webhook idempotency headers.",
          read_at: notifReadAt,
          created_at: "2026-12-20T09:15:00Z",
        },
      ];
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items, unread_count: notifReadAt ? 0 : 1, total_count: 1, next_cursor: null }),
      });
    });
    await page.route("**/api/v1/notifications/n-1/read", (route) => {
      notifReadAt = "2026-12-21T10:00:00Z";
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "n-1",
          user_id: "u-arjun",
          project_id: "p-core",
          project_key: "CORE",
          ticket_id: "t-3",
          ticket_key: "CORE-3",
          event_type: "comment.mention",
          title: "Mentioned on CORE-3",
          body: "@dev.arjun please verify webhook idempotency headers.",
          read_at: notifReadAt,
          created_at: "2026-12-20T09:15:00Z",
        }),
      });
    });

    await page.goto("/my-work");
    await expect(page.getByTestId("my-work-band-urgent")).toContainText("Fix duplicate invoice webhook delivery");
    await expect(page.getByTestId("my-work-band-assigned")).toContainText("Implement webhook retry queue");
    await expect(page.getByTestId("my-work-band-watching")).toContainText("Add ledger reconciliation endpoint");

    await page.getByRole("navigation").getByRole("button", { name: "Inbox" }).click();
    await expect(page.getByRole("heading", { name: /Inbox/i })).toBeVisible();
    await expect(page.getByText("1 unread")).toBeVisible();

    await page.getByRole("button", { name: "Mark read: Mentioned on CORE-3" }).click();
    await expect(page.getByText("0 unread")).toBeVisible();
  });
});
