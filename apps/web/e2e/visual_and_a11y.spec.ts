import AxeBuilder from "@axe-core/playwright";
import { expect, Page, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const REPO_ROOT = path.resolve(process.cwd(), "..", "..");
const GATE_DIR = path.join(REPO_ROOT, "artifacts", "gates", "HG-004");
const SHOTS_DIR = path.join(GATE_DIR, "screenshots");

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

const SAMPLE_TICKET = {
  id: "t-1",
  org_id: "org-1",
  project_id: "p-core",
  project_key: "CORE",
  ticket_number: 1,
  key: "CORE-1",
  type: "STORY",
  title: "Stabilize billing webhook retries",
  description_md: "Ensure exponential backoff on 5xx responses.",
  status_key: "BLOCKED",
  priority: "URGENT",
  assignee_id: "u-admin",
  reporter_id: "u-admin",
  epic_id: null,
  parent_ticket_id: null,
  sprint_id: "sp-14",
  story_points: 5,
  rollover_count: 1,
  due_date: "2026-12-25",
  rank: "0|hzzzzz:",
  blocker_reason: "Waiting for staging webhook secret",
  resolution: null,
  started_at: "2026-12-18T08:00:00Z",
  completed_at: null,
  blocked_since: "2026-12-19T08:00:00Z",
  blocked_duration_sec: 86400,
  version: 2,
  created_at: "2026-12-17T08:00:00Z",
  updated_at: "2026-12-20T08:00:00Z",
  labels: [{ id: "l-1", project_id: "p-core", name: "payments", color_token: "amber" }],
  subtask_summary: { total: 2, completed: 1, in_progress: 1, blocked: 0, percent_complete: 50 },
  watcher_count: 2,
  is_watching: true,
};

async function installMockApi(page: Page, authed: boolean) {
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    const json = (body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

    if (p === "/api/v1/setup/status") return json({ initialized: true, app_name: "AegisPM" });
    if (!authed && p === "/api/v1/auth/me") return json({ detail: "Not authenticated" }, 401);
    if (p === "/api/v1/auth/me") return json(ADMIN_USER);
    if (p === "/api/v1/auth/csrf") return json({ csrf_token: "csrf-a11y" });
    if (p === "/api/v1/projects" || p === "/api/v1/admin/projects") return json(PROJECTS);
    if (p === "/api/v1/my-work") {
      return json({ urgent_or_blocked: [SAMPLE_TICKET], assigned_active: [SAMPLE_TICKET], watched: [] });
    }
    if (p === "/api/v1/notifications") {
      return json({
        items: [
          {
            id: "n-1",
            project_id: "p-core",
            project_key: "CORE",
            ticket_id: "t-1",
            ticket_key: "CORE-1",
            event_type: "ticket.blocked",
            title: "CORE-1 marked Blocked",
            body: "Waiting for staging webhook secret",
            read_at: null,
            created_at: "2026-12-22T05:00:00Z",
          },
        ],
        unread_count: 1,
        next_cursor: null,
      });
    }
    if (p === "/api/v1/search") {
      return json({
        items: [{ ...SAMPLE_TICKET, snippet: "Stabilize billing webhook retries" }],
        total_count: 1,
        facets: { projects: [{ key: "CORE", count: 1 }], statuses: [{ key: "BLOCKED", count: 1 }] },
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
            overdue_count: 1,
            active_sprint_name: "Sprint 14",
            active_sprint_progress_pct: 55,
            slack_status: "ACTIVE",
          },
        ],
        total_projects: 1,
        total_active_tickets: 12,
        total_blocked_tickets: 1,
        total_overdue_tickets: 1,
      });
    }
    if (p.endsWith("/overview")) {
      const isDes = p.includes("/DES/");
      return json({
        project: isDes ? PROJECTS[1] : PROJECTS[0],
        permissions: {
          can_read: true,
          can_update_settings: true,
          can_manage_labels: true,
          can_manage_members: true,
          can_archive: true,
          can_create_ticket: true,
          can_manage_sprints: !isDes,
          can_qa_approve: true,
        },
        statuses: [
          { status_key: "TODO", display_name: "To Do", category: "TODO", position: 1, wip_limit: null },
          { status_key: "IN_PROGRESS", display_name: "In Progress", category: "IN_PROGRESS", position: 2, wip_limit: 3 },
          { status_key: "BLOCKED", display_name: "Blocked", category: "BLOCKED", position: 3, wip_limit: null },
          { status_key: "DONE", display_name: "Done", category: "DONE", position: 4, wip_limit: null },
        ],
        member_count: 4,
        labels: [{ id: "l-1", project_id: "p-core", name: "payments", color_token: "amber" }],
        my_role: "PROJECT_ADMIN",
      });
    }
    if (p.endsWith("/tickets")) return json({ items: [SAMPLE_TICKET], next_cursor: null, total_count: 1, total_estimate: 5 });
    if (p === "/api/v1/tickets/CORE-1") return json({ ...SAMPLE_TICKET, subtasks: [] });
    if (p === "/api/v1/tickets/CORE-1/transitions") {
      return json({
        current_status: "BLOCKED",
        transitions: [
          {
            to_status: "IN_PROGRESS",
            display_name: "In Progress",
            requires_blocker_reason: false,
            requires_resolution: false,
            requires_qa_role: false,
          },
        ],
      });
    }
    if (p === "/api/v1/tickets/CORE-1/watchers") {
      return json({
        ticket_key: "CORE-1",
        is_watching: true,
        watcher_count: 1,
        items: [
          {
            user_id: "u-admin",
            display_name: "System Admin",
            email: "admin@office.local",
            created_at: "2026-12-17T08:00:00Z",
          },
        ],
      });
    }
    if (p === "/api/v1/tickets/CORE-1/links") return json({ items: [] });
    if (p === "/api/v1/tickets/CORE-1/comments") return json({ items: [] });
    if (p === "/api/v1/tickets/CORE-1/attachments") return json({ items: [], total_size_bytes: 0 });
    if (p === "/api/v1/tickets/CORE-1/activity") return json({ items: [] });
    if (p.endsWith("/members")) {
      return json([{ user_id: "u-admin", email: "admin@office.local", display_name: "System Admin", role: "PROJECT_ADMIN", status: "ACTIVE" }]);
    }
    if (p.endsWith("/saved-views")) return json({ items: [] });
    if (p.endsWith("/sprints")) {
      return json({
        items: [
          {
            id: "sp-14",
            project_id: "p-core",
            name: "Sprint 14 — Billing",
            goal: "Stabilize billing webhooks",
            status: "ACTIVE",
            start_date: "2026-12-10",
            end_date: "2026-12-24",
            capacity_points: 20,
            committed_points: 18,
            version: 1,
            metrics: { total_tickets: 6, completed_tickets: 3, total_points: 18, completed_points: 9 },
          },
        ],
      });
    }
    if (p.endsWith("/reports/burndown")) {
      return json({
        project_key: "CORE",
        sprint_id: "sp-14",
        sprint_name: "Sprint 14 — Billing",
        sprint_status: "ACTIVE",
        start_date: "2026-12-10",
        end_date: "2026-12-24",
        committed_points: 18,
        points: [
          { point_date: "2026-12-10", ideal_points: 18, remaining_points: 18, completed_points: 0, total_points: 18, remaining_tickets: 6, total_tickets: 6, scope_added_points: 0, scope_removed_points: 0 },
          { point_date: "2026-12-16", ideal_points: 10.3, remaining_points: 9, completed_points: 9, total_points: 18, remaining_tickets: 3, total_tickets: 6, scope_added_points: 0, scope_removed_points: 0 },
        ],
        scope_markers: [],
      });
    }
    if (p.endsWith("/reports/velocity")) {
      return json({
        project_key: "CORE",
        sprints: [
          { sprint_id: "sp-12", sprint_name: "Sprint 12", snapshot_date: "2026-11-26", committed_points: 26, completed_points: 24, scope_added_points: 0, scope_removed_points: 0, rollover_count: 1 },
          { sprint_id: "sp-13", sprint_name: "Sprint 13", snapshot_date: "2026-12-10", committed_points: 30, completed_points: 28, scope_added_points: 2, scope_removed_points: 0, rollover_count: 1 },
        ],
        average_committed_points: 28,
        average_completed_points: 26,
        completion_rate_pct: 92.9,
      });
    }
    if (p.endsWith("/reports/cycle-time")) {
      return json({ project_key: "CORE", window_days: 30, aging_threshold_days: 3, sample_size: 8, median_days: 2.2, p85_days: 4.5, status_buckets: [], stuck_tickets: [] });
    }
    if (p.endsWith("/reports/workload")) {
      return json({
        project_key: "CORE",
        overload_ticket_threshold: 5,
        overload_points_threshold: 13,
        members: [{ user_id: "u-admin", display_name: "System Admin", email: "admin@office.local", role: "PROJECT_ADMIN", active_tickets: 3, in_progress_tickets: 2, blocked_tickets: 1, story_points: 10, overloaded: false }],
      });
    }
    if (p.endsWith("/slack/binding")) return json({ binding: null, rules: [], slack_mode: "fake", catalogue: [] });
    if (p.endsWith("/slack/deliveries")) return json({ items: [] });
    if (p === "/api/v1/admin/users") return json([ADMIN_USER]);
    if (p === "/api/v1/admin/audit-events") return json({ items: [], next_cursor: null });
    if (p === "/api/v1/admin/diagnostics") {
      return json({
        app_version: "0.4.0-m4",
        git_sha: "m4",
        uptime_seconds: 600,
        db_status: "ok",
        db_latency_ms: 1.8,
        schema_revision: "0005_m4_reports_imp_diag",
        worker: { status: "healthy", last_heartbeat_at: "2026-12-22T06:40:00Z", age_seconds: 3.0, details: {} },
        slack: { mode: "fake", bot_token_configured: false, app_token_configured: false, active_bindings: 1, degraded_bindings_count: 0 },
        outbox: { pending: 0, retrying: 0, dlq: 0, config_error: 0, sent_last_24h: 12 },
        degraded_bindings: [],
        storage: { path: "/var/lib/aegispm/blobs", total_bytes: 100000000000, used_bytes: 25000000000, free_bytes: 75000000000, used_pct: 25, status: "ok" },
        last_backup: null,
        last_restore_verify: null,
        backup_stale: false,
        recent_errors: [],
      });
    }
    if (p === "/api/v1/auth/tokens") return json([]);
    if (p === "/api/v1/auth/sessions") return json([]);
    return json({});
  });
}

