import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Database,
  HardDrive,
  MessageSquare,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { ApiError, apiFetch } from "../../shared/apiClient";

interface MaintenanceRunRead {
  id: string;
  run_type: string;
  status: string;
  label: string | null;
  artifact_path: string | null;
  size_bytes: number | null;
  started_at: string;
  completed_at: string | null;
}

interface DiagnosticsPayload {
  app_version: string;
  git_sha: string;
  uptime_seconds: number;
  db_status: string;
  db_latency_ms: number;
  schema_revision: string | null;
  worker: {
    status: string;
    last_heartbeat_at: string | null;
    age_seconds: number | null;
  };
  slack: {
    mode: string;
    bot_token_configured: boolean;
    app_token_configured: boolean;
    active_bindings: number;
    degraded_bindings_count: number;
  };
  outbox: {
    pending: number;
    retrying: number;
    dlq: number;
    config_error: number;
    sent_last_24h: number;
  };
  degraded_bindings: Array<{
    project_id: string;
    project_key: string;
    project_name: string;
    slack_channel_id: string;
    slack_channel_name: string;
    status: string;
    last_error: string | null;
  }>;
  storage: {
    path: string;
    total_bytes: number;
    used_bytes: number;
    free_bytes: number;
    used_pct: number;
    status: string;
  };
  last_backup: MaintenanceRunRead | null;
  last_restore_verify: MaintenanceRunRead | null;
  backup_stale: boolean;
  recent_errors: Array<{
    id: string;
    route: string;
    error_type: string;
    message_redacted: string;
    occurrences: number;
    last_request_id: string | null;
    last_seen_at: string;
  }>;
}

