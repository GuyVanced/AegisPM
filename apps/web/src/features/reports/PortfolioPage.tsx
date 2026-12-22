import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Briefcase, CheckCircle2, Layers } from "lucide-react";
import { apiFetch } from "../../shared/apiClient";
import { PortfolioResponse } from "./types";

interface PortfolioPageProps {
  onNavigate: (path: string) => void;
}

export function PortfolioPage({ onNavigate }: PortfolioPageProps) {
  const query = useQuery({
    queryKey: ["portfolio-summary"],
    queryFn: () => apiFetch<PortfolioResponse>("/api/v1/portfolio"),
  });

  const data = query.data;

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <header>
        <h1 className="text-xl font-semibold text-ink-primary flex items-center gap-2">
          <Briefcase className="w-5 h-5 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />
          <span>Portfolio Overview</span>
        </h1>
        <p className="text-xs text-ink-secondary mt-0.5">
          Cross-project status roll-up strictly scoped to projects you are authorized to access.
        </p>
      </header>

      {query.isLoading && (
        <div className="bg-surface-1 border border-border-hairline rounded p-6 text-sm text-ink-secondary">
          Loading authorized portfolio metrics…
        </div>
      )}

      {data && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 tabular-nums">
            <div className="bg-surface-1 border border-border-hairline rounded p-4">
              <div className="text-xs text-ink-muted">Authorized Projects</div>
              <div className="text-2xl font-mono font-semibold text-ink-primary mt-1">
                {data.total_projects}
              </div>
            </div>
            <div className="bg-surface-1 border border-border-hairline rounded p-4">
              <div className="text-xs text-ink-muted">Active Tickets</div>
              <div className="text-2xl font-mono font-semibold text-ink-primary mt-1">
                {data.total_active_tickets}
              </div>
            </div>
            <div className="bg-surface-1 border border-border-hairline rounded p-4">
              <div className="text-xs text-ink-muted">Blocked</div>
              <div className="text-2xl font-mono font-semibold text-signal-danger mt-1">
                {data.total_blocked_tickets}
              </div>
            </div>
            <div className="bg-surface-1 border border-border-hairline rounded p-4">
              <div className="text-xs text-ink-muted">Overdue</div>
              <div className="text-2xl font-mono font-semibold text-signal-blocked mt-1">
                {data.total_overdue_tickets}
              </div>
            </div>
          </div>

          <div className="bg-surface-1 border border-border-hairline rounded overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-ink-muted border-b border-border-hairline bg-surface-2">
                  <th className="py-2.5 px-3">Project</th>
                  <th className="py-2.5 px-3">Mode</th>
                  <th className="py-2.5 px-3 text-right">Active</th>
                  <th className="py-2.5 px-3 text-right">In Prog</th>
                  <th className="py-2.5 px-3 text-right">Blocked</th>
                  <th className="py-2.5 px-3 text-right">Overdue</th>
                  <th className="py-2.5 px-3">Active Sprint</th>
                  <th className="py-2.5 px-3">Slack</th>
                  <th className="py-2.5 px-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-hairline tabular-nums">
                {data.projects.map((p) => (
                  <tr key={p.project_id} className="hover:bg-surface-2">
                    <td className="py-2.5 px-3">
                      <button
                        type="button"
                        onClick={() => onNavigate(`/p/${p.project_key}/overview`)}
                        className="text-left group"
                      >
                        <div className="font-mono font-semibold text-accent-primary group-hover:underline">
                          {p.project_key}
                        </div>
                        <div className="text-ink-secondary">{p.project_name}</div>
                      </button>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-ink-secondary">
                      {p.sprints_enabled ? "Scrum" : "Kanban"}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono font-medium">
                      {p.total_active_tickets}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono">{p.in_progress_count}</td>
                    <td className="py-2.5 px-3 text-right font-mono">
                      {p.blocked_count > 0 ? (
                        <span className="px-1.5 py-0.5 rounded bg-signal-danger-bg text-signal-danger font-semibold">
                          {p.blocked_count}
                        </span>
                      ) : (
                        "0"
                      )}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono">
                      {p.overdue_count > 0 ? (
                        <span className="text-signal-blocked font-semibold">{p.overdue_count}</span>
                      ) : (
                        "0"
                      )}
                    </td>
                    <td className="py-2.5 px-3">
                      {p.sprints_enabled ? (
                        p.active_sprint_name ? (
                          <div className="space-y-1 min-w-28">
                            <div className="text-ink-primary truncate">{p.active_sprint_name}</div>
                            <div className="h-1.5 rounded bg-surface-3 overflow-hidden">
                              <div
                                className="h-full bg-accent-primary"
                                style={{ width: `${p.active_sprint_progress_pct ?? 0}%` }}
                              />
                            </div>
                          </div>
                        ) : (
                          <span className="text-ink-muted">No active sprint</span>
                        )
                      ) : (
                        <span className="inline-flex items-center gap-1 text-ink-muted">
                          <Layers className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
                          Continuous flow
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 px-3">
                      {p.slack_status === "ACTIVE" ? (
                        <span className="inline-flex items-center gap-1 text-signal-success font-medium">
                          <CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                          Active
                        </span>
                      ) : p.slack_status === "DEGRADED" ? (
                        <span className="inline-flex items-center gap-1 text-signal-danger font-medium">
                          <AlertTriangle className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                          Degraded
                        </span>
                      ) : (
                        <span className="text-ink-muted">Unbound</span>
                      )}
                    </td>
                    <td className="py-2.5 px-3 text-right space-x-2">
                      <button
                        type="button"
                        onClick={() => onNavigate(`/p/${p.project_key}/board`)}
                        className="text-accent-primary hover:underline"
                      >
                        Board
                      </button>
                      <button
                        type="button"
                        onClick={() => onNavigate(`/p/${p.project_key}/reports`)}
                        className="text-ink-secondary hover:text-ink-primary hover:underline"
                      >
                        Reports
                      </button>
                    </td>
                  </tr>
                ))}
                {data.projects.length === 0 && (
                  <tr>
                    <td colSpan={9} className="py-6 text-center text-ink-secondary">
                      No authorized active projects found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
