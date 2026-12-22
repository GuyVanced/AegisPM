import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { queryKeys } from "./queryKeys";

export type ProjectEventStatus = "connecting" | "connected" | "disconnected";

export interface ProjectEventEnvelope {
  event?: string;
  action?: string;
  project_id?: string;
  project_key?: string;
  ticket_key?: string;
  ticket_keys?: string[];
  sprint_id?: string;
  version?: number;
  actor_id?: string;
}

const PROJECT_SSE_EVENTS = [
  "ticket.created",
  "ticket.updated",
  "ticket.transitioned",
  "ticket.deleted",
  "ticket.bulk_mutated",
  "ticket.reordered",
  "ticket.changed",
  "sprint.created",
  "sprint.updated",
  "sprint.started",
  "sprint.completed",
  "sprint.archived",
  "sprint.scope_changed",
] as const;

export interface UseProjectEventsOptions {
  projectKey: string;
  currentUserId?: string | null;
  enabled?: boolean;
  onEvent?: (envelope: ProjectEventEnvelope) => void;
}

export interface UseProjectEventsResult {
  status: ProjectEventStatus;
  isOffline: boolean;
  lastEventAt: number | null;
}

function findCachedTicketVersion(
  queryClient: ReturnType<typeof useQueryClient>,
  projectKey: string,
  ticketKey: string
): number | null {
  const direct = queryClient.getQueryData<{ version?: number }>(queryKeys.tickets.byKey(ticketKey));
  if (typeof direct?.version === "number") return direct.version;

  const listEntries = queryClient.getQueriesData<{ items?: Array<{ key?: string; version?: number }> }>({
    queryKey: queryKeys.tickets.allForProject(projectKey),
  });
  for (const [, data] of listEntries) {
    const match = data?.items?.find((item) => item.key === ticketKey);
    if (typeof match?.version === "number") return match.version;
  }
  return null;
}

export function useProjectEvents({
  projectKey,
  currentUserId = null,
  enabled = true,
  onEvent,
}: UseProjectEventsOptions): UseProjectEventsResult {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<ProjectEventStatus>(() =>
    typeof EventSource === "undefined" ? "connected" : "connecting"
  );
  const [isBrowserOffline, setIsBrowserOffline] = useState<boolean>(() =>
    typeof navigator !== "undefined" ? navigator.onLine === false : false
  );
  const [lastEventAt, setLastEventAt] = useState<number | null>(null);
  const wasDisconnectedRef = useRef(false);
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  useEffect(() => {
    const handleOnline = () => {
      setIsBrowserOffline(false);
      if (enabled && projectKey) {
        void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.allForProject(projectKey) });
        void queryClient.invalidateQueries({ queryKey: queryKeys.sprints.allForProject(projectKey) });
      }
    };
    const handleOffline = () => setIsBrowserOffline(true);
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, [enabled, projectKey, queryClient]);

  useEffect(() => {
    if (!enabled || !projectKey || typeof EventSource === "undefined") {
      return;
    }

    setStatus("connecting");
    wasDisconnectedRef.current = false;
    const url = `/api/v1/projects/${encodeURIComponent(projectKey)}/events/stream`;
    const source = new EventSource(url, { withCredentials: true });

    const invalidateForEnvelope = (envelope: ProjectEventEnvelope) => {
      if (envelope.actor_id && currentUserId && envelope.actor_id === currentUserId) {
        if (envelope.ticket_key && typeof envelope.version === "number") {
          const cachedVersion = findCachedTicketVersion(queryClient, projectKey, envelope.ticket_key);
          if (cachedVersion !== null && envelope.version <= cachedVersion) {
            return;
          }
        } else {
          return;
        }
      }

      setLastEventAt(Date.now());
      onEventRef.current?.(envelope);

      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.allForProject(projectKey) });

      const keysToRefresh = new Set<string>();
      if (envelope.ticket_key) keysToRefresh.add(envelope.ticket_key);
      if (Array.isArray(envelope.ticket_keys)) {
        for (const k of envelope.ticket_keys) {
          if (typeof k === "string" && k.length > 0) keysToRefresh.add(k);
        }
      }
      for (const tKey of keysToRefresh) {
        void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.byKey(tKey) });
        void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.detail(projectKey, tKey) });
      }

      if (envelope.sprint_id || envelope.event?.startsWith("sprint.")) {
        void queryClient.invalidateQueries({ queryKey: queryKeys.sprints.allForProject(projectKey) });
      }
    };

    const handleFrame = (eventName: string) => (ev: Event) => {
      const msg = ev as MessageEvent<string>;
      let parsed: ProjectEventEnvelope = { event: eventName };
      if (typeof msg.data === "string" && msg.data.length > 0) {
        try {
          const data = JSON.parse(msg.data) as ProjectEventEnvelope;
          parsed = { event: eventName, ...data };
        } catch {
          parsed = { event: eventName };
        }
      }
      invalidateForEnvelope(parsed);
    };

    const onConnected = () => {
      const reconnecting = wasDisconnectedRef.current;
      wasDisconnectedRef.current = false;
      setStatus("connected");
      if (reconnecting) {
        void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.allForProject(projectKey) });
        void queryClient.invalidateQueries({ queryKey: queryKeys.sprints.allForProject(projectKey) });
        void queryClient.invalidateQueries({ queryKey: queryKeys.projects.detail(projectKey) });
      }
    };

    const onError = () => {
      wasDisconnectedRef.current = true;
      setStatus("disconnected");
    };

    source.addEventListener("connected", onConnected);
    const listeners = PROJECT_SSE_EVENTS.map((name) => {
      const fn = handleFrame(name);
      source.addEventListener(name, fn);
      return [name, fn] as const;
    });
    source.onmessage = handleFrame("ticket.changed");
    source.onerror = onError;

    return () => {
      source.removeEventListener("connected", onConnected);
      for (const [name, fn] of listeners) {
        source.removeEventListener(name, fn);
      }
      source.close();
    };
  }, [enabled, projectKey, currentUserId, queryClient]);

  return {
    status,
    isOffline: isBrowserOffline || status === "disconnected",
    lastEventAt,
  };
}
