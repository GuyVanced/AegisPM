import { AlertCircle, AlertTriangle, RefreshCw, ShieldAlert, X } from "lucide-react";
import { DragEvent, useCallback, useMemo, useRef, useState } from "react";
import { ApiError } from "../../shared/apiClient";
import { useProjectEvents } from "../../shared/useProjectEvents";
import { BoardColumn } from "./BoardColumn";
import { BoardToolbar } from "./BoardToolbar";
import {
  type BoardTicket,
  type BoardToast,
  type BoardTransitionInput,
  type DensityMode,
  FALLBACK_BOARD_STATUSES,
  type PendingGuardTransition,
  type SwimlaneMode,
  computeColumnReorderPayload,
  detectTransitionGuard,
  formatBoardError,
  groupTicketsBySwimlane,
} from "./boardTypes";
import { TransitionGuardModal } from "./TransitionGuardModal";
import { useBoardData } from "./useBoardData";

export interface BoardPageProps {
  projectKey: string;
  currentUserId?: string | null;
  onNavigate: (path: string) => void;
  onOpenQuickCreate?: () => void;
}

export function BoardPage({ projectKey, currentUserId = null, onNavigate, onOpenQuickCreate }: BoardPageProps) {
  const [swimlane, setSwimlane] = useState<SwimlaneMode>("none");
  const [density, setDensity] = useState<DensityMode>("comfortable");
  const [selectedSprintScope, setSelectedSprintScope] = useState<string>("ACTIVE");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [pendingGuard, setPendingGuard] = useState<PendingGuardTransition | null>(null);
  const [announcement, setAnnouncement] = useState<string>("");
  const [toast, setToast] = useState<BoardToast | null>(null);
  const toastCounter = useRef(0);
  const encKey = encodeURIComponent(projectKey);

  const pushToast = useCallback((tone: "success" | "error", message: string, requestId?: string | null) => {
    toastCounter.current += 1;
    setToast({ id: toastCounter.current, tone, message, requestId });
  }, []);

  const {
    overviewQuery, membersQuery, sprintsQuery, ticketsQuery,
    activeSprint, sprintsEnabled, transitionMutation, reorderMutation,
  } = useBoardData({
    projectKey,
    selectedSprintScope,
    searchQuery,
    onTransitionSuccess: (ticket, targetStatus) => {
      const msg = `Moved ${ticket.key} to ${targetStatus}.`;
      setAnnouncement(msg);
      pushToast("success", msg);
    },
    onTransitionGuardRequired: (ticket, targetStatus, errorCode) => {
      const statusObj = (overviewQuery.data?.statuses ?? FALLBACK_BOARD_STATUSES).find((s) => s.status_key === targetStatus);
      setPendingGuard({
        ticket,
        targetStatus,
        targetDisplayName: statusObj?.display_name ?? targetStatus,
        requiresBlockerReason: errorCode === "BLOCKER_REASON_REQUIRED",
        requiresResolution: errorCode === "RESOLUTION_REQUIRED",
        requiresReason: errorCode === "REASON_REQUIRED",
        allowFastClose: false,
        unfinishedSubtasks: errorCode === "UNFINISHED_SUBTASKS" ? Math.max(1, ticket.subtask_summary.total - ticket.subtask_summary.completed) : 0,
      });
    },
    onMutationError: (err, fallback) => {
      const formatted = formatBoardError(err, fallback);
      setAnnouncement(formatted.message);
      pushToast("error", formatted.message, formatted.requestId);
    },
    onReorderSuccess: (ticketKey) => {
      const msg = `Reordered ${ticketKey}.`;
      setAnnouncement(msg);
      pushToast("success", msg);
    },
  });

  const { status: sseStatus, isOffline } = useProjectEvents({
    projectKey,
    currentUserId,
    enabled: !overviewQuery.isError,
  });

  const statuses = useMemo(
    () => (overviewQuery.data?.statuses.length ? overviewQuery.data.statuses : FALLBACK_BOARD_STATUSES),
    [overviewQuery.data?.statuses]
  );
  const members = useMemo(() => membersQuery.data ?? [], [membersQuery.data]);
  const memberMap = useMemo(() => new Map(members.map((m) => [m.user_id, m.display_name])), [members]);
  const tickets = useMemo(() => ticketsQuery.data?.items ?? [], [ticketsQuery.data?.items]);
  const sprints = useMemo(() => sprintsQuery.data?.items ?? [], [sprintsQuery.data?.items]);
  const canCreateTicket = Boolean(overviewQuery.data?.permissions.can_create_ticket ?? true);
  const canMove = canCreateTicket && !isOffline;

  const columnCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const st of statuses) counts.set(st.status_key, 0);
    for (const t of tickets) counts.set(t.status_key, (counts.get(t.status_key) ?? 0) + 1);
    return counts;
  }, [statuses, tickets]);

  const swimlaneGroups = useMemo(() => groupTicketsBySwimlane(tickets, swimlane, members), [tickets, swimlane, members]);

  const initiateColumnMove = useCallback(
    (ticket: BoardTicket, targetStatus: string) => {
      if (ticket.status_key === targetStatus) return;
      const targetCol = statuses.find((s) => s.status_key === targetStatus);
      const guard = detectTransitionGuard(ticket, targetStatus, targetCol?.display_name ?? targetStatus);
      if (guard) {
        setPendingGuard(guard);
        return;
      }
      transitionMutation.mutate({ ticket, payload: { to_status: targetStatus } });
    },
    [statuses, transitionMutation]
  );

  const handleMoveColumn = useCallback(
    (ticket: BoardTicket, direction: "left" | "right") => {
      const idx = statuses.findIndex((s) => s.status_key === ticket.status_key);
      if (idx < 0) return;
      const target = statuses[direction === "left" ? idx - 1 : idx + 1];
      if (target) initiateColumnMove(ticket, target.status_key);
    },
    [statuses, initiateColumnMove]
  );

  const handleDropTicket = useCallback(
    (ticketKey: string, targetStatus: string) => {
      const ticket = tickets.find((t) => t.key === ticketKey);
      if (ticket) initiateColumnMove(ticket, targetStatus);
    },
    [tickets, initiateColumnMove]
  );

  const handleReorderWithinColumn = useCallback(
    (ticket: BoardTicket, direction: "up" | "down") => {
      const columnTickets = tickets.filter((t) => t.status_key === ticket.status_key);
      const fromIndex = columnTickets.findIndex((t) => t.id === ticket.id);
      const targetIndex = direction === "up" ? fromIndex - 1 : fromIndex + 1;
      if (fromIndex < 0 || targetIndex < 0 || targetIndex >= columnTickets.length) return;
      reorderMutation.mutate({ ticket, targetIndex, body: computeColumnReorderPayload(columnTickets, fromIndex, targetIndex) });
    },
    [tickets, reorderMutation]
  );

  const handleDragStartTicket = useCallback((e: DragEvent<HTMLElement>, ticket: BoardTicket) => {
    e.dataTransfer.setData("text/plain", ticket.key);
    e.dataTransfer.effectAllowed = "move";
  }, []);

  const handleConfirmGuard = (payload: BoardTransitionInput) => {
    if (!pendingGuard) return;
    const ticket = pendingGuard.ticket;
    setPendingGuard(null);
    transitionMutation.mutate({ ticket, payload });
  };

  const openTicketDrawer = (ticketKey: string) => onNavigate(`/p/${encKey}/board?ticket=${encodeURIComponent(ticketKey)}`);

  const isNotFound =
    (overviewQuery.error instanceof ApiError && overviewQuery.error.status === 404) ||
    (ticketsQuery.error instanceof ApiError && ticketsQuery.error.status === 404);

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
      <div role="status" aria-live="polite" className="sr-only">{announcement}</div>

      <BoardToolbar
        projectKey={projectKey} ticketCount={ticketsQuery.data ? tickets.length : null}
        sseStatus={sseStatus} isOffline={isOffline} sprintsEnabled={sprintsEnabled}
        sprints={sprints} activeSprint={activeSprint} selectedSprintScope={selectedSprintScope}
        swimlane={swimlane} density={density} searchQuery={searchQuery} canCreateTicket={canCreateTicket}
        onChangeSearch={setSearchQuery} onChangeSprintScope={setSelectedSprintScope}
        onChangeSwimlane={setSwimlane} onChangeDensity={setDensity} onOpenQuickCreate={onOpenQuickCreate}
      />

      {ticketsQuery.error && (
        <div role="alert" className="p-3 rounded bg-signal-danger-bg text-signal-danger text-xs flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" strokeWidth={1.75} />
            <span>{formatBoardError(ticketsQuery.error, "Failed to load board tickets.").message}</span>
          </div>
          <button type="button" onClick={() => void ticketsQuery.refetch()} className="h-7 px-2.5 rounded border border-signal-danger text-xs font-medium inline-flex items-center gap-1">
            <RefreshCw className="w-3 h-3" strokeWidth={1.75} />
            <span>Retry</span>
          </button>
        </div>
      )}

      {overviewQuery.isLoading || ticketsQuery.isLoading ? (
        <div aria-busy="true" className="flex gap-3 overflow-x-auto pb-2">
          {statuses.slice(0, 4).map((st) => (
            <div key={st.status_key} className="min-w-64 w-72 shrink-0 h-80 rounded-md bg-surface-2 animate-pulse" />
          ))}
        </div>
      ) : tickets.length === 0 ? (
        <div className="bg-surface-1 border border-border-hairline rounded-md p-8 text-center space-y-2">
          <p className="text-sm font-medium text-ink-primary">No tickets on this board</p>
          <p className="text-xs text-ink-secondary">
            {sprintsEnabled && activeSprint && selectedSprintScope === "ACTIVE"
              ? `No tickets are assigned to ${activeSprint.name}. Assign tickets in Sprint Planning or press C to create one.`
              : "Adjust the board filter or press C to create a new ticket."}
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto pb-4 space-y-4">
          {swimlane !== "none" && (
            <div className="flex gap-3">
              {statuses.map((status) => {
                const total = columnCounts.get(status.status_key) ?? 0;
                const exceeded = status.wip_limit !== null && total > status.wip_limit;
                return (
                  <div key={status.status_key} className={`min-w-64 w-72 shrink-0 px-3 py-2 rounded-md border flex items-center justify-between gap-2 ${exceeded ? "border-signal-blocked bg-signal-blocked-bg" : "border-border-hairline bg-surface-1"}`}>
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="text-xs font-semibold uppercase tracking-wider text-ink-primary truncate">{status.display_name}</span>
                      <span className="px-1.5 py-0.5 rounded bg-surface-2 font-mono text-[11px] text-ink-secondary">{status.wip_limit !== null ? `${total}/${status.wip_limit}` : total}</span>
                    </div>
                    {exceeded && (
                      <span data-testid={`wip-warning-${status.status_key}`} className="inline-flex items-center gap-1 text-[11px] font-medium text-signal-blocked shrink-0">
                        <AlertTriangle className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
                        <span>WIP exceeded</span>
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {swimlaneGroups.map((group) => (
            <div key={group.id} data-swimlane={group.id} className="space-y-2">
              {swimlane !== "none" && (
                <div className="flex items-center gap-2 px-1">
                  <h2 className="text-xs font-semibold text-ink-primary">{group.label}</h2>
                  <span className="px-1.5 py-0.5 rounded bg-surface-2 font-mono text-[11px] text-ink-muted">{group.tickets.length}</span>
                </div>
              )}
              <div className="flex gap-3 items-start">
                {statuses.map((status, columnIndex) => (
                  <BoardColumn
                    key={`${group.id}:${status.status_key}`} status={status} columnIndex={columnIndex} totalColumns={statuses.length}
                    tickets={group.tickets.filter((t) => t.status_key === status.status_key)}
                    totalColumnCount={columnCounts.get(status.status_key) ?? 0} showHeader={swimlane === "none"}
                    memberMap={memberMap} sprintsEnabled={sprintsEnabled} density={density} canMove={canMove}
                    onOpenTicket={openTicketDrawer} onDropTicket={handleDropTicket} onMoveColumn={handleMoveColumn}
                    onReorderWithinColumn={handleReorderWithinColumn} onDragStartTicket={handleDragStartTicket}
                  />
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {pendingGuard && (
        <TransitionGuardModal pending={pendingGuard} isSubmitting={transitionMutation.isPending} onConfirm={handleConfirmGuard} onCancel={() => setPendingGuard(null)} />
      )}

      {toast && (
        <div role={toast.tone === "error" ? "alert" : "status"} className={`fixed bottom-4 right-4 z-40 max-w-md px-3.5 py-2.5 rounded-md border shadow-md text-xs flex items-start gap-2.5 ${toast.tone === "error" ? "bg-signal-danger-bg border-signal-danger text-signal-danger" : "bg-surface-1 border-border-strong text-ink-primary"}`}>
          <span className="flex-1">
            {toast.message}
            {toast.requestId && <span className="ml-1.5 font-mono opacity-80">({toast.requestId})</span>}
          </span>
          <button type="button" aria-label="Dismiss notification" onClick={() => setToast(null)} className="p-0.5 rounded hover:bg-surface-2">
            <X className="w-3.5 h-3.5" strokeWidth={1.75} />
          </button>
        </div>
      )}
    </div>
  );
}
