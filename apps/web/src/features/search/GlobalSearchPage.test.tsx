import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { NavProject } from "../../shared/AppShell";
import { createAppQueryClient } from "../../shared/queryKeys";
import { GlobalSearchPage } from "./GlobalSearchPage";

const projects: NavProject[] = [
  {
    id: "p1",
    key: "CORE",
    name: "Billing Platform",
    template_type: "SOFTWARE_SCRUM",
    status: "ACTIVE",
    sprints_enabled: true,
    qa_gate_enabled: true,
  },
];

describe("GlobalSearchPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders highlighted FTS snippets safely and updates URL when clicking a facet", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          query: "billing",
          items: [
            {
              id: "t1",
              key: "CORE-7",
              project_id: "p1",
              project_key: "CORE",
              project_name: "Billing Platform",
              type: "BUG",
              title: "Fix billing tax",
              status_key: "IN_PROGRESS",
              priority: "HIGH",
              assignee_id: null,
              due_date: null,
              updated_at: "2026-12-21T10:00:00Z",
              score: 2.5,
              snippet: "Fix <b>billing</b> tax <script>alert(1)</script>",
            },
          ],
          total_count: 1,
          next_cursor: null,
          facets: {
            by_project: { CORE: 1 },
            by_status: { IN_PROGRESS: 1 },
            by_priority: { HIGH: 1 },
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    const onNavigate = vi.fn();
    const qc = createAppQueryClient();

    const { container } = render(
      <QueryClientProvider client={qc}>
        <GlobalSearchPage searchQueryString="?q=billing" projects={projects} onNavigate={onNavigate} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("CORE-7")).toBeInTheDocument();
    });

    const mark = container.querySelector("mark");
    expect(mark).not.toBeNull();
    expect(mark?.textContent).toBe("billing");
    // Ensure raw HTML script tags are rendered as literal text, never injected into DOM
    expect(container.querySelector("script")).toBeNull();
    expect(screen.getByText(/<script>alert\(1\)<\/script>/)).toBeInTheDocument();

    const facetsAside = screen.getByLabelText("Search facets");
    const statusFacetBtn = within(facetsAside).getByRole("button", { name: /IN_PROGRESS/i });
    fireEvent.click(statusFacetBtn);
    expect(onNavigate).toHaveBeenCalledWith("/search?q=billing&status=IN_PROGRESS");
  });
});
