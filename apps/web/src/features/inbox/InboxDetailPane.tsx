import { ArrowUpRight, Check } from "lucide-react";

export interface NotificationItem {
  id: string;
  user_id: string;
  project_id: string;
  project_key: string;
  ticket_id: string | null;
  ticket_key: string | null;
  event_type: string;
  title: string;
  body: string;
  read_at: string | null;
  created_at: string;
}

export interface NotificationListResponse {
  items: NotificationItem[];
  unread_count: number;
  total_count: number;
  next_cursor: string | null;
}

export interface MarkAllReadResponse {
  marked_count: number;
  unread_count: number;
}

export function formatEventLabel(eventType: string): string {
  return eventType.replaceAll("_", " ").replaceAll(".", " ");
}

interface InboxDetailPaneProps {
  item: NotificationItem;
  onNavigate: (path: string) => void;
  onMarkRead: (id: string) => void;
}

export function InboxDetailPane({ item, onNavigate, onMarkRead }: InboxDetailPaneProps) {
  return (
    <aside
      aria-label="Notification detail"
      className="lg:col-span-5 bg-surface-1 border border-border-hairline rounded-md p-4 space-y-3 self-start"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-xs px-2 py-0.5 rounded bg-surface-2 text-ink-secondary">
          {item.project_key}
          {item.ticket_key ? ` / ${item.ticket_key}` : ""}
        </span>
        <span className="text-xs text-ink-muted">{new Date(item.created_at).toLocaleString()}</span>
      </div>
      <h2 className="text-base font-semibold text-ink-primary">{item.title}</h2>
      <p className="text-sm text-ink-secondary whitespace-pre-wrap">{item.body}</p>
      <div className="flex items-center gap-2 pt-2 border-t border-border-hairline">
        {item.ticket_key && (
          <button
            type="button"
            onClick={() =>
              onNavigate(`/p/${item.project_key}/tickets/${encodeURIComponent(item.ticket_key ?? "")}`)
            }
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover"
          >
            <span>Open {item.ticket_key}</span>
            <ArrowUpRight className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
          </button>
        )}
        {item.read_at === null && (
          <button
            type="button"
            onClick={() => onMarkRead(item.id)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs border border-border-strong bg-surface-1 text-ink-primary hover:bg-surface-2"
          >
            <Check className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
            <span>Mark read</span>
          </button>
        )}
      </div>
    </aside>
  );
}
