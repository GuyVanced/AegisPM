import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { NavProject } from "../../shared/AppShell";
import { createAppQueryClient } from "../../shared/queryKeys";
import { QuickCreateModal } from "./QuickCreateModal";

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
  {
    id: "p2",
    key: "OPS",
    name: "Operations",
    template_type: "OPS_KANBAN",
    status: "ACTIVE",
    sprints_enabled: false,
    qa_gate_enabled: false,
  },
];

describe("QuickCreateModal", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("submits with only title and project via Ctrl+Enter and notifies onCreated", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          id: "t1",
          key: "CORE-42",
          project_key: "CORE",
          title: "Fix invoice rounding",
        }),
        { status: 201, headers: { "Content-Type": "application/json" } }
      )
    );
    const onClose = vi.fn();
    const onCreated = vi.fn();
    const qc = createAppQueryClient();

    render(
      <QueryClientProvider client={qc}>
        <QuickCreateModal
          open
          projects={projects}
          defaultProjectKey="CORE"
          onClose={onClose}
          onCreated={onCreated}
        />
      </QueryClientProvider>
    );

    const titleInput = screen.getByPlaceholderText(/summarize the work item/i);
    fireEvent.change(titleInput, { target: { value: "Fix invoice rounding" } });
    fireEvent.keyDown(titleInput, { key: "Enter", ctrlKey: true });

    await waitFor(() => {
      expect(onCreated).toHaveBeenCalledTimes(1);
    });
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/projects/CORE/tickets",
      expect.objectContaining({
        method: "POST",
        body: expect.stringContaining('"title":"Fix invoice rounding"'),
      })
    );
  });

  it("closes on Escape key", () => {
    const onClose = vi.fn();
    const qc = createAppQueryClient();
    render(
      <QueryClientProvider client={qc}>
        <QuickCreateModal open projects={projects} defaultProjectKey="CORE" onClose={onClose} />
      </QueryClientProvider>
    );

    const titleInput = screen.getByPlaceholderText(/summarize the work item/i);
    fireEvent.keyDown(titleInput, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
