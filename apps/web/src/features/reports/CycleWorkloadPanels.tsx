import { AlertOctagon, Clock, Users } from "lucide-react";
import { CycleTimeReportResponse, WorkloadReportResponse } from "./types";

interface CycleWorkloadProps {
  projectKey: string;
  cycleTime: CycleTimeReportResponse | undefined;
  workload: WorkloadReportResponse | undefined;
  sprintsEnabled: boolean;
  onNavigate: (path: string) => void;
}

export function CycleWorkloadPanels({
  projectKey,
  cycleTime,
  workload,
  sprintsEnabled,
  onNavigate,
}: CycleWorkloadProps) {
  const maxWorkload = Math.max(1, ...(workload?.members.map((m) => m.active_tickets) ?? [1]));

  return (
    <div className="space-y-6">
      {cycleTime && (
        <section className="bg-surface-1 border border-border-hairline rounded p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-ink-primary flex items-center gap-2">
                <Clock className="w-4 h-4 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />
                <span>Cycle Time & Status Aging ({cycleTime.window_days}d window)</span>
              </h2>
              <p className="text-xs text-ink-secondary mt-0.5 tabular-nums">
                Completed sample: {cycleTime.sample_size} tickets · Aging alert threshold &ge;{" "}
                {cycleTime.aging_threshold_days} days
              </p>
            </div>
            <div className="flex items-center gap-3 tabular-nums">
              <div className="px-3 py-1.5 rounded bg-surface-2 border border-border-hairline">
                <div className="text-xs text-ink-muted">Median</div>
                <div className="text-sm font-mono font-semibold text-ink-primary">
                  {cycleTime.median_days}d
                </div>
              </div>
              <div className="px-3 py-1.5 rounded bg-surface-2 border border-border-hairline">
                <div className="text-xs text-ink-muted">p85</div>
                <div className="text-sm font-mono font-semibold text-ink-primary">
                  {cycleTime.p85_days}d
                </div>
              </div>
            </div>
          </div>

          {cycleTime.status_buckets.length > 0 && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {cycleTime.status_buckets.map((b) => (
                <div
                  key={b.status_key}
                  className="p-2.5 rounded bg-surface-2 border border-border-hairline tabular-nums"
                >
                  <div className="text-xs font-mono text-ink-muted">{b.status_key}</div>
                  <div className="text-sm font-semibold text-ink-primary mt-0.5">
                    {b.ticket_count} items
                  </div>
                  <div className="text-xs text-ink-secondary">
                    avg {b.avg_days}d · max {b.max_days}d
                  </div>
                </div>
              ))}
            </div>
          )}

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted mb-2">
              Aging Tickets (&ge; {cycleTime.aging_threshold_days} days in status)
            </h3>
            {cycleTime.stuck_tickets.length === 0 ? (
              <p className="text-xs text-ink-secondary">
                No tickets currently exceed the {cycleTime.aging_threshold_days}-day aging threshold.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-ink-muted border-b border-border-hairline">
                      <th className="py-1.5 pr-3">Key</th>
                      <th className="py-1.5 px-3">Title</th>
                      <th className="py-1.5 px-3">Status</th>
                      <th className="py-1.5 px-3">Assignee</th>
                      <th className="py-1.5 pl-3 text-right">Days</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-hairline tabular-nums">
                    {cycleTime.stuck_tickets.map((t) => (
                      <tr key={t.ticket_id} className="hover:bg-surface-2">
                        <td className="py-1.5 pr-3 font-mono">
                          <button
                            type="button"
                            onClick={() => onNavigate(`/p/${projectKey}/tickets/${encodeURIComponent(t.key)}`)}
                            className="text-accent-primary hover:underline font-medium"
                          >
                            {t.key}
                          </button>
                        </td>
                        <td className="py-1.5 px-3 text-ink-primary max-w-md truncate">{t.title}</td>
                        <td className="py-1.5 px-3 font-mono">
                          <span
                            className={`px-1.5 py-0.5 rounded ${
                              t.is_blocked
                                ? "bg-signal-danger-bg text-signal-danger font-semibold"
                                : "bg-surface-2 text-ink-secondary"
                            }`}
                          >
                            {t.status_key}
                          </span>
                        </td>
                        <td className="py-1.5 px-3 text-ink-secondary">{t.assignee_name ?? "Unassigned"}</td>
                        <td className="py-1.5 pl-3 text-right font-mono font-semibold text-signal-blocked">
                          {t.days_in_status}d
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>
      )}

      {workload && (
        <section className="bg-surface-1 border border-border-hairline rounded p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-ink-primary flex items-center gap-2">
                <Users className="w-4 h-4 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />
                <span>Team Workload Distribution</span>
              </h2>
              <p className="text-xs text-ink-secondary mt-0.5 tabular-nums">
                Overload warning at &gt; {workload.overload_ticket_threshold} active tickets
                {sprintsEnabled ? ` or > ${workload.overload_points_threshold} story points` : ""}
              </p>
            </div>
          </div>

          <div className="space-y-2.5">
            {workload.members.map((m) => {
              const widthPct = Math.round((m.active_tickets / maxWorkload) * 100);
              return (
                <div key={m.user_id ?? "unassigned"} className="space-y-1">
                  <div className="flex items-center justify-between text-xs gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="font-medium text-ink-primary truncate">{m.display_name}</span>
                      {m.role && <span className="font-mono text-ink-muted">{m.role}</span>}
                      {m.overloaded && (
                        <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-signal-danger-bg text-signal-danger font-medium">
                          <AlertOctagon className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
                          Overloaded
                        </span>
                      )}
                    </div>
                    <div className="font-mono text-ink-secondary tabular-nums shrink-0">
                      {m.active_tickets} active · {m.blocked_tickets} blocked
                      {sprintsEnabled ? ` · ${m.story_points} pts` : ""}
                    </div>
                  </div>
                  <div className="h-2 rounded bg-surface-2 overflow-hidden">
                    <div
                      className={`h-full rounded ${
                        m.overloaded ? "bg-signal-danger" : "bg-accent-primary"
                      }`}
                      style={{ width: `${Math.max(widthPct, m.active_tickets > 0 ? 4 : 0)}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}
