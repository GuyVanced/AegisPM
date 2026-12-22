import { useQuery } from "@tanstack/react-query";
import { Bell, FolderKanban, Inbox, Plus } from "lucide-react";
import { apiFetch } from "../../shared/apiClient";
import type { NavProject, NavUser } from "../../shared/AppShell";
import { queryKeys } from "../../shared/queryKeys";
import { MyWorkBand, type MyWorkResponse } from "./MyWorkBand";

export type { MyWorkResponse, MyWorkSummary, MyWorkTicketItem } from "./MyWorkBand";

export interface MyWorkPageProps {
  user: NavUser;
  projects: NavProject[];
  onNavigate: (path: string) => void;
  onOpenQuickCreate: () => void;
}

export function MyWorkPage({ user, projects, onNavigate, onOpenQuickCreate }: MyWorkPageProps) {
  const myWorkQuery = useQuery({
    queryKey: queryKeys.myWork,
    queryFn: () => apiFetch<MyWorkResponse>("/api/v1/my-work"),
  });

  const summary = myWorkQuery.data?.summary;

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink-primary">My Work</h1>
          <p className="text-sm text-ink-secondary">
            Daily triage for {user.display_name} across your authorized projects.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onNavigate("/inbox")}
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded text-sm border border-border-strong bg-surface-1 text-ink-primary hover:bg-surface-2"
          >
            <Inbox className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>Inbox</span>
            {summary && summary.unread_notifications_count > 0 && (
              <span className="font-mono text-xs px-1.5 py-0.5 rounded bg-accent-primary text-ink-inverse">
                {summary.unread_notifications_count}
              </span>
            )}
          </button>
          <button
            type="button"
            onClick={onOpenQuickCreate}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-sm font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover"
          >
            <Plus className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>New Ticket</span>
          </button>
        </div>
      </div>

      {summary && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3" data-testid="my-work-summary">
          <div className="bg-surface-1 border border-border-hairline rounded-md p-3">
            <div className="text-xs text-ink-muted">Urgent / Blocked</div>
            <div className="font-mono text-lg font-semibold text-signal-blocked">
              {summary.urgent_or_blocked_count}
            </div>
          </div>
          <div className="bg-surface-1 border border-border-hairline rounded-md p-3">
            <div className="text-xs text-ink-muted">Assigned Active</div>
            <div className="font-mono text-lg font-semibold text-ink-primary">
              {summary.assigned_active_count}
            </div>
          </div>
          <div className="bg-surface-1 border border-border-hairline rounded-md p-3">
            <div className="text-xs text-ink-muted">Overdue</div>
            <div className="font-mono text-lg font-semibold text-signal-danger">
              {summary.overdue_count}
            </div>
          </div>
          <div className="bg-surface-1 border border-border-hairline rounded-md p-3">
            <div className="text-xs text-ink-muted">Watching</div>
            <div className="font-mono text-lg font-semibold text-ink-primary">
              {summary.watched_count}
            </div>
          </div>
          <button
            type="button"
            onClick={() => onNavigate("/inbox")}
            className="text-left bg-surface-1 border border-border-hairline hover:border-border-strong rounded-md p-3"
          >
            <div className="text-xs text-ink-muted flex items-center gap-1">
              <Bell className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
              <span>Unread Mentions</span>
            </div>
            <div className="font-mono text-lg font-semibold text-accent-primary">
              {summary.unread_mentions_count}
            </div>
          </button>
        </div>
      )}

      {myWorkQuery.isLoading && (
        <div className="bg-surface-1 border border-border-hairline rounded-md p-6 text-sm text-ink-secondary">
          Loading your prioritized work queue...
        </div>
      )}

      {myWorkQuery.isError && (
        <div
          role="alert"
          className="bg-signal-danger-bg border border-signal-danger rounded-md p-4 text-sm text-signal-danger flex items-center justify-between gap-3"
        >
          <span>Unable to load My Work queue.</span>
          <button
            type="button"
            onClick={() => void myWorkQuery.refetch()}
            className="px-2.5 py-1 rounded text-xs font-medium bg-surface-1 text-ink-primary border border-border-strong"
          >
            Retry
          </button>
        </div>
      )}

      {myWorkQuery.data && (
        <div className="space-y-4">
          <MyWorkBand
            id="urgent"
            title="Urgent & Blocked"
            description="Items marked BLOCKED or URGENT priority requiring immediate attention."
            emptyText="No urgent or blocked tickets right now."
            items={myWorkQuery.data.urgent_or_blocked ?? []}
            accentIcon="urgent"
            onNavigate={onNavigate}
          />
          <MyWorkBand
            id="assigned"
            title="Assigned Active"
            description="Your active tickets ordered with earliest due dates first."
            emptyText="No active assigned tickets."
            items={myWorkQuery.data.assigned_active ?? []}
            accentIcon="assigned"
            onNavigate={onNavigate}
          />
          <MyWorkBand
            id="watching"
            title="Watching & Mentions"
            description="Watched tickets across your projects; open Inbox for unread mentions."
            emptyText="You are not watching any additional tickets."
            items={myWorkQuery.data.watched ?? []}
            accentIcon="watching"
            onNavigate={onNavigate}
          />
        </div>
      )}

      <section className="space-y-3 pt-2 border-t border-border-hairline">
        <h2 className="text-sm font-semibold text-ink-primary">Authorized Projects</h2>
        {projects.length === 0 ? (
          <div className="bg-surface-1 border border-border-hairline rounded-md p-5 space-y-1">
            <div className="text-sm font-medium text-ink-primary">No project memberships yet</div>
            <p className="text-xs text-ink-secondary">
              Ask a Project Admin or ORG_ADMIN to add you to a project.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {projects.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => onNavigate(`/p/${p.key}/backlog`)}
                className="text-left bg-surface-1 border border-border-hairline hover:border-border-strong rounded-md p-3.5 space-y-1"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs px-1.5 py-0.5 rounded bg-surface-2 text-ink-primary">
                    {p.key}
                  </span>
                  <FolderKanban className="w-4 h-4 text-ink-muted" strokeWidth={1.75} aria-hidden="true" />
                </div>
                <div className="font-medium text-sm text-ink-primary">{p.name}</div>
                <div className="text-xs text-ink-muted">{p.template_type}</div>
              </button>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
