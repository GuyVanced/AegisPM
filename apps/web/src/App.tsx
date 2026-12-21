import { QueryClientProvider } from "@tanstack/react-query";
import { FolderKanban } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { AdminProjectsPage } from "./features/admin/AdminProjectsPage";
import { AdminUsersPage } from "./features/admin/AdminUsersPage";
import { AuditLogPage } from "./features/admin/AuditLogPage";
import { LoginPage } from "./features/auth/LoginPage";
import { ProfileSettingsPage } from "./features/profile/ProfileSettingsPage";
import { ProjectGeneralSettingsPage } from "./features/projects/ProjectGeneralSettingsPage";
import { ProjectMembersPage } from "./features/projects/ProjectMembersPage";
import { ProjectOverviewPage } from "./features/projects/ProjectOverviewPage";
import { CommandPalette } from "./features/search/CommandPalette";
import { GlobalSearchPage } from "./features/search/GlobalSearchPage";
import { SetupWizardPage } from "./features/setup/SetupWizardPage";
import { BacklogPage } from "./features/tickets/BacklogPage";
import { QuickCreateModal } from "./features/tickets/QuickCreateModal";
import { TicketDetailDrawer } from "./features/tickets/TicketDetailDrawer";
import { TicketDetailPage } from "./features/tickets/TicketDetailPage";
import { apiFetch, setCsrfToken } from "./shared/apiClient";
import { AppShell, NavProject, NavUser } from "./shared/AppShell";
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
        setQuickCreateOpen(true);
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
    if (projectMatch) {
      const pKey = projectMatch[1] ?? "";
      const sub = projectMatch[2] ?? "overview";
      if (sub === "backlog") {
        return (
          <BacklogPage
            projectKey={pKey}
            searchQueryString={search}
            onNavigate={navigate}
            onOpenQuickCreate={() => setQuickCreateOpen(true)}
          />
        );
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
      return <ProjectOverviewPage projectKey={pKey} onNavigate={navigate} />;
    }

    return (
      <div className="max-w-4xl space-y-6">
        <div>
          <h1 className="text-xl font-semibold">My Work</h1>
          <p className="text-sm text-ink-secondary">
            Authorized projects for {user.display_name}. Ticket workspaces unlock in Milestone 2.
          </p>
        </div>
        {projects.length === 0 ? (
          <div className="bg-surface-1 border border-border-hairline rounded-md p-6 space-y-2">
            <h2 className="text-sm font-semibold">No project memberships yet</h2>
            <p className="text-xs text-ink-secondary">
              Ask a Project Admin or ORG_ADMIN to add you to a project.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {projects.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => navigate(`/p/${p.key}/overview`)}
                className="text-left bg-surface-1 border border-border-hairline hover:border-border-strong rounded-md p-4 space-y-1.5"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs px-1.5 py-0.5 rounded bg-surface-2">{p.key}</span>
                  <FolderKanban className="w-4 h-4 text-ink-muted" strokeWidth={1.75} />
                </div>
                <div className="font-medium text-sm">{p.name}</div>
                <div className="text-xs text-ink-muted">{p.template_type}</div>
              </button>
            ))}
          </div>
        )}
      </div>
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
