import { Activity, RefreshCw, RotateCcw } from "lucide-react";
import { useState } from "react";
import { ApiError } from "../../shared/apiClient";
import type { SlackDeliveryRead } from "./slackTypes";

interface SlackDeliveryAuditTableProps {
  deliveries: SlackDeliveryRead[];
  totalCount: number;
  statusFilter: string;
  eventTypeFilter: string;
  canConfigure: boolean;
  isLoading: boolean;
  onStatusFilterChange: (value: string) => void;
  onEventTypeFilterChange: (value: string) => void;
  onRefresh: () => void;
  onRetry: (outboxId: string) => Promise<unknown>;
}

const RETRYABLE_STATES = new Set(["DLQ", "CONFIG_ERROR"]);

function statusBadgeClass(status: string): string {
  switch (status) {
    case "SENT":
      return "bg-surface-2 text-signal-success";
    case "DLQ":
    case "CONFIG_ERROR":
    case "FAILED":
      return "bg-signal-danger-bg text-signal-danger";
    case "RATE_LIMITED":
    case "RETRY":
      return "bg-signal-blocked-bg text-signal-blocked";
    default:
      return "bg-surface-2 text-ink-secondary";
  }
}

export function SlackDeliveryAuditTable({
  deliveries,
  totalCount,
  statusFilter,
  eventTypeFilter,
  canConfigure,
  isLoading,
  onStatusFilterChange,
  onEventTypeFilterChange,
  onRefresh,
  onRetry,
}: SlackDeliveryAuditTableProps) {
  const [retryingId, setRetryingId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleRetry = async (outboxId: string) => {
    setRetryingId(outboxId);
    setNotice(null);
    setErrorMsg(null);
    try {
      await onRetry(outboxId);
      setNotice(`Queued outbox item ${outboxId.slice(0, 8)} for immediate retry.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Retry request failed.");
    } finally {
      setRetryingId(null);
    }
  };

  return (
    <section className="bg-surface-1 border border-border-hairline rounded-md p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-ink-secondary" strokeWidth={1.75} aria-hidden="true" />
            <h2 className="text-sm font-semibold text-ink-primary">
              Slack Delivery Audit Log ({totalCount})
            </h2>
          </div>
          <p className="text-xs text-ink-secondary mt-0.5">
            Track delivery attempts, HTTP status, latency, and replay DLQ or configuration errors.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter delivery status"
            value={statusFilter}
            onChange={(e) => onStatusFilterChange(e.target.value)}
            className="h-8 px-2 text-xs rounded bg-surface-canvas border border-border-strong"
          >
            <option value="">All statuses</option>
            <option value="SENT">SENT</option>
            <option value="RATE_LIMITED">RATE_LIMITED</option>
            <option value="FAILED">FAILED</option>
            <option value="DLQ">DLQ</option>
            <option value="CONFIG_ERROR">CONFIG_ERROR</option>
          </select>
          <select
            aria-label="Filter event type"
            value={eventTypeFilter}
            onChange={(e) => onEventTypeFilterChange(e.target.value)}
            className="h-8 px-2 text-xs font-mono rounded bg-surface-canvas border border-border-strong"
          >
            <option value="">All events</option>
            <option value="ticket.blocked">ticket.blocked</option>
            <option value="ticket.assigned">ticket.assigned</option>
            <option value="ticket.mentioned">ticket.mentioned</option>
            <option value="ticket.status_changed">ticket.status_changed</option>
            <option value="sprint.started">sprint.started</option>
            <option value="sprint.completed">sprint.completed</option>
            <option value="ticket.overdue_digest">ticket.overdue_digest</option>
          </select>
          <button
            type="button"
            onClick={onRefresh}
            className="h-8 px-2.5 rounded text-xs border border-border-strong bg-surface-canvas hover:bg-surface-2 flex items-center gap-1"
          >
            <RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {notice && (
        <div role="status" className="p-2.5 rounded bg-surface-2 border border-border-hairline text-xs text-ink-primary">
          {notice}
        </div>
      )}
      {errorMsg && (
        <div role="alert" className="p-2.5 rounded bg-signal-danger-bg text-signal-danger text-xs">
          {errorMsg}
        </div>
      )}

      <div className="overflow-x-auto border border-border-hairline rounded">
        <table className="w-full text-left text-xs">
          <thead className="bg-surface-2 text-ink-secondary border-b border-border-hairline">
            <tr>
              <th className="py-2 px-3 font-medium">Timestamp</th>
              <th className="py-2 px-3 font-medium">Event</th>
              <th className="py-2 px-3 font-medium">Attempt</th>
              <th className="py-2 px-3 font-medium">Status</th>
              <th className="py-2 px-3 font-medium">Outbox</th>
              <th className="py-2 px-3 font-medium">HTTP</th>
              <th className="py-2 px-3 font-medium">Latency</th>
              <th className="py-2 px-3 font-medium">Error</th>
              <th className="py-2 px-3 font-medium text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-hairline bg-surface-canvas">
            {isLoading ? (
              <tr>
                <td colSpan={9} className="py-6 text-center text-ink-muted">
                  Loading delivery log...
                </td>
              </tr>
            ) : deliveries.length === 0 ? (
              <tr>
                <td colSpan={9} className="py-6 text-center text-ink-muted">
                  No Slack deliveries recorded for this project yet.
                </td>
              </tr>
            ) : (
              deliveries.map((row) => {
                const canRetry =
                  RETRYABLE_STATES.has(row.outbox_status) || RETRYABLE_STATES.has(row.status);
                return (
                  <tr key={row.id}>
                    <td className="py-2 px-3 font-mono whitespace-nowrap text-ink-secondary">
                      {new Date(row.created_at).toLocaleString()}
                    </td>
                    <td className="py-2 px-3 font-mono text-ink-primary">{row.event_type}</td>
                    <td className="py-2 px-3 font-mono tabular-nums">#{row.attempt_number}</td>
                    <td className="py-2 px-3">
                      <span className={`px-1.5 py-0.5 rounded font-mono ${statusBadgeClass(row.status)}`}>
                        {row.status}
                      </span>
                    </td>
                    <td className="py-2 px-3">
                      <span className={`px-1.5 py-0.5 rounded font-mono ${statusBadgeClass(row.outbox_status)}`}>
                        {row.outbox_status}
                      </span>
                    </td>
                    <td className="py-2 px-3 font-mono tabular-nums">
                      {row.http_status ?? "—"}
                    </td>
                    <td className="py-2 px-3 font-mono tabular-nums">
                      {row.latency_ms !== null ? `${row.latency_ms} ms` : "—"}
                    </td>
                    <td className="py-2 px-3 max-w-xs truncate text-ink-secondary" title={row.error_message ?? ""}>
                      {row.error_code ? (
                        <span className="font-mono text-signal-danger">{row.error_code}</span>
                      ) : (
                        "—"
                      )}
                      {row.error_message ? ` — ${row.error_message}` : ""}
                    </td>
                    <td className="py-2 px-3 text-right">
                      {canRetry ? (
                        <button
                          type="button"
                          disabled={!canConfigure || retryingId === row.outbox_id}
                          onClick={() => void handleRetry(row.outbox_id)}
                          aria-label={`Retry delivery ${row.event_type}`}
                          className="h-7 px-2.5 rounded text-xs font-medium bg-accent-primary text-ink-inverse inline-flex items-center gap-1 disabled:opacity-50"
                        >
                          <RotateCcw className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
                          <span>{retryingId === row.outbox_id ? "Retrying..." : "Retry"}</span>
                        </button>
                      ) : (
                        <span className="text-ink-muted">—</span>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
