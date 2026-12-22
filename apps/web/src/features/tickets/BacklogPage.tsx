import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Download, Plus, ShieldAlert } from "lucide-react";
import { KeyboardEvent, useMemo, useState } from "react";
import { ApiError, apiFetch } from "../../shared/apiClient";
import { queryKeys, TicketFilterParams } from "../../shared/queryKeys";
import { useProjectEvents } from "../../shared/useProjectEvents";
import {
  BacklogSprintListResponse,
  buildBacklogUrl, buildTicketsApiUrl, computeReorderPayload, DEFAULT_ORDER, DEFAULT_SORT,
  FALLBACK_STATUSES, filtersToSavedViewParams, formatMutationError, parseBacklogFilters,
  ProjectMemberItem, ProjectOverviewSummary, reorderItems, SavedViewItem, SavedViewListResponse,
  savedViewParamsToFilters, TicketItem, TicketListResponse, TicketUpdatePayload,
} from "./backlogFilters";
import { BacklogRow } from "./BacklogRow";
import { BulkActionBar } from "./BulkActionBar";
import { TicketFiltersBar } from "./TicketFiltersBar";

export interface BacklogPageProps {
  projectKey: string;
  searchQueryString: string;
  currentUserId?: string | null;
  onNavigate: (path: string) => void;
  onOpenQuickCreate?: () => void;
}

interface PatchVars {
  ticket: TicketItem;
  body: TicketUpdatePayload;
  optimisticPatch?: Partial<TicketItem>;
  reorder?: { fromIndex: number; toIndex: number };
}

export function BacklogPage({
  projectKey,
  searchQueryString,
  currentUserId = null,
  onNavigate,
  onOpenQuickCreate,
}: BacklogPageProps) {
  const queryClient = useQueryClient();
  const [mutationError, setMutationError] = useState<string | null>(null);
  const [selectedKeys, setSelectedKeys] = useState<string[]>([]);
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
  const sprintsQuery = useQuery({
    queryKey: queryKeys.sprints.list(projectKey, false),
    queryFn: () => apiFetch<BacklogSprintListResponse>(`/api/v1/projects/${encKey}/sprints`),
    enabled: Boolean(overviewQuery.data?.project.sprints_enabled),
  });
  const ticketsQuery = useQuery({
    queryKey: listQueryKey,
    queryFn: () => apiFetch<TicketListResponse>(buildTicketsApiUrl(projectKey, filters)),
  });

  useProjectEvents({
    projectKey,
    currentUserId,
    enabled: !overviewQuery.isError,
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
  const items = useMemo(() => ticketsQuery.data?.items ?? [], [ticketsQuery.data?.items]);
  const statuses = overviewQuery.data?.statuses.length ? overviewQuery.data.statuses : FALLBACK_STATUSES;
  const sprintsEnabled = overviewQuery.data?.project.sprints_enabled ?? true;
  const members = membersQuery.data ?? [];
  const canEditTickets = overviewQuery.data ? overviewQuery.data.permissions.can_create_ticket !== false : true;

  const visibleKeySet = useMemo(() => new Set(items.map((it) => it.key)), [items]);
  const activeSelectedKeys = useMemo(() => selectedKeys.filter((k) => visibleKeySet.has(k)), [selectedKeys, visibleKeySet]);
  const allVisibleSelected = items.length > 0 && activeSelectedKeys.length === items.length;
  const toggleSelectKey = (k: string) => setSelectedKeys((prev) => (prev.includes(k) ? prev.filter((x) => x !== k) : [...prev, k]));
  const toggleSelectAll = () => setSelectedKeys(allVisibleSelected ? [] : items.map((it) => it.key));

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
      <div className="max-w-lg mx-auto bg-surface-1 border border-border-hairline rounded-md p-6 space-y-2">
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
        <div className="flex items-center gap-2">
          <a
            href={`/api/v1/projects/${encKey}/export/tickets?format=csv${searchQueryString ? `&${searchQueryString.replace(/^\?/, "")}` : ""}`}
            download
            className="h-8 px-2.5 rounded text-xs font-medium bg-surface-1 border border-border-strong text-ink-primary hover:bg-surface-2 inline-flex items-center gap-1"
          >
            <Download className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
            <span>CSV</span>
          </a>
          <a
            href={`/api/v1/projects/${encKey}/export/tickets?format=json${searchQueryString ? `&${searchQueryString.replace(/^\?/, "")}` : ""}`}
            download
            className="h-8 px-2.5 rounded text-xs font-medium bg-surface-1 border border-border-strong text-ink-primary hover:bg-surface-2 inline-flex items-center gap-1"
          >
            <Download className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
            <span>JSON</span>
          </a>
          {onOpenQuickCreate && canEditTickets && (
            <button type="button" onClick={onOpenQuickCreate} className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover inline-flex items-center gap-1.5">
              <Plus className="w-3.5 h-3.5" strokeWidth={1.75} />
              <span>New Ticket</span>
            </button>
          )}
        </div>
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

      <BulkActionBar
        projectKey={projectKey}
        selectedKeys={activeSelectedKeys}
        statuses={statuses}
        members={members}
        labels={overviewQuery.data?.labels ?? []}
        sprints={sprintsQuery.data?.items ?? []}
        sprintsEnabled={sprintsEnabled}
        disabled={!canEditTickets}
        onClearSelection={() => setSelectedKeys([])}
        onSelectionUpdated={setSelectedKeys}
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
                <th className="py-2 px-2 w-8">
                  <input type="checkbox" aria-label="Select all visible tickets" checked={allVisibleSelected} onChange={toggleSelectAll} className="rounded border-border-strong" />
                </th>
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
                <BacklogRow
                  key={ticket.id} ticket={ticket} index={index} totalCount={items.length} encKey={encKey}
                  selected={activeSelectedKeys.includes(ticket.key)} canReorder={canReorder} canEditTickets={canEditTickets}
                  sprintsEnabled={sprintsEnabled} statuses={statuses} members={members}
                  onToggleSelect={toggleSelectKey} onReorder={handleReorder} onRowKeyDown={handleRowKeyDown} onNavigate={onNavigate}
                  onTransition={(t, toStatus) => transitionTicketMutation.mutate({ ticket: t, toStatus })}
                  onPatch={(t, body, optimisticPatch) => patchTicketMutation.mutate({ ticket: t, body, optimisticPatch })}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
