import { AlertOctagon, AlertTriangle, Clock, Eye, PanelRightOpen } from "lucide-react";

export interface MyWorkTicketItem {
  id: string;
  key: string;
  project_id: string;
  project_key: string;
  project_name: string;
  type: string;
  title: string;
  status_key: string;
  priority: string;
  assignee_id: string | null;
  due_date: string | null;
  is_overdue: boolean;
  blocker_reason: string | null;
  updated_at: string;
  is_watching: boolean;
}

export interface MyWorkSummary {
  urgent_or_blocked_count: number;
  assigned_active_count: number;
  watched_count: number;
  overdue_count: number;
  unread_mentions_count: number;
  unread_notifications_count: number;
}

export interface MyWorkResponse {
  urgent_or_blocked: MyWorkTicketItem[];
  assigned_active: MyWorkTicketItem[];
  watched: MyWorkTicketItem[];
  summary: MyWorkSummary;
}

function priorityTone(priority: string): string {
  if (priority === "URGENT") return "bg-signal-danger-bg text-signal-danger";
  if (priority === "HIGH") return "bg-signal-blocked-bg text-signal-blocked";
  if (priority === "MEDIUM") return "bg-accent-primary-soft text-accent-primary";
  return "bg-surface-2 text-ink-secondary";
}

function statusTone(statusKey: string): string {
  if (statusKey === "BLOCKED") return "bg-signal-blocked-bg text-signal-blocked";
  if (statusKey === "IN_REVIEW" || statusKey === "QA_VERIFY") return "bg-signal-review-bg text-signal-review";
  if (statusKey === "DONE") return "bg-signal-success-bg text-signal-success";
  return "bg-surface-2 text-ink-secondary";
}

export interface TicketBandProps {
  id: string;
  title: string;
  description: string;
  emptyText: string;
  items: MyWorkTicketItem[];
  accentIcon: "urgent" | "assigned" | "watching";
  onNavigate: (path: string) => void;
}

export function MyWorkBand({
  id,
  title,
  description,
  emptyText,
  items,
  accentIcon,
  onNavigate,
}: TicketBandProps) {
  return (
    <section
      aria-labelledby={`band-${id}`}
      data-testid={`my-work-band-${id}`}
      className="bg-surface-1 border border-border-hairline rounded-md overflow-hidden"
    >
      <div className="px-4 py-3 border-b border-border-hairline flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {accentIcon === "urgent" && (
            <AlertOctagon className="w-4 h-4 text-signal-blocked shrink-0" strokeWidth={1.75} aria-hidden="true" />
          )}
          {accentIcon === "assigned" && (
            <Clock className="w-4 h-4 text-accent-primary shrink-0" strokeWidth={1.75} aria-hidden="true" />
          )}
          {accentIcon === "watching" && (
            <Eye className="w-4 h-4 text-signal-review shrink-0" strokeWidth={1.75} aria-hidden="true" />
          )}
          <div>
            <h2 id={`band-${id}`} className="text-sm font-semibold text-ink-primary">
              {title}
            </h2>
            <p className="text-xs text-ink-muted">{description}</p>
          </div>
        </div>
        <span className="font-mono text-xs px-2 py-0.5 rounded bg-surface-2 text-ink-secondary">
          {items.length}
        </span>
      </div>

      {items.length === 0 ? (
        <div className="px-4 py-5 text-xs text-ink-muted">{emptyText}</div>
      ) : (
        <ul className="divide-y divide-border-hairline">
          {items.map((item) => (
            <li key={item.id} className="px-4 py-2.5 hover:bg-surface-2 transition-colors">
              <div className="flex items-start justify-between gap-3">
                <button
                  type="button"
                  onClick={() => onNavigate(`/p/${item.project_key}/tickets/${encodeURIComponent(item.key)}`)}
                  className="flex-1 text-left space-y-1 min-w-0"
                >
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono text-xs font-medium text-accent-primary">{item.key}</span>
                    <span className="font-mono text-xs px-1.5 py-0.5 rounded bg-surface-2 text-ink-secondary">
                      {item.project_key}
                    </span>
                    <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${statusTone(item.status_key)}`}>
                      {item.status_key}
                    </span>
                    <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${priorityTone(item.priority)}`}>
                      {item.priority}
                    </span>
                    {item.is_overdue && (
                      <span className="inline-flex items-center gap-1 text-xs px-1.5 py-0.5 rounded bg-signal-danger-bg text-signal-danger font-medium">
                        <AlertTriangle className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
                        Overdue
                      </span>
                    )}
                    {item.due_date && (
                      <span className="font-mono text-xs text-ink-muted">Due {item.due_date}</span>
                    )}
                  </div>
                  <div className="text-sm font-medium text-ink-primary truncate">{item.title}</div>
                  {item.blocker_reason && (
                    <div className="text-xs text-signal-blocked bg-signal-blocked-bg px-2 py-1 rounded">
                      Blocker: {item.blocker_reason}
                    </div>
                  )}
                </button>
                <button
                  type="button"
                  aria-label={`Preview ${item.key} in drawer`}
                  onClick={() => onNavigate(`/my-work?ticket=${encodeURIComponent(item.key)}`)}
                  className="p-1.5 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-3 shrink-0"
                >
                  <PanelRightOpen className="w-4 h-4" strokeWidth={1.75} />
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
