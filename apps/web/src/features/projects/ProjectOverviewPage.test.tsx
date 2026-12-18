import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "../../shared/apiClient";
import * as apiClient from "../../shared/apiClient";
import { ProjectOverviewPage } from "./ProjectOverviewPage";

describe("ProjectOverviewPage", () => {
  it("disables Settings button when _permissions.can_update_settings is false", async () => {
    vi.spyOn(apiClient, "apiFetch").mockResolvedValueOnce({
      project: {
        id: "p1",
        key: "CORE",
        name: "Billing Platform",
        description: "Core services",
        template_type: "SOFTWARE_SCRUM",
        status: "ACTIVE",
        sprints_enabled: true,
        qa_gate_enabled: true,
        auditor_visible: false,
      },
      permissions: { can_update_settings: false },
      statuses: [{ status_key: "TODO", display_name: "Todo", category: "TODO", position: 1 }],
      member_count: 4,
      labels: [],
      my_role: "VIEWER",
    });

    render(<ProjectOverviewPage projectKey="CORE" onNavigate={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /billing platform/i })).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /settings/i })).toBeDisabled();
  });

  it("renders 404 Not Found view when server returns 404", async () => {
    vi.spyOn(apiClient, "apiFetch").mockRejectedValueOnce(
      new ApiError({ status: 404, title: "Not found", detail: "Project not found" })
    );

    render(<ProjectOverviewPage projectKey="SECRET" onNavigate={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /404 — project not found/i })).toBeInTheDocument();
    });
  });
});
