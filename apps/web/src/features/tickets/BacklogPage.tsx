import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, ArrowDown, ArrowUp, Plus, ShieldAlert } from "lucide-react";
import { KeyboardEvent, useMemo, useState } from "react";
import { ApiError, apiFetch } from "../../shared/apiClient";
import { queryKeys, TicketFilterParams } from "../../shared/queryKeys";
import {
  buildBacklogUrl, buildTicketsApiUrl, computeReorderPayload, DEFAULT_ORDER, DEFAULT_SORT,
  FALLBACK_STATUSES, filtersToSavedViewParams, formatMutationError, parseBacklogFilters,
  ProjectMemberItem, ProjectOverviewSummary, reorderItems, SavedViewItem, SavedViewListResponse,
  savedViewParamsToFilters, TICKET_PRIORITIES, TicketItem, TicketListResponse, TicketUpdatePayload,
} from "./backlogFilters";
import { TicketFiltersBar } from "./TicketFiltersBar";

export interface BacklogPageProps {
  projectKey: string;
  searchQueryString: string;
  onNavigate: (path: string) => void;
  onOpenQuickCreate?: () => void;
}

interface PatchVars {
  ticket: TicketItem;
  body: TicketUpdatePayload;
  optimisticPatch?: Partial<TicketItem>;
  reorder?: { fromIndex: number; toIndex: number };
}

const CELL_SELECT = "w-full h-7 px-1.5 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary";

