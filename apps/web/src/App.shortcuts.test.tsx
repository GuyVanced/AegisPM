import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

describe("App keyboard shortcuts", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.history.pushState({}, "", "/my-work");
  });

  function mockAuthenticatedBootstrap() {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/setup/status")) {
        return new Response(JSON.stringify({ initialized: true }), { status: 200 });
      }
      if (url.endsWith("/api/v1/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "dev@office.local",
            display_name: "Arjun Dev",
            global_role: "ORG_MEMBER",
            timezone: "UTC",
            preferences_json: {},
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/auth/csrf")) {
        return new Response(JSON.stringify({ csrf_token: "tok-1" }), { status: 200 });
      }
      if (url.endsWith("/api/v1/projects")) {
        return new Response(
          JSON.stringify([
            {
              id: "p1",
              key: "CORE",
              name: "Billing Platform",
              template_type: "SOFTWARE_SCRUM",
              status: "ACTIVE",
              sprints_enabled: true,
              qa_gate_enabled: true,
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/my-work")) {
        return new Response(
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
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });
  }

  it("opens Quick Create on C and Command Palette on Ctrl+K outside inputs, and ignores C inside inputs", async () => {
    mockAuthenticatedBootstrap();
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Billing Platform")).toBeInTheDocument();
    });

    // Press C outside any input -> opens Quick Create Modal
    fireEvent.keyDown(window, { key: "c" });
    expect(screen.getByRole("dialog", { name: /quick create ticket/i })).toBeInTheDocument();

    // Close Quick Create
    fireEvent.keyDown(screen.getByPlaceholderText(/summarize the work item/i), { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: /quick create ticket/i })).not.toBeInTheDocument();

    // Press Ctrl+K -> opens Command Palette
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const paletteInput = screen.getByRole("combobox", { name: /command palette search/i });
    expect(paletteInput).toBeInTheDocument();

    // Pressing C while focused inside the palette input must NOT open Quick Create
    fireEvent.keyDown(paletteInput, { key: "c" });
    expect(screen.queryByRole("dialog", { name: /quick create ticket/i })).not.toBeInTheDocument();
  });
});
