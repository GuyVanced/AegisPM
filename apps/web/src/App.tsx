import { QueryClientProvider } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import { AdminDiagnosticsPage } from "./features/admin/AdminDiagnosticsPage";
import { AdminProjectsPage } from "./features/admin/AdminProjectsPage";
import { AdminUsersPage } from "./features/admin/AdminUsersPage";
import { AuditLogPage } from "./features/admin/AuditLogPage";
import { LoginPage } from "./features/auth/LoginPage";
import { BoardPage } from "./features/board/BoardPage";
import { InboxPage } from "./features/inbox/InboxPage";
import { ProjectImportPage } from "./features/imports/ProjectImportPage";
import { MyWorkPage } from "./features/my-work/MyWorkPage";
import { ProfileSettingsPage } from "./features/profile/ProfileSettingsPage";
import { ProjectGeneralSettingsPage } from "./features/projects/ProjectGeneralSettingsPage";
import { ProjectMembersPage } from "./features/projects/ProjectMembersPage";
import { ProjectOverviewPage } from "./features/projects/ProjectOverviewPage";
import { PortfolioPage } from "./features/reports/PortfolioPage";
import { ProjectReportsPage } from "./features/reports/ProjectReportsPage";
import { CommandPalette } from "./features/search/CommandPalette";
import { GlobalSearchPage } from "./features/search/GlobalSearchPage";
import { SetupWizardPage } from "./features/setup/SetupWizardPage";
import { ProjectSlackSettingsPage } from "./features/slack/ProjectSlackSettingsPage";
import { SprintPlanningPage } from "./features/sprints/SprintPlanningPage";
import { BacklogPage } from "./features/tickets/BacklogPage";
import { QuickCreateModal } from "./features/tickets/QuickCreateModal";
import { TicketDetailDrawer } from "./features/tickets/TicketDetailDrawer";
import { TicketDetailPage } from "./features/tickets/TicketDetailPage";
import { apiFetch, setCsrfToken } from "./shared/apiClient";
import { AppShell, NavProject, NavUser } from "./shared/AppShell";
import { HelpShortcutsModal } from "./shared/HelpShortcutsModal";
import { createAppQueryClient, isEditableTarget } from "./shared/queryKeys";
import { applyTheme, getInitialTheme, ThemeMode } from "./shared/theme";

const queryClient = createAppQueryClient();

function readLocationUrl(): string {
  const pathname = window.location.pathname || "/my-work";
  return `${pathname}${window.location.search || ""}`;
}