const SCREENS: Array<{ id: string; title: string; route: string; authed: boolean }> = [
  { id: "01-login", title: "Login", route: "/login", authed: false },
  { id: "02-my-work", title: "My Work", route: "/my-work", authed: true },
  { id: "03-inbox", title: "Notifications Inbox", route: "/inbox", authed: true },
  { id: "04-search", title: "Global Search", route: "/search", authed: true },
  { id: "05-portfolio", title: "Portfolio Overview", route: "/portfolio", authed: true },
  { id: "06-overview", title: "Project Overview (CORE)", route: "/p/CORE/overview", authed: true },
  { id: "07-board", title: "Board (CORE)", route: "/p/CORE/board", authed: true },
  { id: "08-backlog", title: "Backlog (CORE)", route: "/p/CORE/backlog", authed: true },
  { id: "09-sprints", title: "Sprint Planning (CORE)", route: "/p/CORE/sprints", authed: true },
  { id: "10-ticket", title: "Ticket Detail (CORE-1)", route: "/p/CORE/tickets/CORE-1", authed: true },
  { id: "11-reports", title: "Reports & Analytics (CORE)", route: "/p/CORE/reports", authed: true },
  { id: "12-settings-general", title: "Project Settings — General", route: "/p/CORE/settings/general", authed: true },
  { id: "13-settings-members", title: "Project Settings — Members", route: "/p/CORE/settings/members", authed: true },
  { id: "14-settings-slack", title: "Project Settings — Slack", route: "/p/CORE/settings/slack", authed: true },
  { id: "15-settings-import", title: "Project Settings — Import", route: "/p/CORE/settings/import", authed: true },
  { id: "16-admin-diagnostics", title: "Admin Diagnostics", route: "/admin/diagnostics", authed: true },
];

