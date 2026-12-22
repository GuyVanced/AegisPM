import { expect, Page, test } from "@playwright/test";

const ADMIN_USER = {
  id: "u-sara",
  email: "pm.sara@office.local",
  display_name: "Sara PM",
  global_role: "ORG_ADMIN",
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
  {
    id: "p-des",
    key: "DES",
    name: "Q1 Brand & Portal Refresh",
    template_type: "DESIGN_REVIEW",
    status: "ACTIVE",
    sprints_enabled: false,
    qa_gate_enabled: false,
  },
];

const CORE_OVERVIEW = {
  project: PROJECTS[0],
  permissions: {
    can_read: true,
    can_update_settings: true,
    can_manage_labels: true,
    can_manage_members: true,
    can_archive: true,
    can_create_ticket: true,
    can_manage_sprints: true,
    can_qa_approve: true,
  },
  statuses: [
    { status_key: "TODO", display_name: "To Do", category: "TODO", position: 1, wip_limit: null },
    { status_key: "IN_PROGRESS", display_name: "In Progress", category: "IN_PROGRESS", position: 2, wip_limit: 1 },
    { status_key: "BLOCKED", display_name: "Blocked", category: "BLOCKED", position: 3, wip_limit: null },
    { status_key: "DONE", display_name: "Done", category: "DONE", position: 4, wip_limit: null },
  ],
  member_count: 5,
  labels: [{ id: "lbl-1", name: "payments", color_token: "amber" }],
  my_role: "PROJECT_ADMIN",
};

const DES_OVERVIEW = {
  project: PROJECTS[1],
  permissions: {
    can_read: true,
    can_update_settings: true,
    can_create_ticket: true,
    can_manage_sprints: false,
  },
  statuses: [
    { status_key: "TODO", display_name: "To Do", category: "TODO", position: 1, wip_limit: null },
    { status_key: "IN_PROGRESS", display_name: "In Progress", category: "IN_PROGRESS", position: 2, wip_limit: null },
    { status_key: "DONE", display_name: "Done", category: "DONE", position: 3, wip_limit: null },
  ],
  member_count: 2,
  labels: [],
  my_role: "PROJECT_LEAD",
};

function makeTicket(overrides: Record<string, unknown> = {}) {
  return {
    id: "t-1",
    org_id: "o-1",
    project_id: "p-core",
    project_key: "CORE",
    ticket_number: 1,
    key: "CORE-1",
    type: "STORY",
    title: "Implement webhook retry queue",
    description_md: "Retry delivery queue.",
    status_key: "IN_PROGRESS",
    priority: "HIGH",
    assignee_id: "u-arjun",
    reporter_id: "u-sara",
    epic_id: null,
    parent_ticket_id: null,
    sprint_id: "sp-1",
    story_points: 5,
    due_date: "2026-12-25",
    rank: "0|hzzzzz:",
    blocker_reason: null,
    resolution: null,
    rollover_count: 0,
    version: 1,
    created_at: "2026-12-19T08:00:00Z",
    updated_at: "2026-12-20T08:00:00Z",
    labels: [],
    subtask_summary: { total: 0, completed: 0, in_progress: 0, blocked: 0, percent_complete: 0 },
    watcher_count: 1,
    is_watching: true,
    ...overrides,
  };
}

function makeSprint(overrides: Record<string, unknown> = {}) {
  return {
    id: "sp-1",
    project_id: "p-core",
    name: "Sprint 1 — Webhook Reliability",
    goal: "Stabilize billing webhooks.",
    status: "ACTIVE",
    start_date: "2026-12-19",
    end_date: "2027-01-02",
    capacity_points: 20,
    committed_points: 8,
    started_at: "2026-12-19T08:00:00Z",
    completed_at: null,
    version: 1,
    created_at: "2026-12-18T08:00:00Z",
    updated_at: "2026-12-19T08:00:00Z",
    metrics: {
      total_tickets: 2,
      completed_tickets: 1,
      incomplete_tickets: 1,
      total_points: 8,
      completed_points: 5,
      incomplete_points: 3,
      scope_added_count: 0,
      scope_removed_count: 0,
    },
    ...overrides,
  };
}

