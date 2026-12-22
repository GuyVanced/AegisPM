import {
  Activity,
  BarChart3,
  Briefcase,
  ClipboardList,
  Columns3,
  FileUp,
  FolderKanban,
  HelpCircle,
  Home,
  Inbox,
  LayoutGrid,
  ListTodo,
  LogOut,
  MessageSquare,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  ScrollText,
  Search,
  Settings,
  Shield,
  Sliders,
  Sun,
  UserCog,
  Users,
} from "lucide-react";
import { ReactNode, useEffect, useState } from "react";
import { isEditableTarget } from "./queryKeys";
import { ThemeMode } from "./theme";

export interface NavUser {
  id: string;
  email: string;
  display_name: string;
  global_role: string;
  timezone: string;
  preferences_json: Record<string, unknown>;
}

export interface NavProject {
  id: string;
  key: string;
  name: string;
  template_type: string;
  status: string;
  sprints_enabled: boolean;
  qa_gate_enabled: boolean;
}

interface AppShellProps {
  user: NavUser;
  projects: NavProject[];
  activeProjectKey: string | null;
  currentPath: string;
  theme: ThemeMode;
  onToggleTheme: () => void;
  onNavigate: (path: string) => void;
  onOpenQuickCreate?: () => void;
  onOpenCommandPalette?: () => void;
  onOpenHelp?: () => void;
  onLogout: () => void;
  children: ReactNode;
}