export function App() {
  const [theme, setTheme] = useState<ThemeMode>(() => getInitialTheme());
  const [user, setUser] = useState<NavUser | null>(null);
  const [projects, setProjects] = useState<NavProject[]>([]);
  const [initialized, setInitialized] = useState<boolean | null>(null);
  const [locationUrl, setLocationUrl] = useState<string>(() => readLocationUrl());
  const [quickCreateOpen, setQuickCreateOpen] = useState(false);
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);

  const qIdx = locationUrl.indexOf("?");
  const path = qIdx >= 0 ? locationUrl.slice(0, qIdx) : locationUrl;
  const search = qIdx >= 0 ? locationUrl.slice(qIdx) : "";

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  const navigate = useCallback((nextPath: string) => {
    window.history.pushState({}, "", nextPath);
    setLocationUrl(nextPath);
  }, []);

  useEffect(() => {
    const onPop = () => setLocationUrl(readLocationUrl());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  useEffect(() => {
    if (!user) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setQuickCreateOpen(false);
        setCommandPaletteOpen((prev) => !prev);
        return;
      }
      if (isEditableTarget(e.target) || e.metaKey || e.ctrlKey || e.altKey) {
        return;
      }
      if (e.key.toLowerCase() === "c") {
        e.preventDefault();
        setCommandPaletteOpen(false);
        setHelpOpen(false);
        setQuickCreateOpen(true);
      } else if (e.key === "?") {
        e.preventDefault();
        setCommandPaletteOpen(false);
        setQuickCreateOpen(false);
        setHelpOpen((prev) => !prev);
      } else if (e.key === "/" && path !== "/search") {
        e.preventDefault();
        navigate("/search");
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [user, path, navigate]);

  const loadProjects = useCallback(async () => {
    const list = await apiFetch<NavProject[]>("/api/v1/projects");
    setProjects(list);
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const status = await apiFetch<{ initialized: boolean }>("/api/v1/setup/status");
        if (!active) return;
        setInitialized(status.initialized);
        if (!status.initialized) {
          navigate("/setup");
          return;
        }
        const [me, csrf] = await Promise.all([
          apiFetch<NavUser>("/api/v1/auth/me"),
          apiFetch<{ csrf_token: string }>("/api/v1/auth/csrf"),
        ]);
        if (!active) return;
        setCsrfToken(csrf.csrf_token);
        setUser(me);
        await loadProjects();
      } catch {
        if (active) setUser(null);
      }
    })();
    return () => {
      active = false;
    };
  }, [loadProjects, navigate]);

  const toggleTheme = () => {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  };

  if (initialized === false || path === "/setup") {
    return (
      <QueryClientProvider client={queryClient}>
        <SetupWizardPage
          onSetupComplete={() => {
            setInitialized(true);
            navigate("/login");
          }}
        />
      </QueryClientProvider>
    );
  }

  if (!user) {
    return (
      <QueryClientProvider client={queryClient}>
        <LoginPage
          theme={theme}
          onToggleTheme={toggleTheme}
          onAuthenticated={async (authedUser) => {
            setUser(authedUser);
            await loadProjects();
            navigate("/my-work");
          }}
        />
      </QueryClientProvider>
    );
  }

  const projectMatch = path.match(/^\/p\/([A-Z0-9]+)(?:\/(.*))?$/);
  const activeProjectKey = projectMatch?.[1] ?? projects[0]?.key ?? null;
  const drawerTicketKey = new URLSearchParams(search).get("ticket")?.trim() || null;
  const fullPageTicketMatch = projectMatch?.[2]?.match(/^tickets\/([^/]+)$/) ?? null;
  const fullPageTicketKey = fullPageTicketMatch?.[1] ? decodeURIComponent(fullPageTicketMatch[1]) : null;

  const closeTicketDrawer = () => {
    const params = new URLSearchParams(search);
    params.delete("ticket");
    navigate(params.toString() ? `${path}?${params.toString()}` : path);
  };

  const renderContent = () => {
    if (path === "/search") {
      return <GlobalSearchPage searchQueryString={search} projects={projects} onNavigate={navigate} />;
    }
    if (path === "/inbox") {
      return <InboxPage onNavigate={navigate} />;
    }
    if (path === "/portfolio") {
      return <PortfolioPage onNavigate={navigate} />;
    }
    if (path === "/settings/profile") {
      return <ProfileSettingsPage user={user} onUserUpdated={setUser} />;
    }
    if (path === "/admin/users") {
      return <AdminUsersPage />;
    }
    if (path === "/admin/projects") {
      return <AdminProjectsPage onNavigate={navigate} onProjectsChanged={() => void loadProjects()} />;
    }
    if (path === "/admin/audit") {
      return <AuditLogPage />;
    }
    if (path === "/admin/diagnostics") {
      return <AdminDiagnosticsPage onNavigate={navigate} />;
    }
    if (projectMatch) {
      const pKey = projectMatch[1] ?? "";
      const sub = projectMatch[2] ?? "overview";
      if (sub === "backlog") {
        return (
          <BacklogPage
            projectKey={pKey}
            searchQueryString={search}
            currentUserId={user.id}
            onNavigate={navigate}
            onOpenQuickCreate={() => setQuickCreateOpen(true)}
          />
        );
      }
      if (sub === "board") {
        return (
          <BoardPage
            projectKey={pKey}
            currentUserId={user.id}
            onNavigate={navigate}
            onOpenQuickCreate={() => setQuickCreateOpen(true)}
          />
        );
      }
      if (sub === "sprints") {
        return <SprintPlanningPage projectKey={pKey} onNavigate={navigate} />;
      }
      if (sub === "reports") {
        return <ProjectReportsPage projectKey={pKey} onNavigate={navigate} />;
      }
      if (fullPageTicketKey) {
        return (
          <TicketDetailPage
            projectKey={pKey}
            ticketKey={fullPageTicketKey}
            currentUserId={user.id}
            onNavigate={navigate}
          />
        );
      }
      if (sub === "settings/general") {
        return <ProjectGeneralSettingsPage projectKey={pKey} onProjectMutated={() => void loadProjects()} />;
      }
      if (sub === "settings/members") {
        return <ProjectMembersPage projectKey={pKey} />;
      }
      if (sub === "settings/slack") {
        return <ProjectSlackSettingsPage projectKey={pKey} onNavigate={navigate} />;
      }
      if (sub === "settings/import") {
        return <ProjectImportPage projectKey={pKey} onNavigate={navigate} />;
      }
      return <ProjectOverviewPage projectKey={pKey} onNavigate={navigate} />;
    }

    return (
      <MyWorkPage
        user={user}
        projects={projects}
        onNavigate={navigate}
        onOpenQuickCreate={() => setQuickCreateOpen(true)}
      />
    );
  };

  return (
    <QueryClientProvider client={queryClient}>
      <AppShell
        user={user}
        projects={projects}
        activeProjectKey={activeProjectKey}
        currentPath={path}
        theme={theme}
        onToggleTheme={toggleTheme}
        onNavigate={navigate}
        onOpenQuickCreate={() => setQuickCreateOpen(true)}
        onOpenCommandPalette={() => setCommandPaletteOpen(true)}
        onOpenHelp={() => setHelpOpen(true)}
        onLogout={async () => {
          await apiFetch("/api/v1/auth/logout", { method: "POST" }).catch(() => undefined);
          setCsrfToken(null);
          setUser(null);
          setProjects([]);
          setQuickCreateOpen(false);
          setCommandPaletteOpen(false);
          navigate("/login");
        }}
      >
        {renderContent()}
      </AppShell>
      <QuickCreateModal
        open={quickCreateOpen}
        projects={projects}
        defaultProjectKey={activeProjectKey}
        onClose={() => setQuickCreateOpen(false)}
        onNavigate={navigate}
      />
      <CommandPalette
        open={commandPaletteOpen}
        projects={projects}
        activeProjectKey={activeProjectKey}
        theme={theme}
        onClose={() => setCommandPaletteOpen(false)}
        onNavigate={navigate}
        onOpenQuickCreate={() => setQuickCreateOpen(true)}
        onToggleTheme={toggleTheme}
      />
      <HelpShortcutsModal open={helpOpen} onClose={() => setHelpOpen(false)} />
      {drawerTicketKey && drawerTicketKey !== fullPageTicketKey && (
        <TicketDetailDrawer
          ticketKey={drawerTicketKey}
          projectKey={activeProjectKey}
          currentUserId={user.id}
          onClose={closeTicketDrawer}
          onNavigate={navigate}
        />
      )}
    </QueryClientProvider>
  );
}
