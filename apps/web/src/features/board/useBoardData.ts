import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo } from "react";
import { ApiError, apiFetch } from "../../shared/apiClient";
import { queryKeys, type TicketFilterParams } from "../../shared/queryKeys";
import {
  type BoardMember,
  type BoardOverviewSummary,
  type BoardSprintListResponse,
  type BoardTicket,
  type BoardTicketListResponse,
  type BoardTicketUpdatePayload,
  type BoardTransitionInput,
  reorderBoardColumnItems,
} from "./boardTypes";

export interface UseBoardDataParams {
  projectKey: string;
  selectedSprintScope: string;
  searchQuery: string;
  onTransitionSuccess?: (ticket: BoardTicket, targetStatus: string) => void;
  onTransitionGuardRequired?: (ticket: BoardTicket, targetStatus: string, errorCode: string) => void;
  onMutationError?: (err: unknown, fallback: string) => void;
  onReorderSuccess?: (ticketKey: string) => void;
}

export interface TransitionMoveInput {
  ticket: BoardTicket;
  payload: BoardTransitionInput;
}

export interface ReorderMoveInput {
  ticket: BoardTicket;
  targetIndex: number;
  body: BoardTicketUpdatePayload;
}

const GUARD_ERROR_CODES = new Set([
  "BLOCKER_REASON_REQUIRED",
  "RESOLUTION_REQUIRED",
  "REASON_REQUIRED",
  "UNFINISHED_SUBTASKS",
]);

