import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { NavProject } from "../../shared/AppShell";
import { createAppQueryClient } from "../../shared/queryKeys";
import { CommandPalette } from "./CommandPalette";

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

describe("CommandPalette", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("supports direct ticket key jump via Enter", () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          query: "core-42",
          items: [],
          total_count: 0,
          next_cursor: null,
          facets: { by_project: {}, by_status: {}, by_priority: {} },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );
    const onClose = vi.fn();
    const onNavigate = vi.fn();
    const qc = createAppQueryClient();

    render(
      <QueryClientProvider client={qc}>
        <CommandPalette
          open
          projects={projects}
          activeProjectKey="CORE"
          theme="light"
          onClose={onClose}
          onNavigate={onNavigate}
          onOpenQuickCreate={vi.fn()}
          onToggleTheme={vi.fn()}
        />
      </QueryClientProvider>
    );

    const input = screen.getByRole("combobox", { name: /command palette search/i });
    fireEvent.change(input, { target: { value: "core-42" } });
    expect(screen.getByText(/jump to ticket CORE-42/i)).toBeInTheDocument();

    fireEvent.keyDown(input, { key: "Enter" });
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(onNavigate).toHaveBeenCalledWith("/p/CORE/tickets/CORE-42");
  });

  it("supports ArrowDown keyboard navigation to execute commands", () => {
    const onClose = vi.fn();
    const onNavigate = vi.fn();
    const onOpenQuickCreate = vi.fn();
    const qc = createAppQueryClient();

    render(
      <QueryClientProvider client={qc}>
        <CommandPalette
          open
          projects={projects}
          activeProjectKey="CORE"
          theme="light"
          onClose={onClose}
          onNavigate={onNavigate}
          onOpenQuickCreate={onOpenQuickCreate}
          onToggleTheme={vi.fn()}
        />
      </QueryClientProvider>
    );

    const input = screen.getByRole("combobox", { name: /command palette search/i });
    // First item is "Create new ticket", second is "Go to My Work"
    fireEvent.keyDown(input, { key: "ArrowDown" });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onNavigate).toHaveBeenCalledWith("/my-work");
    expect(onOpenQuickCreate).not.toHaveBeenCalled();
  });
});