export function AppShell({
  user,
  projects,
  activeProjectKey,
  currentPath,
  theme,
  onToggleTheme,
  onNavigate,
  onOpenQuickCreate,
  onOpenCommandPalette,
  onOpenHelp,
  onLogout,
  children,
}: AppShellProps) {
  const [collapsed, setCollapsed] = useState(false);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (!isEditableTarget(e.target) && e.key === "[") {
        e.preventDefault();
        setCollapsed((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const activeProject = projects.find((p) => p.key === activeProjectKey) ?? projects[0] ?? null;
  const isAdminOrAuditor = user.global_role === "ORG_ADMIN" || user.global_role === "ORG_AUDITOR";

  const linkClass = (path: string) => {
    const active = currentPath === path;
    return `w-full flex items-center gap-2.5 px-2.5 py-1 leading-5 rounded text-sm transition-colors ${
      active
        ? "bg-accent-primary-soft text-accent-primary font-medium"
        : "text-ink-secondary hover:text-ink-primary hover:bg-surface-2"
    }`;
  };

  return (
    <div className="h-screen overflow-hidden bg-surface-canvas text-ink-primary flex">
      <aside
        aria-label="Primary navigation"
        className={`${
          collapsed ? "w-14" : "w-56"
        } h-full shrink-0 bg-surface-1 border-r border-border-hairline flex flex-col overflow-hidden transition-all`}
      >
        <div className="shrink-0 px-3 py-2.5 border-b border-border-hairline flex items-center justify-between">
          <button
            type="button"
            onClick={() => onNavigate("/my-work")}
            className="flex items-center gap-2 text-left"
          >
            <Shield className="w-5 h-5 text-accent-primary shrink-0" strokeWidth={1.75} aria-hidden="true" />
            {!collapsed && <span className="font-semibold text-sm tracking-tight">AegisPM</span>}
          </button>
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-2"
          >
            {collapsed ? (
              <PanelLeftOpen className="w-4 h-4" strokeWidth={1.75} />
            ) : (
              <PanelLeftClose className="w-4 h-4" strokeWidth={1.75} />
            )}
          </button>
        </div>

        <div className="flex-1 min-h-0 overflow-y-auto px-2.5 py-2 space-y-2.5">
          <nav className="space-y-0.5">
            {onOpenQuickCreate && (
              <button
                type="button"
                onClick={onOpenQuickCreate}
                aria-label={collapsed ? "New Ticket" : undefined}
                className="w-full flex items-center justify-between gap-2 px-2.5 py-1 leading-5 rounded text-sm font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover"
              >
                <span className="flex items-center gap-2 min-w-0">
                  <Plus className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  {!collapsed && <span className="truncate">New Ticket</span>}
                </span>
                {!collapsed && <kbd className="text-xs font-mono shrink-0">C</kbd>}
              </button>
            )}
            <button
              type="button"
              onClick={() => (onOpenCommandPalette ? onOpenCommandPalette() : onNavigate("/search"))}
              title="Open Command Palette (Ctrl+K)"
              aria-label={collapsed ? "Commands" : undefined}
              className="w-full flex items-center justify-between gap-2 px-2.5 py-1 leading-5 rounded text-sm text-ink-secondary hover:text-ink-primary hover:bg-surface-2"
            >
              <span className="flex items-center gap-2 min-w-0">
                <Search className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                {!collapsed && <span className="truncate">Commands</span>}
              </span>
              {!collapsed && <kbd className="text-xs font-mono text-ink-muted shrink-0">Ctrl+K</kbd>}
            </button>
            <button type="button" onClick={() => onNavigate("/my-work")} className={linkClass("/my-work")}>
              <Home className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              {!collapsed && <span>My Work</span>}
            </button>
            <button type="button" onClick={() => onNavigate("/inbox")} className={linkClass("/inbox")}>
              <Inbox className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              {!collapsed && <span>Inbox</span>}
            </button>
            <button type="button" onClick={() => onNavigate("/search")} className={linkClass("/search")}>
              <Search className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              {!collapsed && <span>Search</span>}
            </button>
            <button type="button" onClick={() => onNavigate("/portfolio")} className={linkClass("/portfolio")}>
              <Briefcase className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              {!collapsed && <span>Portfolio</span>}
            </button>
          </nav>

          <div className="pt-2 border-t border-border-hairline space-y-1.5">
            {!collapsed && (
              <div className="px-2 text-xs font-medium uppercase tracking-wider text-ink-muted">
                Projects
              </div>
            )}
            {!collapsed && projects.length > 0 && (
              <select
                aria-label="Active project switcher"
                value={activeProject?.key ?? ""}
                onChange={(e) => onNavigate(`/p/${e.target.value}/overview`)}
                className="w-full h-7 px-2 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary font-mono"
              >
                {projects.map((p) => (
                  <option key={p.id} value={p.key}>
                    {p.key} — {p.name}
                  </option>
                ))}
              </select>
            )}

            {activeProject && (
              <div className="space-y-0.5">
                <button type="button" onClick={() => onNavigate(`/p/${activeProject.key}/overview`)} className={linkClass(`/p/${activeProject.key}/overview`)}>
                  <LayoutGrid className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  {!collapsed && <span>Overview</span>}
                </button>
                <button type="button" onClick={() => onNavigate(`/p/${activeProject.key}/board`)} className={linkClass(`/p/${activeProject.key}/board`)}>
                  <Columns3 className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  {!collapsed && <span>Board</span>}
                </button>
                <button type="button" onClick={() => onNavigate(`/p/${activeProject.key}/backlog`)} className={linkClass(`/p/${activeProject.key}/backlog`)}>
                  <ListTodo className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  {!collapsed && <span>Backlog</span>}
                </button>
                {activeProject.sprints_enabled && (
                  <button type="button" onClick={() => onNavigate(`/p/${activeProject.key}/sprints`)} className={linkClass(`/p/${activeProject.key}/sprints`)}>
                    <ClipboardList className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                    {!collapsed && <span>Sprint Planning</span>}
                  </button>
                )}
                <button type="button" onClick={() => onNavigate(`/p/${activeProject.key}/reports`)} className={linkClass(`/p/${activeProject.key}/reports`)}>
                  <BarChart3 className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  {!collapsed && <span>Reports</span>}
                </button>
                <button type="button" onClick={() => onNavigate(`/p/${activeProject.key}/settings/general`)} className={linkClass(`/p/${activeProject.key}/settings/general`)}>
                  <Settings className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  {!collapsed && <span>Project Settings</span>}
                </button>
                <button type="button" onClick={() => onNavigate(`/p/${activeProject.key}/settings/members`)} className={linkClass(`/p/${activeProject.key}/settings/members`)}>
                  <Users className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  {!collapsed && <span>Members & Roles</span>}
                </button>
                <button type="button" onClick={() => onNavigate(`/p/${activeProject.key}/settings/slack`)} className={linkClass(`/p/${activeProject.key}/settings/slack`)}>
                  <MessageSquare className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  {!collapsed && <span>Slack Integrations</span>}
                </button>
                <button type="button" onClick={() => onNavigate(`/p/${activeProject.key}/settings/import`)} className={linkClass(`/p/${activeProject.key}/settings/import`)}>
                  <FileUp className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  {!collapsed && <span>Import Backlog</span>}
                </button>
              </div>
            )}
          </div>

          {isAdminOrAuditor && (
            <div className="pt-2 border-t border-border-hairline space-y-0.5">
              {!collapsed && (
                <div className="px-2 text-xs font-medium uppercase tracking-wider text-ink-muted">
                  Admin Console
                </div>
              )}
              <button
                type="button"
                onClick={() => onNavigate("/admin/users")}
                className={linkClass("/admin/users")}
              >
                <UserCog className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                {!collapsed && <span>Users</span>}
              </button>
              <button
                type="button"
                onClick={() => onNavigate("/admin/projects")}
                className={linkClass("/admin/projects")}
              >
                <FolderKanban className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                {!collapsed && <span>Projects</span>}
              </button>
              <button
                type="button"
                onClick={() => onNavigate("/admin/audit")}
                className={linkClass("/admin/audit")}
              >
                <ScrollText className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                {!collapsed && <span>Audit Log</span>}
              </button>
              <button
                type="button"
                onClick={() => onNavigate("/admin/diagnostics")}
                className={linkClass("/admin/diagnostics")}
              >
                <Activity className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                {!collapsed && <span>Diagnostics</span>}
              </button>
            </div>
          )}
        </div>

        <div className="shrink-0 px-2.5 py-2 border-t border-border-hairline space-y-0.5">
          <button
            type="button"
            onClick={() => onNavigate("/settings/profile")}
            aria-label={collapsed ? user.display_name : undefined}
            className={linkClass("/settings/profile")}
          >
            <Sliders className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            {!collapsed && <span className="truncate">{user.display_name}</span>}
          </button>
          {onOpenHelp && (
            <button
              type="button"
              onClick={onOpenHelp}
              aria-label={collapsed ? "Shortcuts & Help" : undefined}
              className="w-full flex items-center justify-between gap-2 px-2.5 py-1 leading-5 rounded text-xs text-ink-secondary hover:text-ink-primary hover:bg-surface-2"
            >
              <span className="flex items-center gap-2 min-w-0">
                <HelpCircle className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                {!collapsed && <span className="truncate">Shortcuts &amp; Help</span>}
              </span>
              {!collapsed && <kbd className="font-mono text-ink-muted shrink-0">?</kbd>}
            </button>
          )}
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={onToggleTheme}
              aria-label={collapsed ? (theme === "dark" ? "Switch to light mode" : "Switch to dark mode") : undefined}
              title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              className="flex-1 flex items-center justify-center gap-1.5 px-2 py-1 rounded text-xs text-ink-secondary hover:text-ink-primary hover:bg-surface-2"
            >
              {theme === "dark" ? (
                <Sun className="w-4 h-4" strokeWidth={1.75} />
              ) : (
                <Moon className="w-4 h-4" strokeWidth={1.75} />
              )}
              {!collapsed && <span>Theme</span>}
            </button>
            <button
              type="button"
              onClick={onLogout}
              aria-label={collapsed ? "Sign out" : undefined}
              className="flex-1 flex items-center justify-center gap-1.5 px-2 py-1 rounded text-xs text-ink-secondary hover:text-signal-danger hover:bg-surface-2"
            >
              <LogOut className="w-4 h-4" strokeWidth={1.75} />
              {!collapsed && <span>Sign out</span>}
            </button>
          </div>
        </div>
      </aside>

      <main className="flex-1 min-w-0 h-full overflow-y-auto p-6">{children}</main>
    </div>
  );
}