export function useBoardData({
  projectKey,
  selectedSprintScope,
  searchQuery,
  onTransitionSuccess,
  onTransitionGuardRequired,
  onMutationError,
  onReorderSuccess,
}: UseBoardDataParams) {
  const queryClient = useQueryClient();
  const encKey = encodeURIComponent(projectKey);

  const overviewQuery = useQuery({
    queryKey: queryKeys.projects.detail(projectKey),
    queryFn: () => apiFetch<BoardOverviewSummary>(`/api/v1/projects/${encKey}/overview`),
  });

  const sprintsEnabled = overviewQuery.data?.project.sprints_enabled ?? false;

  const membersQuery = useQuery({
    queryKey: queryKeys.projects.members(projectKey),
    queryFn: () => apiFetch<BoardMember[]>(`/api/v1/projects/${encKey}/members`),
    enabled: !overviewQuery.isError,
  });

  const sprintsQuery = useQuery({
    queryKey: queryKeys.sprints.list(projectKey, false),
    queryFn: () => apiFetch<BoardSprintListResponse>(`/api/v1/projects/${encKey}/sprints`),
    enabled: Boolean(overviewQuery.data?.project.sprints_enabled),
  });

  const activeSprint = useMemo(
    () => (sprintsQuery.data?.items ?? []).find((s) => s.status === "ACTIVE") ?? null,
    [sprintsQuery.data?.items]
  );

  const effectiveSprintId = useMemo(() => {
    if (!sprintsEnabled) return undefined;
    if (selectedSprintScope === "ALL") return undefined;
    if (selectedSprintScope === "ACTIVE") return activeSprint?.id;
    return selectedSprintScope || undefined;
  }, [sprintsEnabled, selectedSprintScope, activeSprint]);

  const filters = useMemo<TicketFilterParams>(() => {
    const f: TicketFilterParams = { sort: "rank", order: "asc", limit: 100 };
    if (effectiveSprintId) f.sprint_id = effectiveSprintId;
    if (searchQuery.trim()) f.q = searchQuery.trim();
    return f;
  }, [effectiveSprintId, searchQuery]);

  const listQueryKey = useMemo(() => queryKeys.tickets.list(projectKey, filters), [projectKey, filters]);

  const ticketsReady =
    overviewQuery.isSuccess &&
    (!sprintsEnabled || selectedSprintScope !== "ACTIVE" || !sprintsQuery.isPending);

  const ticketsQuery = useQuery({
    queryKey: listQueryKey,
    queryFn: () => {
      const params = new URLSearchParams();
      params.set("sort", "rank");
      params.set("order", "asc");
      params.set("limit", "100");
      if (effectiveSprintId) params.set("sprint_id", effectiveSprintId);
      if (searchQuery.trim()) params.set("q", searchQuery.trim());
      return apiFetch<BoardTicketListResponse>(`/api/v1/projects/${encKey}/tickets?${params.toString()}`);
    },
    enabled: ticketsReady,
  });

  const transitionMutation = useMutation({
    mutationFn: ({ ticket, payload }: TransitionMoveInput) =>
      apiFetch<BoardTicket>(`/api/v1/tickets/${encodeURIComponent(ticket.key)}/transition`, {
        method: "POST",
        headers: { "If-Match": `W/"${ticket.version}"` },
        body: JSON.stringify({ ...payload, version: ticket.version }),
      }),
    onMutate: async ({ ticket, payload }) => {
      await queryClient.cancelQueries({ queryKey: listQueryKey });
      const previous = queryClient.getQueryData<BoardTicketListResponse>(listQueryKey);
      if (previous) {
        queryClient.setQueryData<BoardTicketListResponse>(listQueryKey, {
          ...previous,
          items: previous.items.map((it) =>
            it.id === ticket.id
              ? {
                  ...it,
                  status_key: payload.to_status,
                  blocker_reason: payload.blocker_reason ?? (payload.to_status === "BLOCKED" ? it.blocker_reason : null),
                  resolution: payload.resolution ?? it.resolution,
                }
              : it
          ),
        });
      }
      return { previous };
    },
    onError: (err, vars, ctx) => {
      if (ctx?.previous) {
        queryClient.setQueryData<BoardTicketListResponse>(listQueryKey, ctx.previous);
      }
      if (err instanceof ApiError && GUARD_ERROR_CODES.has(err.errorCode) && onTransitionGuardRequired) {
        onTransitionGuardRequired(vars.ticket, vars.payload.to_status, err.errorCode);
        return;
      }
      onMutationError?.(err, `Failed to move ${vars.ticket.key} to ${vars.payload.to_status}.`);
    },
    onSuccess: (_data, vars) => {
      onTransitionSuccess?.(vars.ticket, vars.payload.to_status);
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.allForProject(projectKey) });
      if (sprintsEnabled) {
        void queryClient.invalidateQueries({ queryKey: queryKeys.sprints.allForProject(projectKey) });
      }
    },
  });

  const reorderMutation = useMutation({
    mutationFn: ({ ticket, body }: ReorderMoveInput) =>
      apiFetch<BoardTicket>(`/api/v1/tickets/${encodeURIComponent(ticket.key)}`, {
        method: "PATCH",
        headers: { "If-Match": `W/"${ticket.version}"` },
        body: JSON.stringify({ version: ticket.version, ...body }),
      }),
    onMutate: async ({ ticket, targetIndex }) => {
      await queryClient.cancelQueries({ queryKey: listQueryKey });
      const previous = queryClient.getQueryData<BoardTicketListResponse>(listQueryKey);
      if (previous) {
        queryClient.setQueryData<BoardTicketListResponse>(listQueryKey, {
          ...previous,
          items: reorderBoardColumnItems(previous.items, ticket.key, ticket.status_key, targetIndex),
        });
      }
      return { previous };
    },
    onError: (err, vars, ctx) => {
      if (ctx?.previous) {
        queryClient.setQueryData<BoardTicketListResponse>(listQueryKey, ctx.previous);
      }
      onMutationError?.(err, `Failed to reorder ${vars.ticket.key}.`);
    },
    onSuccess: (_data, vars) => {
      onReorderSuccess?.(vars.ticket.key);
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.allForProject(projectKey) });
    },
  });

  return {
    overviewQuery,
    membersQuery,
    sprintsQuery,
    ticketsQuery,
    activeSprint,
    sprintsEnabled,
    transitionMutation,
    reorderMutation,
  };
}