export function BacklogPage({ projectKey, searchQueryString, onNavigate, onOpenQuickCreate }: BacklogPageProps) {
  const queryClient = useQueryClient();
  const [mutationError, setMutationError] = useState<string | null>(null);
  const encKey = encodeURIComponent(projectKey);

  const filters = useMemo(() => parseBacklogFilters(searchQueryString), [searchQueryString]);
  const listQueryKey = useMemo(() => queryKeys.tickets.list(projectKey, filters), [projectKey, filters]);

  const overviewQuery = useQuery({
    queryKey: queryKeys.projects.detail(projectKey),
    queryFn: () => apiFetch<ProjectOverviewSummary>(`/api/v1/projects/${encKey}/overview`),
  });
  const membersQuery = useQuery({
    queryKey: queryKeys.projects.members(projectKey),
    queryFn: () => apiFetch<ProjectMemberItem[]>(`/api/v1/projects/${encKey}/members`),
  });
  const savedViewsQuery = useQuery({
    queryKey: queryKeys.projects.savedViews(projectKey),
    queryFn: () => apiFetch<SavedViewListResponse>(`/api/v1/projects/${encKey}/saved-views`),
  });
  const ticketsQuery = useQuery({
    queryKey: listQueryKey,
    queryFn: () => apiFetch<TicketListResponse>(buildTicketsApiUrl(projectKey, filters)),
  });

  const invalidateSavedViews = () => {
    setMutationError(null);
    void queryClient.invalidateQueries({ queryKey: queryKeys.projects.savedViews(projectKey) });
  };

  const createSavedViewMutation = useMutation({
    mutationFn: (payload: { name: string; scope: "PERSONAL" | "PROJECT" }) =>
      apiFetch<SavedViewItem>(`/api/v1/projects/${encKey}/saved-views`, {
        method: "POST",
        body: JSON.stringify({ ...payload, query_params: filtersToSavedViewParams(filters) }),
      }),
    onSuccess: invalidateSavedViews,
    onError: (err) => setMutationError(formatMutationError(err, "Failed to save view.")),
  });

  const deleteSavedViewMutation = useMutation({
    mutationFn: (viewId: string) =>
      apiFetch<void>(`/api/v1/projects/${encKey}/saved-views/${encodeURIComponent(viewId)}`, { method: "DELETE" }),
    onSuccess: invalidateSavedViews,
    onError: (err) => setMutationError(formatMutationError(err, "Failed to delete saved view.")),
  });

  const applyOptimisticList = async (updater: (items: TicketItem[]) => TicketItem[]) => {
    setMutationError(null);
    await queryClient.cancelQueries({ queryKey: listQueryKey });
    const previous = queryClient.getQueryData<TicketListResponse>(listQueryKey);
    if (previous) queryClient.setQueryData<TicketListResponse>(listQueryKey, { ...previous, items: updater(previous.items) });
    return { previous };
  };

  const patchTicketMutation = useMutation({
    mutationFn: ({ ticket, body }: PatchVars) =>
      apiFetch<TicketItem>(`/api/v1/tickets/${encodeURIComponent(ticket.key)}`, {
        method: "PATCH",
        headers: { "If-Match": `W/"${ticket.version}"` },
        body: JSON.stringify({ version: ticket.version, ...body }),
      }),
    onMutate: (vars) =>
      applyOptimisticList((prev) => {
        const reordered = vars.reorder ? reorderItems(prev, vars.reorder.fromIndex, vars.reorder.toIndex) : prev;
        return vars.optimisticPatch
          ? reordered.map((it) => (it.id === vars.ticket.id ? { ...it, ...vars.optimisticPatch } : it))
          : reordered;
      }),
    onError: (err, _vars, ctx) => {
      if (ctx?.previous) queryClient.setQueryData<TicketListResponse>(listQueryKey, ctx.previous);
      setMutationError(formatMutationError(err, "Failed to update ticket."));
    },
    onSettled: () => void queryClient.invalidateQueries({ queryKey: listQueryKey }),
  });

  const transitionTicketMutation = useMutation({
    mutationFn: ({ ticket, toStatus }: { ticket: TicketItem; toStatus: string }) =>
      apiFetch<TicketItem>(`/api/v1/tickets/${encodeURIComponent(ticket.key)}/transition`, {
        method: "POST",
        headers: { "If-Match": `W/"${ticket.version}"` },
        body: JSON.stringify({ to_status: toStatus, version: ticket.version }),
      }),
    onMutate: ({ ticket, toStatus }) =>
      applyOptimisticList((prev) => prev.map((it) => (it.id === ticket.id ? { ...it, status_key: toStatus } : it))),
    onError: (err, _vars, ctx) => {
      if (ctx?.previous) queryClient.setQueryData<TicketListResponse>(listQueryKey, ctx.previous);
      setMutationError(formatMutationError(err, "Failed to transition ticket status."));
    },
    onSettled: () => void queryClient.invalidateQueries({ queryKey: listQueryKey }),
  });

  const sortField = filters.sort ?? DEFAULT_SORT;
  const sortOrder = filters.order ?? DEFAULT_ORDER;
  const canReorder = sortField === "rank";
  const items = ticketsQuery.data?.items ?? [];
  const statuses = overviewQuery.data?.statuses.length ? overviewQuery.data.statuses : FALLBACK_STATUSES;
  const sprintsEnabled = overviewQuery.data?.project.sprints_enabled ?? true;
  const members = membersQuery.data ?? [];
  const canEditTickets = overviewQuery.data ? overviewQuery.data.permissions.can_create_ticket !== false : true;

  const handleChangeFilters = (next: TicketFilterParams) => onNavigate(buildBacklogUrl(projectKey, next));
  const handleApplySavedView = (view: SavedViewItem) =>
    onNavigate(buildBacklogUrl(projectKey, savedViewParamsToFilters(view.query_params ?? {})));

  const handleReorder = (index: number, direction: "up" | "down") => {
    const targetIndex = direction === "up" ? index - 1 : index + 1;
    const ticket = items[index];
    if (!canReorder || !canEditTickets || !ticket || targetIndex < 0 || targetIndex >= items.length) return;
    const body = computeReorderPayload(items, index, targetIndex, sortOrder);
    patchTicketMutation.mutate({ ticket, body, reorder: { fromIndex: index, toIndex: targetIndex } });
  };

  const handleRowKeyDown = (e: KeyboardEvent<HTMLTableRowElement>, index: number) => {
    if (!e.altKey || !canReorder) return;
    if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault();
      handleReorder(index, e.key === "ArrowUp" ? "up" : "down");
    }
  };

  const isNotFound =
    (ticketsQuery.error instanceof ApiError && ticketsQuery.error.status === 404) ||
    (overviewQuery.error instanceof ApiError && overviewQuery.error.status === 404);

  if (isNotFound) {
    return (
      <div className="max-w-lg bg-surface-1 border border-border-hairline rounded-md p-6 space-y-2">
        <div className="flex items-center gap-2 text-ink-primary font-semibold">
          <ShieldAlert className="w-5 h-5 text-signal-blocked" strokeWidth={1.75} />
          <h1>404 — Project Not Found</h1>
        </div>
        <p className="text-sm text-ink-secondary">The requested project does not exist or you do not have membership access.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink-primary">{projectKey} Backlog</h1>
          <p className="text-xs text-ink-secondary">
            {ticketsQuery.data
              ? `${ticketsQuery.data.total_count} tickets · ${
                  sprintsEnabled ? `${ticketsQuery.data.total_estimate} pts · ` : ""
                }${
                  canReorder ? "Focus row and press Alt+Up / Alt+Down to reorder" : "Sort by Rank to reorder"
                }`
              : "Loading backlog..."}
          </p>
        </div>
        {onOpenQuickCreate && canEditTickets && (
          <button type="button" onClick={onOpenQuickCreate} className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover inline-flex items-center gap-1.5">
            <Plus className="w-3.5 h-3.5" strokeWidth={1.75} />
            <span>New Ticket</span>
          </button>
        )}
      </div>

      {(mutationError || ticketsQuery.error) && (
        <div role="alert" className="p-3 rounded bg-signal-danger-bg text-signal-danger text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" strokeWidth={1.75} />
          <span>{mutationError ?? formatMutationError(ticketsQuery.error, "Failed to load backlog tickets.")}</span>
        </div>
      )}

      <TicketFiltersBar
        filters={filters}
        statuses={statuses}
        labels={overviewQuery.data?.labels ?? []}
        members={members}
        savedViews={savedViewsQuery.data?.items ?? []}
        canSaveProjectView={Boolean(overviewQuery.data?.permissions.can_update_settings)}
        isSavingView={createSavedViewMutation.isPending}
        onChangeFilters={handleChangeFilters}
        onApplySavedView={handleApplySavedView}
        onCreateSavedView={(payload) => createSavedViewMutation.mutate(payload)}
        onDeleteSavedView={(viewId) => deleteSavedViewMutation.mutate(viewId)}
      />

      {ticketsQuery.isLoading ? (
        <div aria-busy="true" className="space-y-2">
          <div className="h-10 rounded bg-surface-2 animate-pulse" />
          <div className="h-10 rounded bg-surface-2 animate-pulse" />
        </div>
      ) : items.length === 0 ? (
        <div className="bg-surface-1 border border-border-hairline rounded-md p-8 text-center space-y-1">
          <p className="text-sm font-medium text-ink-primary">No matching tickets</p>
          <p className="text-xs text-ink-secondary">Adjust filters or create a new ticket to populate this backlog.</p>
        </div>
      ) : (
        <div className="bg-surface-1 border border-border-hairline rounded-md overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-border-hairline text-ink-muted uppercase tracking-wider">
                <th className="py-2 px-2 w-16">Rank</th>
                <th className="py-2 px-2 w-24">Key</th>
                <th className="py-2 px-2 w-20">Type</th>
                <th className="py-2 px-2">Title</th>
                <th className="py-2 px-2 w-32">Status</th>
                <th className="py-2 px-2 w-28">Priority</th>
                <th className="py-2 px-2 w-40">Assignee</th>
                {sprintsEnabled && <th className="py-2 px-2 w-14 text-right">Pts</th>}
                <th className="py-2 px-2 w-24">Due</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-hairline">
              {items.map((ticket, index) => (
                <tr key={ticket.id} tabIndex={0} data-ticket-key={ticket.key} onKeyDown={(e) => handleRowKeyDown(e, index)} className="hover:bg-surface-2 focus:outline-none focus:bg-surface-2">
                  <td className="py-1.5 px-2">
                    <div className="inline-flex items-center gap-0.5">
                      <button type="button" aria-label={`Move ${ticket.key} up`} disabled={!canReorder || !canEditTickets || index === 0} onClick={() => handleReorder(index, "up")} className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-3 disabled:opacity-30">
                        <ArrowUp className="w-3 h-3" strokeWidth={1.75} />
                      </button>
                      <button type="button" aria-label={`Move ${ticket.key} down`} disabled={!canReorder || !canEditTickets || index === items.length - 1} onClick={() => handleReorder(index, "down")} className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-3 disabled:opacity-30">
                        <ArrowDown className="w-3 h-3" strokeWidth={1.75} />
                      </button>
                    </div>
                  </td>
                  <td className="py-1.5 px-2 font-mono">
                    <button type="button" onClick={() => onNavigate(`/p/${encKey}/tickets/${encodeURIComponent(ticket.key)}`)} className="text-accent-primary hover:underline">{ticket.key}</button>
                  </td>
                  <td className="py-1.5 px-2"><span className="px-1.5 py-0.5 rounded bg-surface-2 font-mono text-[11px] text-ink-secondary">{ticket.type}</span></td>
                  <td className="py-1.5 px-2">
                    <button type="button" onClick={() => onNavigate(`/p/${encKey}/tickets/${encodeURIComponent(ticket.key)}`)} className="text-left font-medium text-ink-primary hover:text-accent-primary">{ticket.title}</button>
                    {ticket.subtask_summary.total > 0 && <span className="ml-2 text-[11px] font-mono text-ink-muted">({ticket.subtask_summary.completed}/{ticket.subtask_summary.total})</span>}
                  </td>
                  <td className="py-1.5 px-2">
                    <select aria-label={`Status for ${ticket.key}`} disabled={!canEditTickets} value={ticket.status_key} onChange={(e) => transitionTicketMutation.mutate({ ticket, toStatus: e.target.value })} className={CELL_SELECT}>
                      {statuses.map((s) => <option key={s.status_key} value={s.status_key}>{s.display_name}</option>)}
                    </select>
                  </td>
                  <td className="py-1.5 px-2">
                    <select aria-label={`Priority for ${ticket.key}`} disabled={!canEditTickets} value={ticket.priority} onChange={(e) => { const priority = e.target.value as TicketUpdatePayload["priority"]; if (priority) patchTicketMutation.mutate({ ticket, body: { priority }, optimisticPatch: { priority } }); }} className={CELL_SELECT}>
                      {TICKET_PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
                    </select>
                  </td>
                  <td className="py-1.5 px-2">
                    <select aria-label={`Assignee for ${ticket.key}`} disabled={!canEditTickets} value={ticket.assignee_id ?? ""} onChange={(e) => { const assigneeId = e.target.value || null; patchTicketMutation.mutate({ ticket, body: { assignee_id: assigneeId }, optimisticPatch: { assignee_id: assigneeId } }); }} className={CELL_SELECT}>
                      <option value="">Unassigned</option>
                      {members.map((m) => <option key={m.user_id} value={m.user_id}>{m.display_name}</option>)}
                    </select>
                  </td>
                  {sprintsEnabled && (
                    <td className="py-1.5 px-2 text-right font-mono text-ink-secondary">{ticket.story_points ?? "—"}</td>
                  )}
                  <td className="py-1.5 px-2 font-mono text-ink-muted">{ticket.due_date ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