function formatBytes(bytes: number): string {
  if (bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const idx = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / 1024 ** idx).toFixed(1)} ${units[idx]}`;
}

interface AdminDiagnosticsPageProps {
  onNavigate: (path: string) => void;
}

export function AdminDiagnosticsPage({ onNavigate }: AdminDiagnosticsPageProps) {
  const query = useQuery({
    queryKey: ["admin-diagnostics"],
    queryFn: () => apiFetch<DiagnosticsPayload>("/api/v1/admin/diagnostics"),
    refetchInterval: 30_000,
  });

  if (query.error instanceof ApiError && query.error.status === 403) {
    return (
      <div className="max-w-lg mx-auto bg-surface-1 border border-border-hairline rounded p-6 space-y-2">
        <div className="flex items-center gap-2 font-semibold text-ink-primary">
          <ShieldAlert className="w-5 h-5 text-signal-danger" strokeWidth={1.75} aria-hidden="true" />
          <h1>Admin Access Required</h1>
        </div>
        <p className="text-sm text-ink-secondary">
          Diagnostics is restricted to ORG_ADMIN and ORG_AUDITOR roles.
        </p>
      </div>
    );
  }

  const d = query.data;

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink-primary flex items-center gap-2">
            <Activity className="w-5 h-5 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />
            <span>System Diagnostics</span>
          </h1>
          <p className="text-xs text-ink-secondary mt-0.5 tabular-nums">
            {d
              ? `Version ${d.app_version} (${d.git_sha}) · Schema ${d.schema_revision ?? "unknown"} · Uptime ${Math.round(d.uptime_seconds)}s`
              : "Loading live operational telemetry…"}
          </p>
        </div>
        <button
          type="button"
          onClick={() => void query.refetch()}
          className="inline-flex items-center gap-1.5 h-8 px-3 rounded text-xs font-medium bg-surface-1 border border-border-strong text-ink-primary hover:bg-surface-2"
        >
          <RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
          Refresh
        </button>
      </header>

      {d && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 tabular-nums">
            <div className="bg-surface-1 border border-border-hairline rounded p-4 space-y-1">
              <div className="text-xs text-ink-muted flex items-center gap-1.5">
                <Database className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                PostgreSQL
              </div>
              <div className="text-base font-semibold text-signal-success flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                {d.db_status.toUpperCase()} ({d.db_latency_ms}ms)
              </div>
              <div className="text-xs font-mono text-ink-secondary truncate">
                Rev: {d.schema_revision ?? "—"}
              </div>
            </div>

            <div className="bg-surface-1 border border-border-hairline rounded p-4 space-y-1">
              <div className="text-xs text-ink-muted">Worker Heartbeat</div>
              <div
                className={`text-base font-semibold ${
                  d.worker.status === "healthy"
                    ? "text-signal-success"
                    : d.worker.status === "stale"
                      ? "text-signal-danger"
                      : "text-signal-blocked"
                }`}
              >
                {d.worker.status.toUpperCase()}
              </div>
              <div className="text-xs font-mono text-ink-secondary">
                {d.worker.age_seconds !== null ? `${d.worker.age_seconds}s ago` : "No heartbeat yet"}
              </div>
            </div>

            <div className="bg-surface-1 border border-border-hairline rounded p-4 space-y-1">
              <div className="text-xs text-ink-muted flex items-center gap-1.5">
                <MessageSquare className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                Slack ({d.slack.mode})
              </div>
              <div className="text-base font-semibold text-ink-primary">
                {d.slack.active_bindings} Active · {d.slack.degraded_bindings_count} Degraded
              </div>
              <div className="text-xs font-mono text-ink-secondary">
                Outbox: {d.outbox.pending} pend · {d.outbox.dlq} DLQ · {d.outbox.sent_last_24h} sent/24h
              </div>
            </div>

            <div className="bg-surface-1 border border-border-hairline rounded p-4 space-y-1.5">
              <div className="text-xs text-ink-muted flex items-center gap-1.5">
                <HardDrive className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                Attachment Storage
              </div>
              <div className="text-base font-semibold text-ink-primary">
                {d.storage.used_pct}% used ({formatBytes(d.storage.free_bytes)} free)
              </div>
              <div className="h-1.5 rounded bg-surface-2 overflow-hidden">
                <div
                  className={`h-full ${
                    d.storage.status === "critical"
                      ? "bg-signal-danger"
                      : d.storage.status === "warning"
                        ? "bg-signal-blocked"
                        : "bg-accent-primary"
                  }`}
                  style={{ width: `${Math.min(100, d.storage.used_pct)}%` }}
                />
              </div>
            </div>
          </div>

          <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="bg-surface-1 border border-border-hairline rounded p-4 space-y-2">
              <h2 className="text-sm font-semibold text-ink-primary">Backup &amp; Restore Health</h2>
              {d.backup_stale && (
                <div className="p-2 rounded bg-signal-blocked-bg text-signal-blocked text-xs flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <span>Last verified backup is missing or older than 26 hours.</span>
                </div>
              )}
              <dl className="text-xs space-y-1.5 tabular-nums">
                <div className="flex justify-between gap-2">
                  <dt className="text-ink-muted">Last Backup:</dt>
                  <dd className="font-mono text-ink-primary">
                    {d.last_backup
                      ? `${d.last_backup.status} · ${d.last_backup.started_at.slice(0, 19).replace("T", " ")} UTC${
                          d.last_backup.size_bytes ? ` (${formatBytes(d.last_backup.size_bytes)})` : ""
                        }`
                      : "Never recorded"}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-ink-muted">Last Restore Drill:</dt>
                  <dd className="font-mono text-ink-primary">
                    {d.last_restore_verify
                      ? `${d.last_restore_verify.status} · ${d.last_restore_verify.started_at.slice(0, 19).replace("T", " ")} UTC`
                      : "Never recorded"}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="bg-surface-1 border border-border-hairline rounded p-4 space-y-2">
              <h2 className="text-sm font-semibold text-ink-primary">
                Degraded Slack Bindings ({d.degraded_bindings.length})
              </h2>
              {d.degraded_bindings.length === 0 ? (
                <p className="text-xs text-ink-secondary">All bound project Slack channels are healthy.</p>
              ) : (
                <ul className="divide-y divide-border-hairline text-xs">
                  {d.degraded_bindings.map((b) => (
                    <li key={b.project_id} className="py-1.5 flex items-center justify-between gap-2">
                      <div>
                        <span className="font-mono font-semibold text-ink-primary">{b.project_key}</span>{" "}
                        <span className="text-ink-secondary">#{b.slack_channel_name || b.slack_channel_id}</span>
                        {b.last_error && (
                          <div className="text-signal-danger font-mono">{b.last_error}</div>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={() => onNavigate(`/p/${b.project_key}/settings/slack`)}
                        className="text-accent-primary hover:underline shrink-0"
                      >
                        Inspect
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          <section className="bg-surface-1 border border-border-hairline rounded p-4 space-y-3">
            <h2 className="text-sm font-semibold text-ink-primary">
              Recent Deduplicated Errors (Top 10)
            </h2>
            {d.recent_errors.length === 0 ? (
              <p className="text-xs text-ink-secondary">Zero unhandled application errors recorded.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-ink-muted border-b border-border-hairline">
                      <th className="py-1.5 pr-3">Route</th>
                      <th className="py-1.5 px-3">Type</th>
                      <th className="py-1.5 px-3">Redacted Message</th>
                      <th className="py-1.5 px-3 text-right">Count</th>
                      <th className="py-1.5 pl-3 text-right">Last Seen (UTC)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-hairline tabular-nums">
                    {d.recent_errors.map((err) => (
                      <tr key={err.id}>
                        <td className="py-1.5 pr-3 font-mono text-ink-primary">{err.route}</td>
                        <td className="py-1.5 px-3 font-mono text-signal-danger">{err.error_type}</td>
                        <td className="py-1.5 px-3 font-mono text-ink-secondary max-w-md truncate">
                          {err.message_redacted}
                        </td>
                        <td className="py-1.5 px-3 text-right font-mono font-semibold">{err.occurrences}</td>
                        <td className="py-1.5 pl-3 text-right font-mono text-ink-muted">
                          {err.last_seen_at.slice(0, 19).replace("T", " ")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
