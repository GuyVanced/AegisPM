import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { apiFetch } from "../../shared/apiClient";
import { queryKeys } from "../../shared/queryKeys";
import {
  formatMutationError,
  ProjectMemberItem,
  ProjectOverviewSummary,
  TicketUpdatePayload,
} from "./backlogFilters";
import {
  AllowedTransitionsResponse,
  AttachmentListResponse,
  AttachmentRead,
  CommentListResponse,
  CommentRead,
  isVersionConflictError,
  TicketActivityListResponse,
  TicketConflictState,
  TicketDetailResponse,
  TicketLinkCreateRequest,
  TicketLinkListResponse,
  TicketLinkRead,
  TicketTransitionResponse,
  TicketWatcherListResponse,
  TransitionInput,
  WatchToggleResponse,
} from "./ticketDetailTypes";

export function useTicketDetail(ticketKey: string, projectKey?: string | null) {
  const queryClient = useQueryClient();
  const encKey = encodeURIComponent(ticketKey);

  const [titleDraft, setTitleDraft] = useState("");
  const [descDraft, setDescDraft] = useState("");
  const [conflict, setConflict] = useState<TicketConflictState | null>(null);
  const [mutationError, setMutationError] = useState<string | null>(null);
  const lastSyncedRef = useRef<string | null>(null);

  const ticketQuery = useQuery({
    queryKey: queryKeys.tickets.byKey(ticketKey),
    queryFn: () => apiFetch<TicketDetailResponse>(`/api/v1/tickets/${encKey}`),
  });
  const ticket = ticketQuery.data;
  const resolvedProjectKey = ticket?.project_key ?? projectKey ?? "";
  const encProj = encodeURIComponent(resolvedProjectKey);

  const overviewQuery = useQuery({
    queryKey: queryKeys.projects.detail(resolvedProjectKey),
    queryFn: () => apiFetch<ProjectOverviewSummary>(`/api/v1/projects/${encProj}/overview`),
    enabled: Boolean(resolvedProjectKey),
  });
  const membersQuery = useQuery({
    queryKey: queryKeys.projects.members(resolvedProjectKey),
    queryFn: () => apiFetch<ProjectMemberItem[]>(`/api/v1/projects/${encProj}/members`),
    enabled: Boolean(resolvedProjectKey),
  });
  const transitionsQuery = useQuery({
    queryKey: queryKeys.tickets.transitions(ticketKey),
    queryFn: () => apiFetch<AllowedTransitionsResponse>(`/api/v1/tickets/${encKey}/transitions`),
    enabled: Boolean(ticket),
  });
  const linksQuery = useQuery({
    queryKey: queryKeys.tickets.links(ticketKey),
    queryFn: () => apiFetch<TicketLinkListResponse>(`/api/v1/tickets/${encKey}/links`),
    enabled: Boolean(ticket),
  });
  const watchersQuery = useQuery({
    queryKey: queryKeys.tickets.watchers(ticketKey),
    queryFn: () => apiFetch<TicketWatcherListResponse>(`/api/v1/tickets/${encKey}/watchers`),
    enabled: Boolean(ticket),
  });
  const commentsQuery = useQuery({
    queryKey: queryKeys.tickets.comments(ticketKey),
    queryFn: () => apiFetch<CommentListResponse>(`/api/v1/tickets/${encKey}/comments`),
    enabled: Boolean(ticket),
  });
  const activityQuery = useQuery({
    queryKey: queryKeys.tickets.activity(ticketKey),
    queryFn: () => apiFetch<TicketActivityListResponse>(`/api/v1/tickets/${encKey}/activity`),
    enabled: Boolean(ticket),
  });
  const attachmentsQuery = useQuery({
    queryKey: queryKeys.tickets.attachments(ticketKey),
    queryFn: () => apiFetch<AttachmentListResponse>(`/api/v1/tickets/${encKey}/attachments`),
    enabled: Boolean(ticket),
  });

  useEffect(() => {
    if (!ticket || conflict) return;
    const syncStamp = `${ticket.key}:${ticket.version}`;
    if (lastSyncedRef.current !== syncStamp) {
      lastSyncedRef.current = syncStamp;
      setTitleDraft(ticket.title);
      setDescDraft(ticket.description_md);
    }
  }, [ticket, conflict]);

  const invalidateTicketAndProject = () => {
    void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.activity(ticketKey) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.transitions(ticketKey) });
    if (resolvedProjectKey) {
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.allForProject(resolvedProjectKey) });
    }
  };

  const patchMutation = useMutation({
    mutationFn: ({ version, payload }: { version: number; payload: TicketUpdatePayload }) =>
      apiFetch<TicketDetailResponse>(`/api/v1/tickets/${encKey}`, {
        method: "PATCH",
        headers: { "If-Match": `W/"${version}"` },
        body: JSON.stringify({ ...payload, version }),
      }),
    onSuccess: (updated) => {
      setConflict(null);
      setMutationError(null);
      lastSyncedRef.current = `${updated.key}:${updated.version}`;
      setTitleDraft(updated.title);
      setDescDraft(updated.description_md);
      queryClient.setQueryData<TicketDetailResponse>(queryKeys.tickets.byKey(ticketKey), updated);
      invalidateTicketAndProject();
    },
    onError: (err, vars) => {
      if (isVersionConflictError(err)) {
        setMutationError(null);
        setConflict({
          attemptedVersion: vars.version,
          pendingPayload: vars.payload,
          localDraft: { title: titleDraft, description_md: descDraft },
          serverState: err.latestServerState,
          detail: err.detail,
        });
        return;
      }
      setMutationError(formatMutationError(err, "Failed to update ticket."));
    },
  });

  const transitionMutation = useMutation({
    mutationFn: ({ version, payload }: { version: number; payload: TransitionInput }) =>
      apiFetch<TicketTransitionResponse>(`/api/v1/tickets/${encKey}/transition`, {
        method: "POST",
        headers: { "If-Match": `W/"${version}"` },
        body: JSON.stringify({ ...payload, version }),
      }),
    onSuccess: (updated) => {
      setConflict(null);
      setMutationError(null);
      lastSyncedRef.current = `${updated.key}:${updated.version}`;
      queryClient.setQueryData<TicketDetailResponse>(queryKeys.tickets.byKey(ticketKey), updated);
      invalidateTicketAndProject();
    },
    onError: (err) => setMutationError(formatMutationError(err, "Failed to transition ticket.")),
  });

  const createSubtaskMutation = useMutation({
    mutationFn: (title: string) =>
      apiFetch<TicketDetailResponse>(`/api/v1/tickets/${encKey}/subtasks`, {
        method: "POST",
        body: JSON.stringify({ title }),
      }),
    onSuccess: () => {
      setMutationError(null);
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.byKey(ticketKey) });
      invalidateTicketAndProject();
    },
    onError: (err) => setMutationError(formatMutationError(err, "Failed to create subtask.")),
  });

  const createLinkMutation = useMutation({
    mutationFn: (payload: TicketLinkCreateRequest) =>
      apiFetch<TicketLinkRead>(`/api/v1/tickets/${encKey}/links`, { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => {
      setMutationError(null);
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.links(ticketKey) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.activity(ticketKey) });
    },
    onError: (err) => setMutationError(formatMutationError(err, "Failed to create ticket link.")),
  });

  const deleteLinkMutation = useMutation({
    mutationFn: (linkId: string) =>
      apiFetch<void>(`/api/v1/tickets/${encKey}/links/${encodeURIComponent(linkId)}`, { method: "DELETE" }),
    onSuccess: () => {
      setMutationError(null);
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.links(ticketKey) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.activity(ticketKey) });
    },
    onError: (err) => setMutationError(formatMutationError(err, "Failed to remove ticket link.")),
  });

  const toggleWatchMutation = useMutation({
    mutationFn: (watching: boolean) =>
      apiFetch<WatchToggleResponse>(`/api/v1/tickets/${encKey}/watch`, { method: watching ? "POST" : "DELETE" }),
    onSuccess: () => {
      setMutationError(null);
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.watchers(ticketKey) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.byKey(ticketKey) });
    },
    onError: (err) => setMutationError(formatMutationError(err, "Failed to update watcher status.")),
  });

  const createCommentMutation = useMutation({
    mutationFn: (bodyMd: string) =>
      apiFetch<CommentRead>(`/api/v1/tickets/${encKey}/comments`, { method: "POST", body: JSON.stringify({ body_md: bodyMd }) }),
    onSuccess: () => {
      setMutationError(null);
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.comments(ticketKey) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.activity(ticketKey) });
    },
    onError: (err) => setMutationError(formatMutationError(err, "Failed to post comment.")),
  });

  const updateCommentMutation = useMutation({
    mutationFn: ({ id, bodyMd }: { id: string; bodyMd: string }) =>
      apiFetch<CommentRead>(`/api/v1/tickets/${encKey}/comments/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: JSON.stringify({ body_md: bodyMd }),
      }),
    onSuccess: () => {
      setMutationError(null);
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.comments(ticketKey) });
    },
    onError: (err) => setMutationError(formatMutationError(err, "Failed to update comment.")),
  });

  const deleteCommentMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<void>(`/api/v1/tickets/${encKey}/comments/${encodeURIComponent(id)}`, { method: "DELETE" }),
    onSuccess: () => {
      setMutationError(null);
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.comments(ticketKey) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.activity(ticketKey) });
    },
    onError: (err) => setMutationError(formatMutationError(err, "Failed to delete comment.")),
  });

  const uploadAttachmentMutation = useMutation({
    mutationFn: (file: File) => {
      const formData = new FormData();
      formData.append("file", file);
      return apiFetch<AttachmentRead>(`/api/v1/tickets/${encKey}/attachments`, { method: "POST", body: formData });
    },
    onSuccess: () => {
      setMutationError(null);
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.attachments(ticketKey) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.activity(ticketKey) });
    },
    onError: (err) => setMutationError(formatMutationError(err, "Failed to upload attachment.")),
  });

  const deleteAttachmentMutation = useMutation({
    mutationFn: (attachmentId: string) =>
      apiFetch<void>(`/api/v1/attachments/${encodeURIComponent(attachmentId)}`, { method: "DELETE" }),
    onSuccess: () => {
      setMutationError(null);
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.attachments(ticketKey) });
    },
    onError: (err) => setMutationError(formatMutationError(err, "Failed to delete attachment.")),
  });

  const reloadFromConflict = () => {
    if (!conflict) return;
    const latest = conflict.serverState;
    lastSyncedRef.current = `${latest.key}:${latest.version}`;
    queryClient.setQueryData<TicketDetailResponse>(queryKeys.tickets.byKey(ticketKey), latest);
    setTitleDraft(latest.title);
    setDescDraft(latest.description_md);
    setConflict(null);
  };

  return {
    resolvedProjectKey, titleDraft, setTitleDraft, descDraft, setDescDraft,
    conflict, setConflict, mutationError, reloadFromConflict,
    ticketQuery, overviewQuery, membersQuery, transitionsQuery, linksQuery,
    watchersQuery, commentsQuery, activityQuery, attachmentsQuery,
    patchMutation, transitionMutation, createSubtaskMutation, createLinkMutation,
    deleteLinkMutation, toggleWatchMutation, createCommentMutation, updateCommentMutation,
    deleteCommentMutation, uploadAttachmentMutation, deleteAttachmentMutation,
  };
}
