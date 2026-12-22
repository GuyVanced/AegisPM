import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Check, CheckCheck, Radio } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { apiFetch } from "../../shared/apiClient";
import { isEditableTarget, queryKeys } from "../../shared/queryKeys";
import {
  formatEventLabel,
  InboxDetailPane,
  type MarkAllReadResponse,
  type NotificationItem,
  type NotificationListResponse,
} from "./InboxDetailPane";

export type { NotificationItem, NotificationListResponse } from "./InboxDetailPane";

export interface InboxPageProps {
  onNavigate: (path: string) => void;
}

export function InboxPage({ onNavigate }: InboxPageProps) {
  const queryClient = useQueryClient();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [sseConnected, setSseConnected] = useState(false);

  const inboxQueryKey = [...queryKeys.notifications.inbox, { unreadOnly }] as const;

  const inboxQuery = useQuery({
    queryKey: inboxQueryKey,
    queryFn: () =>
      apiFetch<NotificationListResponse>(
        `/api/v1/notifications?unread_only=${unreadOnly ? "true" : "false"}&limit=50`
      ),
  });

  useEffect(() => {
    if (typeof EventSource === "undefined") return;
    const source = new EventSource("/api/v1/notifications/stream", { withCredentials: true });
    const invalidate = () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.notifications.inbox });
      void queryClient.invalidateQueries({ queryKey: queryKeys.myWork });
    };
    const onConnected = () => setSseConnected(true);
    const onError = () => setSseConnected(false);

    source.addEventListener("connected", onConnected);
    source.addEventListener("notification.created", invalidate);
    source.onmessage = invalidate;
    source.onerror = onError;

    return () => {
      source.removeEventListener("connected", onConnected);
      source.removeEventListener("notification.created", invalidate);
      source.close();
      setSseConnected(false);
    };
  }, [queryClient]);

  const markReadMutation = useMutation({
    mutationFn: (notificationId: string) =>
      apiFetch<NotificationItem>(`/api/v1/notifications/${encodeURIComponent(notificationId)}/read`, {
        method: "POST",
      }),
    onMutate: async (notificationId) => {
      await queryClient.cancelQueries({ queryKey: queryKeys.notifications.inbox });
      const previous = queryClient.getQueryData<NotificationListResponse>(inboxQueryKey);
      if (previous) {
        const nowIso = new Date().toISOString();
        const target = previous.items.find((n) => n.id === notificationId);
        const wasUnread = target !== undefined && target.read_at === null;
        const nextItems = unreadOnly
          ? previous.items.filter((n) => n.id !== notificationId)
          : previous.items.map((n) => (n.id === notificationId ? { ...n, read_at: n.read_at ?? nowIso } : n));
        queryClient.setQueryData<NotificationListResponse>(inboxQueryKey, {
          ...previous,
          items: nextItems,
          unread_count: wasUnread ? Math.max(0, previous.unread_count - 1) : previous.unread_count,
          total_count: unreadOnly && wasUnread ? Math.max(0, previous.total_count - 1) : previous.total_count,
        });
      }
      return { previous };
    },
    onError: (_err, _id, ctx) => {
      if (ctx?.previous) {
        queryClient.setQueryData(inboxQueryKey, ctx.previous);
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.notifications.inbox });
      void queryClient.invalidateQueries({ queryKey: queryKeys.myWork });
    },
  });

  const markAllReadMutation = useMutation({
    mutationFn: () =>
      apiFetch<MarkAllReadResponse>("/api/v1/notifications/read-all", {
        method: "POST",
      }),
    onMutate: async () => {
      await queryClient.cancelQueries({ queryKey: queryKeys.notifications.inbox });
      const previous = queryClient.getQueryData<NotificationListResponse>(inboxQueryKey);
      if (previous) {
        const nowIso = new Date().toISOString();
        queryClient.setQueryData<NotificationListResponse>(inboxQueryKey, {
          ...previous,
          items: unreadOnly ? [] : previous.items.map((n) => ({ ...n, read_at: n.read_at ?? nowIso })),
          unread_count: 0,
          total_count: unreadOnly ? 0 : previous.total_count,
        });
      }
      return { previous };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.previous) {
        queryClient.setQueryData(inboxQueryKey, ctx.previous);
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.notifications.inbox });
      void queryClient.invalidateQueries({ queryKey: queryKeys.myWork });
    },
  });

  const items = useMemo(() => inboxQuery.data?.items ?? [], [inboxQuery.data?.items]);
  const activeItem = items.find((item) => item.id === selectedId) ?? items[0] ?? null;

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (isEditableTarget(e.target) || e.metaKey || e.ctrlKey || e.altKey || items.length === 0) {
        return;
      }
      const key = e.key.toLowerCase();
      const idx = activeItem ? items.findIndex((item) => item.id === activeItem.id) : 0;
      if (key === "j") {
        e.preventDefault();
        const next = items[Math.min(items.length - 1, idx + 1)];
        if (next) setSelectedId(next.id);
      } else if (key === "k") {
        e.preventDefault();
        const prev = items[Math.max(0, idx - 1)];
        if (prev) setSelectedId(prev.id);
      } else if (key === "e" && activeItem && activeItem.read_at === null) {
        e.preventDefault();
        markReadMutation.mutate(activeItem.id);
      } else if (key === "enter" && activeItem?.ticket_key) {
        e.preventDefault();
        onNavigate(`/p/${activeItem.project_key}/tickets/${encodeURIComponent(activeItem.ticket_key)}`);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [items, activeItem, markReadMutation, onNavigate]);

  const unreadCount = inboxQuery.data?.unread_count ?? 0;

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink-primary flex items-center gap-2">
            <span>Inbox</span>
            <span className="font-mono text-xs px-2 py-0.5 rounded bg-accent-primary-soft text-accent-primary">
              {unreadCount} unread
            </span>
          </h1>
          <p className="text-sm text-ink-secondary">
            Mentions, assignments, and ticket updates. Shortcuts: J/K navigate, E mark read, Enter open ticket.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <span
            data-testid="inbox-sse-status"
            className={`inline-flex items-center gap-1.5 text-xs px-2 py-1 rounded border ${
              sseConnected
                ? "border-signal-success bg-signal-success-bg text-signal-success"
                : "border-border-hairline bg-surface-2 text-ink-muted"
            }`}
          >
            <Radio className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
            <span>{sseConnected ? "Live" : "Polling"}</span>
          </span>

          <div className="inline-flex rounded border border-border-strong overflow-hidden text-xs">
            <button
              type="button"
              onClick={() => setUnreadOnly(false)}
              className={`px-2.5 py-1.5 ${
                !unreadOnly ? "bg-accent-primary text-ink-inverse font-medium" : "bg-surface-1 text-ink-secondary"
              }`}
            >
              All
            </button>
            <button
              type="button"
              onClick={() => setUnreadOnly(true)}
              className={`px-2.5 py-1.5 border-l border-border-strong ${
                unreadOnly ? "bg-accent-primary text-ink-inverse font-medium" : "bg-surface-1 text-ink-secondary"
              }`}
            >
              Unread
            </button>
          </div>

          <button
            type="button"
            disabled={unreadCount === 0 || markAllReadMutation.isPending}
            onClick={() => markAllReadMutation.mutate()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium border border-border-strong bg-surface-1 text-ink-primary hover:bg-surface-2 disabled:opacity-50"
          >
            <CheckCheck className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
            <span>Mark All Read</span>
          </button>
        </div>
      </div>

      {inboxQuery.isLoading && (
        <div className="bg-surface-1 border border-border-hairline rounded-md p-6 text-sm text-ink-secondary">
          Loading notifications...
        </div>
      )}

      {inboxQuery.isError && (
        <div
          role="alert"
          className="bg-signal-danger-bg border border-signal-danger rounded-md p-4 text-sm text-signal-danger"
        >
          Unable to load notifications.
        </div>
      )}

      {inboxQuery.data && items.length === 0 && (
        <div className="bg-surface-1 border border-border-hairline rounded-md p-8 text-center space-y-2">
          <Bell className="w-6 h-6 mx-auto text-ink-muted" strokeWidth={1.75} aria-hidden="true" />
          <div className="text-sm font-medium text-ink-primary">
            {unreadOnly ? "All caught up — no unread notifications." : "No notifications yet."}
          </div>
        </div>
      )}

      {items.length > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <ul
            aria-label="Notifications list"
            className="lg:col-span-7 bg-surface-1 border border-border-hairline rounded-md divide-y divide-border-hairline overflow-hidden"
          >
            {items.map((item) => {
              const isSelected = activeItem?.id === item.id;
              const isUnread = item.read_at === null;
              return (
                <li
                  key={item.id}
                  data-testid={`notification-row-${item.id}`}
                  className={`p-3 transition-colors ${isSelected ? "bg-accent-primary-soft" : "hover:bg-surface-2"}`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <button
                      type="button"
                      onClick={() => setSelectedId(item.id)}
                      className="flex-1 text-left space-y-1 min-w-0"
                    >
                      <div className="flex items-center gap-2 flex-wrap">
                        {isUnread && (
                          <span aria-label="Unread" className="w-2 h-2 rounded-full bg-accent-primary shrink-0" />
                        )}
                        <span className="font-mono text-xs px-1.5 py-0.5 rounded bg-surface-2 text-ink-secondary">
                          {item.ticket_key ?? item.project_key}
                        </span>
                        <span className="text-xs text-ink-secondary">{formatEventLabel(item.event_type)}</span>
                      </div>
                      <div
                        className={`text-sm truncate ${isUnread ? "font-semibold text-ink-primary" : "text-ink-secondary"}`}
                      >
                        {item.title}
                      </div>
                      <p className="text-xs text-ink-secondary line-clamp-2">{item.body}</p>
                    </button>

                    {isUnread && (
                      <button
                        type="button"
                        aria-label={`Mark read: ${item.title}`}
                        onClick={() => markReadMutation.mutate(item.id)}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded text-xs border border-border-strong bg-surface-1 text-ink-primary hover:bg-surface-2 shrink-0"
                      >
                        <Check className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                        <span>Mark read</span>
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>

          {activeItem && (
            <InboxDetailPane
              item={activeItem}
              onNavigate={onNavigate}
              onMarkRead={(id) => markReadMutation.mutate(id)}
            />
          )}
        </div>
      )}
    </div>
  );
}
