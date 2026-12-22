import { expect, Page, test } from "@playwright/test";

const ADMIN_USER = {
  id: "u-admin",
  email: "admin@office.local",
  display_name: "System Admin",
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

async function mockM4Routes(page: Page) {
  await page.route("**/api/v1/**", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const p = url.pathname;
    const json = (body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

    if (p === "/api/v1/setup/status") return json({ initialized: true, app_name: "AegisPM" });
    if (p === "/api/v1/auth/me") return json(ADMIN_USER);
    if (p === "/api/v1/auth/csrf") return json({ csrf_token: "csrf-m4" });
    if (p === "/api/v1/projects") return json(PROJECTS);

    if (p === "/api/v1/projects/CORE/overview") {
      return json({
        project: PROJECTS[0],
        permissions: { can_read: true, can_create_ticket: true, can_manage_sprints: true },
        statuses: [],
        member_count: 5,
        labels: [],
        my_role: "PROJECT_ADMIN",
      });
    }
    if (p === "/api/v1/projects/DES/overview") {
      return json({
        project: PROJECTS[1],
        permissions: { can_read: true, can_create_ticket: true, can_manage_sprints: false },
        statuses: [],
        member_count: 3,
        labels: [],
        my_role: "PROJECT_ADMIN",
      });
    }
    if (p === "/api/v1/projects/CORE/sprints") {
      return json({
        items: [{ id: "sp-14", name: "Sprint 14 — Billing", status: "ACTIVE" }],
      });
    }
    if (p === "/api/v1/projects/CORE/reports/burndown") {
      return json({
        project_key: "CORE",
        sprint_id: "sp-14",
        sprint_name: "Sprint 14 — Billing",
        sprint_status: "ACTIVE",
        start_date: "2026-12-10",
        end_date: "2026-12-24",
        committed_points: 20,
        points: [
          {
            point_date: "2026-12-10",
            ideal_points: 20,
            remaining_points: 20,
            completed_points: 0,
            total_points: 20,
            remaining_tickets: 6,
            total_tickets: 6,
            scope_added_points: 0,
            scope_removed_points: 0,
          },
          {
            point_date: "2026-12-15",
            ideal_points: 12.8,
            remaining_points: 11,
            completed_points: 9,
            total_points: 20,
            remaining_tickets: 3,
            total_tickets: 6,
            scope_added_points: 2,
            scope_removed_points: 0,
          },
        ],
        scope_markers: [
          { event_date: "2026-12-15", change_type: "ADDED", ticket_key: "CORE-9", story_points: 2 },
        ],
      });
    }
    if (p === "/api/v1/projects/CORE/reports/velocity") {
      return json({
        project_key: "CORE",
        sprints: [
          {
            sprint_id: "sp-12",
            sprint_name: "Sprint 12",
            snapshot_date: "2026-11-26",
            committed_points: 28,
            completed_points: 26,
            scope_added_points: 2,
            scope_removed_points: 0,
            rollover_count: 1,
          },
          {
            sprint_id: "sp-13",
            sprint_name: "Sprint 13",
            snapshot_date: "2026-12-10",
            committed_points: 30,
            completed_points: 29,
            scope_added_points: 0,
            scope_removed_points: 1,
            rollover_count: 0,
          },
        ],
        average_committed_points: 29,
        average_completed_points: 27.5,
        completion_rate_pct: 94.8,
      });
    }
    if (p.endsWith("/reports/cycle-time")) {
      const key = p.includes("/DES/") ? "DES" : "CORE";
      return json({
        project_key: key,
        window_days: 30,
        aging_threshold_days: 3,
        sample_size: 8,
        median_days: 2.4,
        p85_days: 4.9,
        status_buckets: [{ status_key: "IN_PROGRESS", ticket_count: 3, avg_days: 2.1, max_days: 4.5 }],
        stuck_tickets: [
          {
            ticket_id: "t-age-1",
            key: `${key}-3`,
            title: "Blocked waiting for staging creds",
            status_key: "BLOCKED",
            priority: "URGENT",
            assignee_name: "Arjun Dev",
            days_in_status: 5.2,
            is_blocked: true,
          },
        ],
      });
    }
    if (p.endsWith("/reports/workload")) {
      const key = p.includes("/DES/") ? "DES" : "CORE";
      return json({
        project_key: key,
        overload_ticket_threshold: 5,
        overload_points_threshold: 13,
        members: [
          {
            user_id: "u-arjun",
            display_name: "Arjun Dev",
            email: "dev.arjun@office.local",
            role: "CONTRIBUTOR",
            active_tickets: 6,
            in_progress_tickets: 3,
            blocked_tickets: 1,
            story_points: 18,
            overloaded: true,
          },
        ],
      });
    }
    if (p === "/api/v1/portfolio") {
      return json({
        projects: [
          {
            project_id: "p-core",
            project_key: "CORE",
            project_name: "Internal Billing Platform",
            template_type: "SOFTWARE_SCRUM",
            sprints_enabled: true,
            total_active_tickets: 12,
            todo_count: 4,
            in_progress_count: 5,
            blocked_count: 1,
            in_review_count: 2,
            done_count: 18,
            overdue_count: 2,
            active_sprint_name: "Sprint 14 — Billing",
            active_sprint_progress_pct: 55.0,
            slack_status: "ACTIVE",
          },
          {
            project_id: "p-des",
            project_key: "DES",
            project_name: "Q1 Brand & Portal Refresh",
            template_type: "DESIGN_REVIEW",
            sprints_enabled: false,
            total_active_tickets: 6,
            todo_count: 2,
            in_progress_count: 3,
            blocked_count: 0,
            in_review_count: 1,
            done_count: 9,
            overdue_count: 0,
            active_sprint_name: null,
            active_sprint_progress_pct: null,
            slack_status: "DEGRADED",
          },
        ],
        total_projects: 2,
        total_active_tickets: 18,
        total_blocked_tickets: 1,
        total_overdue_tickets: 2,
      });
    }
    if (p === "/api/v1/projects/CORE/imports/dry-run" && req.method() === "POST") {
      const body = req.postDataJSON() as { content: string };
      if (body.content.includes("BAD_STATUS")) {
        return json({
          project_key: "CORE",
          format: "jira-csv",
          total_rows: 1,
          valid_count: 0,
          duplicate_count: 0,
          error_count: 1,
          unmapped_assignees: ["ghost@office.local"],
          errors: [
            { row_number: 2, field: "status", message: "Unmapped status 'BAD_STATUS'", external_ref: "J-1" },
          ],
          preview: [
            {
              row_number: 2,
              external_ref: "J-1",
              title: "Broken row",
              type: "TASK",
              status_key: "TODO",
              priority: "HIGH",
              assignee_email: null,
              story_points: 3,
              due_date: null,
              action: "ERROR",
            },
          ],
        });
      }
      return json({
        project_key: "CORE",
        format: "jira-csv",
        total_rows: 2,
        valid_count: 1,
        duplicate_count: 1,
        error_count: 0,
        unmapped_assignees: [],
        errors: [],
        preview: [
          {
            row_number: 2,
            external_ref: "J-10",
            title: "Imported story",
            type: "STORY",
            status_key: "TODO",
            priority: "HIGH",
            assignee_email: "dev.arjun@office.local",
            story_points: 5,
            due_date: "2026-12-30",
            action: "CREATE",
          },
          {
            row_number: 3,
            external_ref: "J-11",
            title: "Existing duplicate",
            type: "TASK",
            status_key: "TODO",
            priority: "MEDIUM",
            assignee_email: null,
            story_points: 2,
            due_date: null,
            action: "SKIP_DUPLICATE",
          },
        ],
      });
    }
    if (p === "/api/v1/projects/CORE/imports/execute" && req.method() === "POST") {
      return json(
        {
          project_key: "CORE",
          format: "jira-csv",
          created_count: 1,
          skipped_duplicate_count: 1,
          error_count: 0,
          created_keys: ["CORE-99"],
          errors: [],
          slack_suppressed: true,
        },
        201,
      );
    }
    if (p === "/api/v1/admin/diagnostics") {
      return json({
        app_version: "0.4.0-m4",
        git_sha: "abc1234",
        uptime_seconds: 1840,
        db_status: "ok",
        db_latency_ms: 2.3,
        schema_revision: "0005_m4_reports_imp_diag",
        worker: { status: "healthy", last_heartbeat_at: "2026-12-22T06:40:00Z", age_seconds: 4.1, details: {} },
        slack: {
          mode: "fake",
          bot_token_configured: false,
          app_token_configured: false,
          active_bindings: 2,
          degraded_bindings_count: 1,
        },
        outbox: { pending: 0, retrying: 0, dlq: 1, config_error: 0, sent_last_24h: 19 },
        degraded_bindings: [
          {
            project_id: "p-des",
            project_key: "DES",
            project_name: "Q1 Brand & Portal Refresh",
            slack_channel_id: "C_DES_01",
            slack_channel_name: "proj-des-private",
            status: "DEGRADED",
            last_error: "not_in_channel",
          },
        ],
        storage: {
          path: "/var/lib/aegispm/blobs",
          total_bytes: 107374182400,
          used_bytes: 32212254720,
          free_bytes: 75161927680,
          used_pct: 30.0,
          status: "ok",
        },
        last_backup: {
          id: "b-1",
          run_type: "BACKUP",
          status: "SUCCESS",
          label: "nightly",
          artifact_path: "/var/backups/aegispm/nightly.tar.gz.age",
          size_bytes: 40960,
          started_at: "2026-12-22T02:00:00Z",
          completed_at: "2026-12-22T02:00:12Z",
          details_json: {},
        },
        last_restore_verify: {
          id: "r-1",
          run_type: "RESTORE_VERIFY",
          status: "SUCCESS",
          label: "ephemeral-drill",
          artifact_path: "/var/backups/aegispm/nightly.tar.gz.age",
          size_bytes: null,
          started_at: "2026-12-22T03:30:00Z",
          completed_at: "2026-12-22T03:30:18Z",
          details_json: {},
        },
        backup_stale: false,
        recent_errors: [
          {
            id: "e-1",
            fingerprint: "fp1",
            route: "/api/v1/test",
            error_type: "TimeoutError",
            message_redacted: "Upstream timeout token=[REDACTED_SLACK_TOKEN]",
            occurrences: 2,
            last_request_id: "req_123",
            first_seen_at: "2026-12-22T05:00:00Z",
            last_seen_at: "2026-12-22T06:10:00Z",
          },
        ],
      });
    }

    return json({ items: [], total_count: 0, total_estimate: 0 });
  });
}

test("M4 Reports (Scrum vs Kanban chrome), Portfolio, Importer, Diagnostics & ? Help modal", async ({ page }) => {
  await mockM4Routes(page);

  // 1. CORE Reports: Burndown, Velocity, Cycle-Time, Workload + Overloaded badge
  await page.goto("/p/CORE/reports");
  await expect(page.getByRole("heading", { name: "CORE Reports & Analytics" })).toBeVisible();
  await expect(page.getByText("Sprint Burndown — Sprint 14 — Billing")).toBeVisible();
  await expect(page.getByText("Sprint Velocity (Last 2 Sprints)")).toBeVisible();
  await expect(page.getByText("Blocked waiting for staging creds")).toBeVisible();
  await expect(page.getByText("Overloaded")).toBeVisible();
  await expect(page.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
    "href",
    /\/api\/v1\/projects\/CORE\/reports\/export\?/,
  );

  // 2. DES Reports (Kanban mode: sprints_enabled=false) hides Burndown & Velocity
  await page.goto("/p/DES/reports");
  await expect(page.getByRole("heading", { name: "DES Reports & Analytics" })).toBeVisible();
  await expect(page.getByText("Sprint Burndown")).toHaveCount(0);
  await expect(page.getByText("Sprint Velocity")).toHaveCount(0);
  await expect(page.getByText("Team Workload Distribution")).toBeVisible();

  // 3. Portfolio Dashboard
  await page.goto("/portfolio");
  await expect(page.getByRole("heading", { name: "Portfolio Overview" })).toBeVisible();
  await expect(page.getByRole("main").getByText("Internal Billing Platform")).toBeVisible();
  await expect(page.getByText("Continuous flow")).toBeVisible();

  // 4. Project Importer (dry-run error blocks execute -> valid dry-run enables execute)
  await page.goto("/p/CORE/settings/import");
  await page.getByLabel("Import Payload (CSV or JSON)").fill("Issue key,Summary,Status\nJ-1,Broken,BAD_STATUS\n");
  await page.getByRole("button", { name: "Dry-Run Preview" }).click();
  await expect(page.getByText("Unmapped status 'BAD_STATUS'")).toBeVisible();
  await expect(page.getByRole("button", { name: "Execute Import" })).toBeDisabled();

  await page.getByLabel("Import Payload (CSV or JSON)").fill("Issue key,Summary,Status\nJ-10,Imported story,To Do\n");
  await page.getByRole("button", { name: "Dry-Run Preview" }).click();
  await expect(page.getByRole("button", { name: "Execute Import" })).toBeEnabled();
  await page.getByRole("button", { name: "Execute Import" }).click();
  await expect(page.getByText(/Slack notifications suppressed/)).toBeVisible();
  await expect(page.getByRole("button", { name: "CORE-99" })).toBeVisible();

  // 5. Admin Diagnostics
  await page.goto("/admin/diagnostics");
  await expect(page.getByRole("heading", { name: "System Diagnostics" })).toBeVisible();
  await expect(page.getByText("HEALTHY")).toBeVisible();
  await expect(page.getByText("Rev: 0005_m4_reports_imp_diag")).toBeVisible();
  await expect(page.getByText("not_in_channel")).toBeVisible();
  await expect(page.getByText("[REDACTED_SLACK_TOKEN]")).toBeVisible();

  // 6. Keyboard shortcut '?' opens Help modal and Escape closes it
  await page.keyboard.press("Shift+?");
  await expect(page.getByRole("dialog", { name: /Keyboard Shortcuts/ })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog", { name: /Keyboard Shortcuts/ })).toHaveCount(0);
});
