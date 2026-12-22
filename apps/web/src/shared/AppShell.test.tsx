import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AppShell, NavProject, NavUser } from "./AppShell";

const baseUser: NavUser = {
  id: "u1",
  email: "dev.arjun@office.local",
  display_name: "Arjun Dev",
  global_role: "ORG_MEMBER",
  timezone: "Asia/Kathmandu",
  preferences_json: {},
};

const scrumProject: NavProject = {
  id: "p1",
  key: "CORE",
  name: "Billing Platform",
  template_type: "SOFTWARE_SCRUM",
  status: "ACTIVE",
  sprints_enabled: true,
  qa_gate_enabled: true,
};

const designProject: NavProject = {
  id: "p2",
  key: "DES",
  name: "Brand Refresh",
  template_type: "DESIGN_REVIEW",
  status: "ACTIVE",
  sprints_enabled: false,
  qa_gate_enabled: false,
};

describe("AppShell adaptive non-dev chrome", () => {
  it("shows Sprint Planning for Scrum project with sprints_enabled=true and navigates to /sprints", () => {
    const onNavigate = vi.fn();
    render(
      <AppShell
        user={baseUser}
        projects={[scrumProject, designProject]}
        activeProjectKey="CORE"
        currentPath="/p/CORE/overview"
        theme="light"
        onToggleTheme={vi.fn()}
        onNavigate={onNavigate}
        onLogout={vi.fn()}
      >
        <div>Body</div>
      </AppShell>
    );
    const boardBtn = screen.getByRole("button", { name: /^board$/i });
    expect(boardBtn).toBeInTheDocument();
    boardBtn.click();
    expect(onNavigate).toHaveBeenCalledWith("/p/CORE/board");
    const btn = screen.getByRole("button", { name: /sprint planning/i });
    expect(btn).toBeInTheDocument();
    btn.click();
    expect(onNavigate).toHaveBeenCalledWith("/p/CORE/sprints");
    expect(screen.queryByText(/admin console/i)).not.toBeInTheDocument();
  });

  it("hides Sprint Planning for non-dev project with sprints_enabled=false while keeping Board visible", () => {
    render(
      <AppShell
        user={baseUser}
        projects={[scrumProject, designProject]}
        activeProjectKey="DES"
        currentPath="/p/DES/overview"
        theme="light"
        onToggleTheme={vi.fn()}
        onNavigate={vi.fn()}
        onLogout={vi.fn()}
      >
        <div>Body</div>
      </AppShell>
    );
    expect(screen.getByRole("button", { name: /^board$/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /sprint planning/i })).not.toBeInTheDocument();
  });
});
