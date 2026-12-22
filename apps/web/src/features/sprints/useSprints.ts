import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../shared/apiClient";
import { queryKeys } from "../../shared/queryKeys";
import {
  SprintCompletePayload,
  SprintCompleteResponse,
  SprintCreatePayload,
  SprintListResponse,
  SprintProjectOverview,
  SprintRead,
  SprintStartPayload,
  SprintTicketListResponse,
  SprintUpdatePayload,
} from "./sprintTypes";

export function useSprintProjectOverview(projectKey: string) {
  const encKey = encodeURIComponent(projectKey);
  return useQuery({
    queryKey: queryKeys.projects.detail(projectKey),
    queryFn: () => apiFetch<SprintProjectOverview>(`/api/v1/projects/${encKey}/overview`),
  });
}

export function useProjectSprints(projectKey: string, enabled = true, includeArchived = false) {
  const encKey = encodeURIComponent(projectKey);
  return useQuery({
    queryKey: queryKeys.sprints.list(projectKey, includeArchived),
    enabled,
    queryFn: () =>
      apiFetch<SprintListResponse>(
        `/api/v1/projects/${encKey}/sprints?include_archived=${includeArchived}`
      ),
  });
}

export function useBacklogTickets(projectKey: string, enabled = true) {
  const encKey = encodeURIComponent(projectKey);
  return useQuery({
    queryKey: queryKeys.tickets.list(projectKey, { backlog_only: true, limit: 200 }),
    enabled,
    queryFn: () =>
      apiFetch<SprintTicketListResponse>(
        `/api/v1/projects/${encKey}/tickets?backlog_only=true&limit=200`
      ),
  });
}

export function useSprintTickets(projectKey: string, sprintId: string | null, enabled = true) {
  const encKey = encodeURIComponent(projectKey);
  return useQuery({
    queryKey: queryKeys.tickets.list(projectKey, {
      sprint_id: sprintId ?? "__none__",
      limit: 200,
    }),
    enabled: enabled && Boolean(sprintId),
    queryFn: () =>
      apiFetch<SprintTicketListResponse>(
        `/api/v1/projects/${encKey}/tickets?sprint_id=${encodeURIComponent(sprintId ?? "")}&limit=200`
      ),
  });
}

export function useSprintMutations(projectKey: string) {
  const queryClient = useQueryClient();
  const encKey = encodeURIComponent(projectKey);

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: queryKeys.sprints.allForProject(projectKey) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.allForProject(projectKey) });
  };

  const createSprint = useMutation({
    mutationFn: (payload: SprintCreatePayload) =>
      apiFetch<SprintRead>(`/api/v1/projects/${encKey}/sprints`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: invalidateAll,
  });

  const updateSprint = useMutation({
    mutationFn: ({ sprintId, payload }: { sprintId: string; payload: SprintUpdatePayload }) =>
      apiFetch<SprintRead>(
        `/api/v1/projects/${encKey}/sprints/${encodeURIComponent(sprintId)}`,
        {
          method: "PATCH",
          body: JSON.stringify(payload),
        }
      ),
    onSuccess: invalidateAll,
  });

  const startSprint = useMutation({
    mutationFn: ({ sprintId, payload }: { sprintId: string; payload: SprintStartPayload }) =>
      apiFetch<SprintRead>(
        `/api/v1/projects/${encKey}/sprints/${encodeURIComponent(sprintId)}/start`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        }
      ),
    onSuccess: invalidateAll,
  });

  const completeSprint = useMutation({
    mutationFn: ({ sprintId, payload }: { sprintId: string; payload: SprintCompletePayload }) =>
      apiFetch<SprintCompleteResponse>(
        `/api/v1/projects/${encKey}/sprints/${encodeURIComponent(sprintId)}/complete`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        }
      ),
    onSuccess: invalidateAll,
  });

  const cancelSprint = useMutation({
    mutationFn: (sprintId: string) =>
      apiFetch<SprintRead>(
        `/api/v1/projects/${encKey}/sprints/${encodeURIComponent(sprintId)}/cancel`,
        { method: "POST" }
      ),
    onSuccess: invalidateAll,
  });

  const archiveSprint = useMutation({
    mutationFn: (sprintId: string) =>
      apiFetch<SprintRead>(
        `/api/v1/projects/${encKey}/sprints/${encodeURIComponent(sprintId)}/archive`,
        { method: "POST" }
      ),
    onSuccess: invalidateAll,
  });

  const assignTickets = useMutation({
    mutationFn: ({ sprintId, ticketIds }: { sprintId: string; ticketIds: string[] }) =>
      apiFetch<SprintRead>(
        `/api/v1/projects/${encKey}/sprints/${encodeURIComponent(sprintId)}/tickets`,
        {
          method: "POST",
          body: JSON.stringify({ ticket_ids: ticketIds }),
        }
      ),
    onSuccess: invalidateAll,
  });

  const removeTicket = useMutation({
    mutationFn: ({ sprintId, ticketId }: { sprintId: string; ticketId: string }) =>
      apiFetch<SprintRead>(
        `/api/v1/projects/${encKey}/sprints/${encodeURIComponent(sprintId)}/tickets/${encodeURIComponent(ticketId)}`,
        { method: "DELETE" }
      ),
    onSuccess: invalidateAll,
  });

  return {
    createSprint,
    updateSprint,
    startSprint,
    completeSprint,
    cancelSprint,
    archiveSprint,
    assignTickets,
    removeTicket,
  };
}
