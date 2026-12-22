import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createAppQueryClient } from "../../shared/queryKeys";
import { ProjectSlackSettingsPage } from "./ProjectSlackSettingsPage";
import type {
  NotificationRuleRead,
  SlackBindingRead,
  SlackDeliveryRead,
  SlackProjectOverview,
} from "./slackTypes";

const OVERVIEW: SlackProjectOverview = {
  project: {
    id: "p-core",
    key: "CORE",
    name: "Internal Billing Platform",
    status: "ACTIVE",
    sprints_enabled: true,
  },
  permissions: { can_read: true, can_update_settings: true },
  my_role: "PROJECT_ADMIN",
};

const BINDING: SlackBindingRead = {
  id: "b-1",
  project_id: "p-core",
  slack_channel_id: "C07CORE01",
  slack_channel_name: "proj-core-private",
  is_private: true,
  allow_public_channel: false,
  status: "ACTIVE",
  token_configured: true,
  token_fingerprint: "xoxb-...7f2a",
  quiet_hours_json: { enabled: true, start: "22:00", end: "08:00", timezone: "Asia/Kathmandu", urgent_bypass: true },
  digest_time_local: "09:15",
  last_verified_at: "2026-12-21T10:00:00Z",
  created_at: "2026-12-20T10:00:00Z",
  updated_at: "2026-12-21T10:00:00Z",
};

const RULES: NotificationRuleRead[] = [
  {
    id: "r-1",
    binding_id: "b-1",
    event_type: "ticket.blocked",
    enabled: true,
    delivery_mode: "REALTIME",
    filter_json: {},
    coalesce_sec: 0,
  },
  {
    id: "r-2",
    binding_id: "b-1",
    event_type: "ticket.comment_added",
    enabled: false,
    delivery_mode: "REALTIME",
    filter_json: {},
    coalesce_sec: 60,
  },
];

const DELIVERIES: SlackDeliveryRead[] = [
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
  {
    id: "d-2",
    outbox_id: "o-sent-2",
    project_id: "p-core",
    binding_id: "b-1",
    event_type: "sprint.started",
    outbox_status: "SENT",
    attempt_number: 1,
    status: "SENT",
    http_status: 200,
    latency_ms: 48,
    error_code: null,
    error_message: null,
    provider_message_ts: "1734770000.000100",
    created_at: "2026-12-21T09:50:00Z",
  },
];

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderPage() {
  const qc = createAppQueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <ProjectSlackSettingsPage projectKey="CORE" onNavigate={vi.fn()} />
    </QueryClientProvider>
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("ProjectSlackSettingsPage", () => {
  it("renders masked token fingerprint, toggles curated event rule, tests delivery, and retries DLQ row", async () => {
    let rulesState = [...RULES];
    let deliveriesState = [...DELIVERIES];
    const retryCalls: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof Request ? input.url : String(input);
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/projects/CORE/overview")) {
        return jsonResponse(OVERVIEW);
      }
      if (url.endsWith("/api/v1/projects/CORE/slack/bindings") && method === "GET") {
        return jsonResponse({ items: [BINDING] });
      }
      if (url.includes("/api/v1/projects/CORE/slack/rules") && method === "GET") {
        return jsonResponse({ items: rulesState });
      }
      if (url.endsWith("/api/v1/projects/CORE/slack/rules") && method === "PUT") {
        const parsed = JSON.parse(String(init?.body)) as { rules: NotificationRuleRead[] };
        rulesState = rulesState.map((r) => {
          const updated = parsed.rules.find((u) => u.event_type === r.event_type);
          return updated ? { ...r, enabled: updated.enabled, delivery_mode: updated.delivery_mode } : r;
        });
        return jsonResponse({ items: rulesState });
      }
      if (url.endsWith("/api/v1/projects/CORE/slack/test") && method === "POST") {
        return jsonResponse({
          ok: true,
          channel_id: "C07CORE01",
          channel_name: "proj-core-private",
          is_private: true,
          is_member: true,
          verified_at: "2026-12-21T10:15:00Z",
          message_ts: "1734771000.000200",
        });
      }
      if (url.includes("/api/v1/projects/CORE/slack/deliveries")) {
        return jsonResponse({ items: deliveriesState, total_count: deliveriesState.length });
      }
      if (url.endsWith("/api/v1/projects/CORE/slack/outbox/o-dlq-1/retry") && method === "POST") {
        retryCalls.push("o-dlq-1");
        deliveriesState = deliveriesState.map((d) =>
          d.outbox_id === "o-dlq-1" ? { ...d, outbox_status: "PENDING", status: "PENDING" } : d
        );
        return jsonResponse({
          outbox_id: "o-dlq-1",
          status: "PENDING",
          attempts: 0,
          next_attempt_at: "2026-12-21T10:16:00Z",
        });
      }
      return jsonResponse({ detail: `Unhandled ${method} ${url}` }, 404);
    });

    renderPage();

    // Masked fingerprint shown; never a raw token
    expect(await screen.findByText("xoxb-...7f2a")).toBeInTheDocument();
    expect(screen.getByText("#proj-core-private")).toBeInTheDocument();

    // Toggle curated rule and save
    const commentCheckbox = await screen.findByLabelText("Enable ticket.comment_added");
    fireEvent.click(commentCheckbox);
    fireEvent.click(screen.getByRole("button", { name: "Save Event Rules" }));
    expect(await screen.findByText(/Event notification rules saved/i)).toBeInTheDocument();

    // Test delivery
    fireEvent.click(screen.getByRole("button", { name: /Test Delivery/i }));
    expect(await screen.findByText(/Verified channel proj-core-private/i)).toBeInTheDocument();

    // Delivery audit log latency/HTTP code and Retry DLQ item
    expect(screen.getByText("429")).toBeInTheDocument();
    expect(screen.getByText("142 ms")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Retry delivery ticket\.blocked/i }));

    await waitFor(() => {
      expect(retryCalls).toEqual(["o-dlq-1"]);
    });
    expect(await screen.findByText(/Queued outbox item o-dlq-1/i)).toBeInTheDocument();
  });

  it("surfaces CHANNEL_ALREADY_BOUND when binding a channel assigned to another project", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof Request ? input.url : String(input);
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/projects/CORE/overview")) {
        return jsonResponse(OVERVIEW);
      }
      if (url.endsWith("/api/v1/projects/CORE/slack/bindings") && method === "GET") {
        return jsonResponse({ items: [] });
      }
      if (url.includes("/api/v1/projects/CORE/slack/deliveries")) {
        return jsonResponse({ items: [], total_count: 0 });
      }
      if (url.endsWith("/api/v1/projects/CORE/slack/bindings") && method === "POST") {
        return jsonResponse(
          {
            title: "Slack channel already bound",
            status: 409,
            detail: "This Slack channel is already actively bound to another project.",
            error_code: "CHANNEL_ALREADY_BOUND",
          },
          409
        );
      }
      return jsonResponse({}, 404);
    });

    renderPage();

    const channelInput = await screen.findByLabelText("Private Slack Channel ID");
    fireEvent.change(channelInput, { target: { value: "C07OTHER99" } });
    fireEvent.click(screen.getByRole("button", { name: "Bind Slack Channel" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("CHANNEL_ALREADY_BOUND");
    expect(alert).toHaveTextContent(/already actively bound to another project/i);
  });
});
