import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../shared/apiClient";
import { queryKeys } from "../../shared/queryKeys";
import type {
  NotificationRuleItemUpdate,
  NotificationRuleListResponse,
  OutboxRetryResponse,
  SlackBindingCreateRequest,
  SlackBindingListResponse,
  SlackBindingRead,
  SlackBindingUpdateRequest,
  SlackDeliveryListResponse,
  SlackProjectOverview,
  SlackTestRequest,
  SlackTestResponse,
} from "./slackTypes";

export function useSlackProjectOverview(projectKey: string) {
  const encKey = encodeURIComponent(projectKey);
  return useQuery({
    queryKey: queryKeys.projects.detail(projectKey),
    queryFn: () => apiFetch<SlackProjectOverview>(`/api/v1/projects/${encKey}/overview`),
  });
}

export function useSlackBindings(projectKey: string, enabled: boolean) {
  const encKey = encodeURIComponent(projectKey);
  return useQuery({
    queryKey: queryKeys.slack.bindings(projectKey),
    queryFn: () => apiFetch<SlackBindingListResponse>(`/api/v1/projects/${encKey}/slack/bindings`),
    enabled,
    retry: false,
  });
}

export function useSlackRules(projectKey: string, bindingId: string | null, enabled: boolean) {
  const encKey = encodeURIComponent(projectKey);
  return useQuery({
    queryKey: queryKeys.slack.rules(projectKey, bindingId),
    queryFn: () => {
      const qs = bindingId ? `?binding_id=${encodeURIComponent(bindingId)}` : "";
      return apiFetch<NotificationRuleListResponse>(`/api/v1/projects/${encKey}/slack/rules${qs}`);
    },
    enabled: enabled && Boolean(bindingId),
  });
}

export function useSlackDeliveries(
  projectKey: string,
  filters: { status?: string; eventType?: string; limit?: number },
  enabled: boolean
) {
  const encKey = encodeURIComponent(projectKey);
  return useQuery({
    queryKey: queryKeys.slack.deliveries(projectKey, filters),
    queryFn: () => {
      const params = new URLSearchParams();
      if (filters.status) params.set("status", filters.status);
      if (filters.eventType) params.set("event_type", filters.eventType);
      params.set("limit", String(filters.limit ?? 50));
      return apiFetch<SlackDeliveryListResponse>(
        `/api/v1/projects/${encKey}/slack/deliveries?${params.toString()}`
      );
    },
    enabled,
    retry: false,
  });
}

export function useSlackMutations(projectKey: string) {
  const queryClient = useQueryClient();
  const encKey = encodeURIComponent(projectKey);

  const invalidateAll = async () => {
    await queryClient.invalidateQueries({ queryKey: queryKeys.slack.allForProject(projectKey) });
  };

  const createBinding = useMutation({
    mutationFn: (payload: SlackBindingCreateRequest) =>
      apiFetch<SlackBindingRead>(`/api/v1/projects/${encKey}/slack/bindings`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: invalidateAll,
  });

  const updateBinding = useMutation({
    mutationFn: ({ bindingId, payload }: { bindingId: string; payload: SlackBindingUpdateRequest }) =>
      apiFetch<SlackBindingRead>(
        `/api/v1/projects/${encKey}/slack/bindings/${encodeURIComponent(bindingId)}`,
        {
          method: "PATCH",
          body: JSON.stringify(payload),
        }
      ),
    onSuccess: invalidateAll,
  });

  const disableBinding = useMutation({
    mutationFn: (bindingId: string) =>
      apiFetch<void>(`/api/v1/projects/${encKey}/slack/bindings/${encodeURIComponent(bindingId)}`, {
        method: "DELETE",
      }),
    onSuccess: invalidateAll,
  });

  const testBinding = useMutation({
    mutationFn: (payload: SlackTestRequest) =>
      apiFetch<SlackTestResponse>(`/api/v1/projects/${encKey}/slack/test`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: invalidateAll,
  });

  const updateRules = useMutation({
    mutationFn: ({ bindingId, rules }: { bindingId: string; rules: NotificationRuleItemUpdate[] }) =>
      apiFetch<NotificationRuleListResponse>(`/api/v1/projects/${encKey}/slack/rules`, {
        method: "PUT",
        body: JSON.stringify({ binding_id: bindingId, rules }),
      }),
    onSuccess: invalidateAll,
  });

  const retryOutbox = useMutation({
    mutationFn: (outboxId: string) =>
      apiFetch<OutboxRetryResponse>(
        `/api/v1/projects/${encKey}/slack/outbox/${encodeURIComponent(outboxId)}/retry`,
        { method: "POST" }
      ),
    onSuccess: invalidateAll,
  });

  return {
    createBinding,
    updateBinding,
    disableBinding,
    testBinding,
    updateRules,
    retryOutbox,
  };
}