async function mockAuthBootstrap(page: Page) {
  await page.route("**/api/v1/setup/status", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ initialized: true }) })
  );
  await page.route("**/api/v1/auth/me", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(ADMIN_USER) })
  );
  await page.route("**/api/v1/auth/csrf", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ csrf_token: "e2e-csrf" }) })
  );
  await page.route("**/api/v1/projects", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(PROJECTS) })
  );
}

test.describe("M3 Sprints, Real-Time Board, Bulk Actions & Isolated Slack", () => {
  test("supports Sprint Planning mid-sprint scope assignment and atomic rollover to next planned sprint", async ({ page }) => {
    await mockAuthBootstrap(page);
    await page.route("**/api/v1/projects/CORE/overview", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(CORE_OVERVIEW) })
    );

    let activeSprint = makeSprint();
    const plannedSprint = makeSprint({
      id: "sp-2",
      name: "Sprint 2 — Ledger Reconciliation",
      status: "PLANNED",
      started_at: null,
      committed_points: 0,
      metrics: {
        total_tickets: 0,
        completed_tickets: 0,
        incomplete_tickets: 0,
        total_points: 0,
        completed_points: 0,
        incomplete_points: 0,
        scope_added_count: 0,
        scope_removed_count: 0,
      },
    });
    const backlogTickets = [
      makeTicket({ id: "t-4", key: "CORE-4", ticket_number: 4, title: "Add ledger checksum", status_key: "TODO", sprint_id: null, story_points: 3 }),
    ];
    let sprintTickets = [
      makeTicket({ id: "t-1", key: "CORE-1", title: "Webhook retry queue", status_key: "DONE", story_points: 5 }),
      makeTicket({ id: "t-3", key: "CORE-3", ticket_number: 3, title: "Fix duplicate invoice webhook", status_key: "BLOCKED", story_points: 3 }),
    ];

    await page.route("**/api/v1/projects/CORE/sprints**", async (route) => {
      const url = route.request().url();
      const method = route.request().method();
      if (url.includes("/sp-1/tickets") && method === "POST") {
        const moved = backlogTickets.shift();
        if (moved) {
          sprintTickets = [...sprintTickets, { ...moved, sprint_id: "sp-1" }];
          activeSprint = makeSprint({
            metrics: {
              ...activeSprint.metrics,
              total_tickets: sprintTickets.length,
              incomplete_tickets: 2,
              total_points: 11,
              incomplete_points: 6,
              scope_added_count: 1,
            },
          });
        }
        await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(activeSprint) });
        return;
      }
      if (url.includes("/sp-1/complete") && method === "POST") {
        activeSprint = makeSprint({ status: "COMPLETED", completed_at: "2026-12-22T10:00:00Z" });
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            sprint: activeSprint,
            rollover_destination: "NEXT_SPRINT",
            target_sprint_id: "sp-2",
            rolled_over_ticket_keys: ["CORE-3", "CORE-4"],
            rolled_over_ticket_count: 2,
            snapshot: {
              id: "snap-1",
              sprint_id: "sp-1",
              project_id: "p-core",
              committed_points: 8,
              total_points: 11,
              completed_points: 5,
              carried_over_points: 6,
              scope_added_count: 1,
              scope_removed_count: 0,
              created_at: "2026-12-22T10:00:00Z",
            },
          }),
        });
        return;
      }
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: [activeSprint, plannedSprint], total: 2 }),
      });
    });

    await page.route("**/api/v1/projects/CORE/tickets**", async (route) => {
      const url = route.request().url();
      const items = url.includes("backlog_only=true") ? backlogTickets : sprintTickets;
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items, total_count: items.length, total_estimate: 8, next_cursor: null }),
      });
    });

    await page.goto("/p/CORE/sprints");
    await expect(page.getByText("Sprint 1 — Webhook Reliability").first()).toBeVisible();
    await expect(page.getByText("CORE-4")).toBeVisible();

    // Move CORE-4 from Backlog into active Sprint 1
    await page.getByRole("button", { name: "Move CORE-4 to sprint" }).click();
    await expect(page.getByText("Scope: +1 / -0")).toBeVisible();

    // Complete sprint & roll over incomplete tickets to Sprint 2
    await page.getByRole("button", { name: /Complete Sprint/i }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    await dialog.getByText(/Next Planned Sprint/i).click();
    await dialog.getByLabel("Target planned sprint").selectOption("sp-2");
    await dialog.getByRole("button", { name: /Complete & Rollover/i }).click();

    await expect(dialog.getByText("Sprint Completed")).toBeVisible();
    await expect(dialog.getByText(/Rolled over 2 ticket\(s\)/)).toBeVisible();
    await expect(dialog.getByText("CORE-3")).toBeVisible();
  });

  test("renders Board WIP warnings, live SSE updates, swimlanes, and hides sprints in DES Kanban mode", async ({ page }) => {
    await page.addInitScript(() => {
      const instances: Array<{ emit: (type: string, data: unknown) => void }> = [];
      class FakeEventSource {
        listeners: Record<string, Array<(ev: MessageEvent) => void>> = {};
        onopen: (() => void) | null = null;
        onerror: (() => void) | null = null;
        constructor() {
          const entry = {
            emit: (type: string, data: unknown) => {
              const ev = new MessageEvent(type, { data: JSON.stringify(data) });
              (this.listeners[type] || []).forEach((fn) => fn(ev));
            },
          };
          instances.push(entry);
          setTimeout(() => {
            if (this.onopen) this.onopen();
            (this.listeners["open"] || []).forEach((fn) => fn(new MessageEvent("open")));
            (this.listeners["connected"] || []).forEach((fn) => fn(new MessageEvent("connected")));
          }, 10);
        }
        addEventListener(type: string, fn: (ev: MessageEvent) => void) {
          this.listeners[type] = this.listeners[type] || [];
          this.listeners[type].push(fn);
        }
        removeEventListener() {}
        close() {}
      }
      (window as unknown as Record<string, unknown>).EventSource = FakeEventSource;
      (window as unknown as Record<string, unknown>).__SSE_INSTANCES__ = instances;
    });

    await mockAuthBootstrap(page);
    await page.route("**/api/v1/projects/CORE/overview", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(CORE_OVERVIEW) })
    );
    await page.route("**/api/v1/projects/CORE/members", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([{ user_id: "u-arjun", display_name: "Arjun Dev", email: "dev.arjun@office.local", role: "CONTRIBUTOR" }]),
      })
    );
    await page.route("**/api/v1/projects/CORE/sprints**", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [makeSprint()], total: 1 }) })
    );

    let boardTickets = [
      makeTicket({ id: "t-1", key: "CORE-1", title: "Webhook retry queue", status_key: "IN_PROGRESS", priority: "HIGH" }),
      makeTicket({ id: "t-2", key: "CORE-2", ticket_number: 2, title: "Backoff scheduler", status_key: "IN_PROGRESS", priority: "URGENT" }),
    ];

    await page.route("**/api/v1/projects/CORE/tickets**", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: boardTickets, total_count: boardTickets.length, total_estimate: 8, next_cursor: null }),
      })
    );

    await page.goto("/p/CORE/board");
    await expect(page.getByTestId("sse-status-pill")).toContainText("Live");
    // WIP limit for IN_PROGRESS is 1, and we have 2 tickets -> WIP warning badge visible
    await expect(page.getByTestId("wip-warning-IN_PROGRESS")).toBeVisible();

    // Switch swimlane grouping to Priority
    await page.getByLabel("Swimlane grouping").selectOption("priority");
    await expect(page.getByText("URGENT").first()).toBeVisible();

    // Simulate real-time SSE ticket.created pushing CORE-5 without page refresh
    boardTickets = [
      ...boardTickets,
      makeTicket({ id: "t-5", key: "CORE-5", ticket_number: 5, title: "Live SSE synced ticket", status_key: "TODO", priority: "HIGH" }),
    ];
    await page.evaluate(() => {
      const list = (window as unknown as { __SSE_INSTANCES__: Array<{ emit: (t: string, d: unknown) => void }> }).__SSE_INSTANCES__;
      list.forEach((inst) => inst.emit("ticket.created", { ticket_id: "t-5", key: "CORE-5" }));
    });
    await expect(page.getByText("Live SSE synced ticket")).toBeVisible();

    // Switch to DES Kanban project (sprints_enabled=false) -> Sprint nav & scope selector hidden
    await page.route("**/api/v1/projects/DES/overview", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(DES_OVERVIEW) })
    );
    await page.route("**/api/v1/projects/DES/members", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify([]) })
    );
    await page.route("**/api/v1/projects/DES/tickets**", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: [], total_count: 0, total_estimate: 0, next_cursor: null }),
      })
    );

    await page.goto("/p/DES/board");
    await expect(page.getByRole("heading", { name: "DES Board" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Sprint Planning" })).toHaveCount(0);
    await expect(page.getByLabel("Sprint scope")).toHaveCount(0);
  });

  test("executes bulk mutation from Backlog and reports per-ticket partial failure clearly", async ({ page }) => {
    await mockAuthBootstrap(page);
    await page.route("**/api/v1/projects/CORE/overview", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(CORE_OVERVIEW) })
    );
    await page.route("**/api/v1/projects/CORE/members", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify([]) })
    );
    await page.route("**/api/v1/projects/CORE/saved-views", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [] }) })
    );
    await page.route("**/api/v1/projects/CORE/sprints**", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [makeSprint()], total: 1 }) })
    );

    const tickets = [
      makeTicket({ id: "t-1", key: "CORE-1", title: "Webhook retry queue", status_key: "IN_PROGRESS" }),
      makeTicket({ id: "t-3", key: "CORE-3", ticket_number: 3, title: "Fix duplicate invoice webhook", status_key: "IN_PROGRESS" }),
    ];

    await page.route("**/api/v1/projects/CORE/tickets/bulk", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          succeeded: [makeTicket({ id: "t-1", key: "CORE-1", title: "Webhook retry queue", status_key: "DONE" })],
          succeeded_keys: ["CORE-1"],
          failures: [
            {
              ticket_key: "CORE-3",
              code: "QA_APPROVAL_REQUIRED",
              reason: "QA_REVIEWER role required to transition CORE-3 to DONE.",
              status: 422,
            },
          ],
          total_requested: 2,
          succeeded_count: 1,
          failed_count: 1,
        }),
      })
    );

    await page.route("**/api/v1/projects/CORE/tickets?*", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: tickets, total_count: 2, total_estimate: 8, next_cursor: null }),
      })
    );

    await page.goto("/p/CORE/backlog");
    await expect(page.getByText("CORE-1")).toBeVisible();

    await page.getByLabel("Select CORE-1").check();
    await page.getByLabel("Select CORE-3").check();
    await expect(page.getByTestId("bulk-action-bar")).toContainText("2 tickets selected");

    await page.getByLabel("Bulk status").selectOption("DONE");
    await page.getByRole("button", { name: /Apply to 2 tickets/i }).click();

    const report = page.getByTestId("bulk-result-report");
    await expect(report).toContainText("Updated 1 of 2 tickets · 1 failed");
    await expect(report).toContainText("QA_REVIEWER role required");
  });

  test("enforces Slack channel isolation (CHANNEL_ALREADY_BOUND), masks tokens, toggles rules, and retries DLQ delivery", async ({ page }) => {
    await mockAuthBootstrap(page);
    await page.route("**/api/v1/projects/CORE/overview", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(CORE_OVERVIEW) })
    );

    const rawSecretToken = ["xoxb", "e2e", "synthetic", "9999997f2a"].join("-");
    let binding: Record<string, unknown> | null = null;
    let rules = [
      { id: "r-1", binding_id: "b-1", event_type: "ticket.blocked", enabled: true, delivery_mode: "REALTIME", filter_json: {}, coalesce_sec: 0 },
      { id: "r-2", binding_id: "b-1", event_type: "ticket.comment_added", enabled: false, delivery_mode: "REALTIME", filter_json: {}, coalesce_sec: 60 },
    ];
    let deliveries = [
      {
        id: "d-1",
        outbox_id: "o-dlq-1",
        project_id: "p-core",
        binding_id: "b-1",
        event_type: "ticket.blocked",
        outbox_status: "DLQ",
        attempt_number: 5,
        status: "DLQ",
        http_status: 429,
        latency_ms: 142,
        error_code: "RATE_LIMITED",
        error_message: "Retry-After exhausted",
        provider_message_ts: null,
        created_at: "2026-12-21T10:05:00Z",
      },
    ];

    await page.route("**/api/v1/projects/CORE/slack/bindings", async (route) => {
      if (route.request().method() === "POST") {
        const body = route.request().postDataJSON() as { slack_channel_id: string };
        if (body.slack_channel_id === "C07DES999") {
          await route.fulfill({
            status: 409,
            contentType: "application/json",
            body: JSON.stringify({
              title: "Slack channel already bound",
              status: 409,
              detail: "This Slack channel is already actively bound to another project.",
              error_code: "CHANNEL_ALREADY_BOUND",
            }),
          });
          return;
        }
        binding = {
          id: "b-1",
          project_id: "p-core",
          slack_channel_id: body.slack_channel_id,
          slack_channel_name: "proj-core-private",
          is_private: true,
          allow_public_channel: false,
          status: "ACTIVE",
          token_configured: true,
          token_fingerprint: "xoxb-...7f2a",
          quiet_hours_json: { enabled: false },
          digest_time_local: "09:15",
          last_verified_at: "2026-12-22T09:00:00Z",
          created_at: "2026-12-22T09:00:00Z",
          updated_at: "2026-12-22T09:00:00Z",
        };
        await route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify(binding) });
        return;
      }
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: binding ? [binding] : [] }),
      });
    });

    await page.route("**/api/v1/projects/CORE/slack/rules**", async (route) => {
      if (route.request().method() === "PUT") {
        const body = route.request().postDataJSON() as { rules: Array<{ event_type: string; enabled: boolean }> };
        rules = rules.map((r) => {
          const match = body.rules.find((u) => u.event_type === r.event_type);
          return match ? { ...r, enabled: match.enabled } : r;
        });
      }
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: rules }) });
    });

    await page.route("**/api/v1/projects/CORE/slack/test", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          channel_id: "C07CORE01",
          channel_name: "proj-core-private",
          is_private: true,
          is_member: true,
          verified_at: "2026-12-22T09:01:00Z",
          message_ts: "1734771000.000200",
        }),
      })
    );

    await page.route("**/api/v1/projects/CORE/slack/deliveries**", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: deliveries, total_count: deliveries.length }),
      })
    );

    await page.route("**/api/v1/projects/CORE/slack/outbox/o-dlq-1/retry", (route) => {
      deliveries = deliveries.map((d) => ({ ...d, outbox_status: "PENDING", status: "PENDING" }));
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          outbox_id: "o-dlq-1",
          status: "PENDING",
          attempts: 0,
          next_attempt_at: "2026-12-22T09:02:00Z",
        }),
      });
    });

    await page.goto("/p/CORE/settings/slack");
    await expect(page.getByRole("heading", { name: "Slack Integrations — CORE" })).toBeVisible();

    // 1. Cross-project duplicate channel binding surfaces CHANNEL_ALREADY_BOUND
    await page.getByLabel("Private Slack Channel ID").fill("C07DES999");
    await page.getByRole("button", { name: "Bind Slack Channel" }).click();
    await expect(page.getByRole("alert")).toContainText("CHANNEL_ALREADY_BOUND");

    // 2. Bind unique private channel with override token; verify token is masked and raw token never appears
    await page.getByLabel("Private Slack Channel ID").fill("C07CORE01");
    await page.getByLabel("Per-Project Bot Token Override (optional)").fill(rawSecretToken);
    await page.getByRole("button", { name: "Bind Slack Channel" }).click();

    await expect(page.getByText("#proj-core-private")).toBeVisible();
    await expect(page.getByText("xoxb-...7f2a")).toBeVisible();
    await expect(page.locator("body")).not.toContainText(rawSecretToken);

    // 3. Toggle curated event rule and test delivery
    await page.getByLabel("Enable ticket.comment_added").check();
    await page.getByRole("button", { name: "Save Event Rules" }).click();
    await expect(page.getByText(/Event notification rules saved/i)).toBeVisible();

    await page.getByRole("button", { name: /Test Delivery/i }).click();
    await expect(page.getByText(/Verified channel proj-core-private/i)).toBeVisible();

    // 4. Verify audit log renders latency & HTTP code, and Retry replays DLQ row
    await expect(page.getByText("429")).toBeVisible();
    await expect(page.getByText("142 ms")).toBeVisible();
    await page.getByRole("button", { name: /Retry delivery ticket\.blocked/i }).click();
    await expect(page.getByText(/Queued outbox item o-dlq-1/i)).toBeVisible();
  });
});
