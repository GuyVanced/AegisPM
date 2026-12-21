import { QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createAppQueryClient } from "../../shared/queryKeys";
import { InboxPage, NotificationListResponse } from "./InboxPage";

class FakeEventSource {
  static instances: FakeEventSource[] = [];
  url: string;
  listeners: Record<string, Array<(event: Event) => void>> = {};
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  closed = false;

  constructor(url: string) {
    this.url = url;
    FakeEventSource.instances.push(this);
  }

  addEventListener(type: string, listener: (event: Event) => void) {
    this.listeners[type] = [...(this.listeners[type] ?? []), listener];
  }

  removeEventListener(type: string, listener: (event: Event) => void) {
    this.listeners[type] = (this.listeners[type] ?? []).filter((fn) => fn !== listener);
  }

  emit(type: string) {
    for (const fn of this.listeners[type] ?? []) {
      fn(new Event(type));
    }
  }

  close() {
    this.closed = true;
  }
}

const NOTIFICATIONS: NotificationListResponse = {
  items: [
    {
      id: "n-1",
      user_id: "u-arjun",
      project_id: "p-core",
      project_key: "CORE",
      ticket_id: "t-3",
      ticket_key: "CORE-3",
      event_type: "comment.mention",
      title: "Mentioned on CORE-3",
      body: "@dev.arjun please verify webhook retry headers.",
      read_at: null,
      created_at: "2026-12-20T09:15:00Z",
    },
    {
      id: "n-2",
      user_id: "u-arjun",
      project_id: "p-core",
      project_key: "CORE",
      ticket_id: "t-1",
      ticket_key: "CORE-1",
      event_type: "ticket.assigned",
      title: "Assigned to CORE-1",
      body: "You were assigned to Implement webhook retry queue.",
      read_at: null,
      created_at: "2026-12-20T08:15:00Z",
    },
  ],
  unread_count: 2,
  total_count: 2,
  next_cursor: null,
};

const originalEventSource = globalThis.EventSource;

afterEach(() => {
  FakeEventSource.instances = [];
  if (originalEventSource) {
    globalThis.EventSource = originalEventSource;
  } else {
    Reflect.deleteProperty(globalThis, "EventSource");
  }
  vi.restoreAllMocks();
});

describe("InboxPage", () => {
  it("streams notifications via SSE, marks single and all read, and supports J/K/E shortcuts", async () => {
    globalThis.EventSource = FakeEventSource as unknown as typeof EventSource;

    let current: NotificationListResponse = structuredClone(NOTIFICATIONS);

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = (init?.method ?? "GET").toUpperCase();

      if (url.startsWith("/api/v1/notifications?") && method === "GET") {
        const unreadOnly = url.includes("unread_only=true");
        const filtered = unreadOnly ? current.items.filter((i) => i.read_at === null) : current.items;
        return new Response(
          JSON.stringify({
            ...current,
            items: filtered,
            total_count: filtered.length,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }

      if (url === "/api/v1/notifications/n-1/read" && method === "POST") {
        const updated = { ...current.items[0]!, read_at: "2026-12-21T10:00:00Z" };
        current = {
          ...current,
          items: [updated, current.items[1]!],
          unread_count: 1,
        };
        return new Response(JSON.stringify(updated), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }

      if (url === "/api/v1/notifications/read-all" && method === "POST") {
        current = {
          ...current,
          items: current.items.map((i) => ({ ...i, read_at: "2026-12-21T10:01:00Z" })),
          unread_count: 0,
        };
        return new Response(JSON.stringify({ marked_count: 1, unread_count: 0 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }

      return new Response("Not Found", { status: 404 });
    });

    const onNavigate = vi.fn();
    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <InboxPage onNavigate={onNavigate} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getAllByText("Mentioned on CORE-3").length).toBeGreaterThan(0);
    });

    expect(FakeEventSource.instances).toHaveLength(1);
    act(() => {
      FakeEventSource.instances[0]!.emit("connected");
    });
    expect(screen.getByTestId("inbox-sse-status")).toHaveTextContent("Live");

    // Keyboard E marks selected item (n-1) as read
    fireEvent.keyDown(window, { key: "e" });
    await waitFor(() => {
      expect(screen.getByText("1 unread")).toBeInTheDocument();
    });

    // Keyboard J moves selection to n-2, Enter opens CORE-1
    fireEvent.keyDown(window, { key: "j" });
    fireEvent.keyDown(window, { key: "Enter" });
    expect(onNavigate).toHaveBeenCalledWith("/p/CORE/tickets/CORE-1");

    // Mark All Read clears remaining unread count
    fireEvent.click(screen.getByRole("button", { name: /Mark All Read/i }));
    await waitFor(() => {
      expect(screen.getByText("0 unread")).toBeInTheDocument();
    });

    // Unread filter shows empty state
    fireEvent.click(screen.getByRole("button", { name: "Unread" }));
    await waitFor(() => {
      expect(screen.getByText(/All caught up/i)).toBeInTheDocument();
    });
  });
});