test("16-screen Light/Dark visual capture and WCAG 2.2 AA axe-core audit (HG-004, NFR-011)", async ({
  browser,
}) => {
  test.setTimeout(120_000);
  fs.mkdirSync(SHOTS_DIR, { recursive: true });

  const axeSummary: Array<{
    screen: string;
    theme: string;
    violations: Array<{ id: string; impact: string | null | undefined; description: string; nodes: number }>;
  }> = [];

  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  for (const screen of SCREENS) {
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await installMockApi(page, screen.authed);

    for (const theme of ["light", "dark"] as const) {
      await page.addInitScript((t) => {
        window.localStorage.setItem("aegispm-theme", t);
      }, theme);
      await page.goto(screen.route, { waitUntil: "networkidle" });
      await page.evaluate((t) => {
        document.documentElement.setAttribute("data-theme", t);
      }, theme);
      await page.waitForTimeout(150);

      await page.screenshot({
        path: path.join(SHOTS_DIR, `${screen.id}-${theme}.png`),
        fullPage: false,
      });

      const axeResults = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
        .analyze();

      const blocking = axeResults.violations.filter(
        (v) => v.impact === "critical" || v.impact === "serious",
      );
      axeSummary.push({
        screen: screen.id,
        theme,
        violations: blocking.map((v) => ({
          id: v.id,
          impact: v.impact,
          description: v.description,
          nodes: v.nodes.length,
          samples: v.nodes.slice(0, 3).map((n) => ({ html: n.html, summary: n.failureSummary })),
        })),
      });
    }
  }

  await context.close();

  fs.writeFileSync(
    path.join(GATE_DIR, "axe-report.json"),
    JSON.stringify({ generated_at: new Date().toISOString(), screens_checked: SCREENS.length * 2, results: axeSummary }, null, 2),
  );

  const galleryCards = SCREENS.map(
    (s) => `
    <section class="card">
      <h2>${s.id} — ${s.title} <code>${s.route}</code></h2>
      <div class="pair">
        <figure><figcaption>Light (1440×900)</figcaption><img src="screenshots/${s.id}-light.png" alt="${s.title} light" /></figure>
        <figure><figcaption>Dark (1440×900)</figcaption><img src="screenshots/${s.id}-dark.png" alt="${s.title} dark" /></figure>
      </div>
    </section>`,
  ).join("\n");

  const galleryHtml = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>AegisPM HG-004 Visual Polish Gallery</title>
<style>
  body { font-family: Inter, system-ui, sans-serif; background: #0E1116; color: #F1F5F9; margin: 24px; }
  h1 { font-size: 20px; margin-bottom: 4px; }
  p.meta { color: #94A3B8; font-size: 13px; margin-bottom: 24px; }
  .card { background: #151A22; border: 1px solid #263041; border-radius: 6px; padding: 16px; margin-bottom: 20px; }
  .card h2 { font-size: 15px; margin: 0 0 12px; }
  .card code { color: #94A3B8; font-size: 12px; margin-left: 8px; }
  .pair { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  figure { margin: 0; }
  figcaption { font-size: 12px; color: #94A3B8; margin-bottom: 6px; }
  img { width: 100%; border: 1px solid #37455C; border-radius: 4px; }
</style></head>
<body>
  <h1>AegisPM — Gate HG-004 Visual &amp; Accessibility Sign-Off Gallery</h1>
  <p class="meta">16 screens × Light &amp; Dark themes (1440×900) · Automated WCAG 2.2 AA axe-core audit</p>
  ${galleryCards}
</body></html>`;
  fs.writeFileSync(path.join(GATE_DIR, "gallery.html"), galleryHtml);

  const totalBlocking = axeSummary.reduce((acc, r) => acc + r.violations.length, 0);
  expect(
    totalBlocking,
    `Blocking WCAG 2.2 AA violations found: ${JSON.stringify(axeSummary.filter((r) => r.violations.length > 0), null, 2)}`,
  ).toBe(0);
});
