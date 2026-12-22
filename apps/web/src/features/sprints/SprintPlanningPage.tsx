import { AlertCircle, LayoutGrid, Plus, ShieldAlert } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { ApiError } from "../../shared/apiClient";
import { CompleteSprintModal } from "./CompleteSprintModal";
import { SprintFormModal } from "./SprintFormModal";
import { SprintHeaderBar, SprintSelectorStrip } from "./SprintHeaderBar";
import { SprintTicketPane } from "./SprintTicketPane";
import {
  formatSprintError,
  SprintCompleteResponse,
  SprintCreatePayload,
  SprintRead,
  SprintUpdatePayload,
} from "./sprintTypes";
import { StartSprintModal } from "./StartSprintModal";
import {
  useBacklogTickets,
  useProjectSprints,
  useSprintMutations,
  useSprintProjectOverview,
  useSprintTickets,
} from "./useSprints";

export interface SprintPlanningPageProps {
  projectKey: string;
  onNavigate: (path: string) => void;
}

export function SprintPlanningPage({ projectKey, onNavigate }: SprintPlanningPageProps) {
  const encKey = encodeURIComponent(projectKey);
  const [selectedSprintId, setSelectedSprintId] = useState<string | null>(null);
  const [backlogFilter, setBacklogFilter] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [formModal, setFormModal] = useState<{ open: boolean; mode: "create" | "edit" }>({
    open: false,
    mode: "create",
  });
  const [startModalOpen, setStartModalOpen] = useState(false);
  const [completeModalOpen, setCompleteModalOpen] = useState(false);
  const [completionResult, setCompletionResult] = useState<SprintCompleteResponse | null>(null);

  const overviewQuery = useSprintProjectOverview(projectKey);
  const sprintsEnabled = overviewQuery.data?.project.sprints_enabled ?? false;
  const canManageSprints = Boolean(overviewQuery.data?.permissions.can_manage_sprints);

  const sprintsQuery = useProjectSprints(projectKey, sprintsEnabled);
  const sprints = useMemo(() => sprintsQuery.data?.items ?? [], [sprintsQuery.data?.items]);
  const activeSprint = useMemo(() => sprints.find((s) => s.status === "ACTIVE") ?? null, [sprints]);

  useEffect(() => {
    if (sprints.length === 0) {
      setSelectedSprintId(null);
      return;
    }
    if (selectedSprintId && sprints.some((s) => s.id === selectedSprintId)) return;
    const preferred =
      sprints.find((s) => s.status === "ACTIVE") ??
      sprints.find((s) => s.status === "PLANNED") ??
      sprints[0];
    setSelectedSprintId(preferred?.id ?? null);
  }, [sprints, selectedSprintId]);

  const selectedSprint: SprintRead | null = useMemo(
    () => sprints.find((s) => s.id === selectedSprintId) ?? null,
    [sprints, selectedSprintId]
  );

  const backlogQuery = useBacklogTickets(projectKey, sprintsEnabled);
  const sprintTicketsQuery = useSprintTickets(
    projectKey,
    selectedSprint?.id ?? null,
    sprintsEnabled && Boolean(selectedSprint)
  );
  const mutations = useSprintMutations(projectKey);

  const filteredBacklog = useMemo(() => {
    const items = backlogQuery.data?.items ?? [];
    const q = backlogFilter.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (t) => t.key.toLowerCase().includes(q) || t.title.toLowerCase().includes(q)
    );
  }, [backlogQuery.data?.items, backlogFilter]);

  const plannedTargets = useMemo(
    () => sprints.filter((s) => s.status === "PLANNED" && s.id !== selectedSprint?.id),
    [sprints, selectedSprint?.id]
  );

  if (overviewQuery.isLoading) {
    return <div aria-busy="true" className="space-y-4"><div className="h-8 w-64 rounded bg-surface-2 animate-pulse" /><div className="h-64 rounded bg-surface-2 animate-pulse" /></div>;
  }

  if (overviewQuery.error instanceof ApiError && overviewQuery.error.status === 404) {
    return (
      <div className="max-w-lg mx-auto bg-surface-1 border border-border-hairline rounded-md p-6 space-y-2">
        <div className="flex items-center gap-2 text-ink-primary font-semibold"><ShieldAlert className="w-5 h-5 text-signal-blocked" strokeWidth={1.75} /><h1>404 — Project Not Found</h1></div>
        <p className="text-sm text-ink-secondary">The requested project does not exist or you do not have access.</p>
      </div>
    );
  }

  if (overviewQuery.isError) {
    return <div role="alert" className="p-4 rounded bg-signal-danger-bg text-signal-danger text-sm flex items-center gap-2"><AlertCircle className="w-4 h-4" strokeWidth={1.75} /><span>{formatSprintError(overviewQuery.error, "Failed to load project overview.")}</span></div>;
  }

  if (!sprintsEnabled) {
    return (
      <div className="max-w-xl mx-auto bg-surface-1 border border-border-hairline rounded-md p-6 space-y-3">
        <div className="flex items-center gap-2 text-ink-primary font-semibold">
          <LayoutGrid className="w-5 h-5 text-ink-secondary" strokeWidth={1.75} />
          <h1>Sprints are disabled for {projectKey}</h1>
        </div>
        <p className="text-sm text-ink-secondary">
          This project runs in continuous Kanban mode. Use the Backlog to organize and prioritize work.
        </p>
        <div className="flex items-center gap-2 pt-1">
          <button type="button" onClick={() => onNavigate(`/p/${encKey}/backlog`)} className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover">
            Open Backlog
          </button>
          <button type="button" onClick={() => onNavigate(`/p/${encKey}/settings/general`)} className="h-8 px-3 rounded text-xs font-medium border border-border-strong bg-surface-canvas text-ink-primary hover:bg-surface-2">
            Project Settings
          </button>
        </div>
      </div>
    );
  }

  const canMoveTickets =
    canManageSprints &&
    selectedSprint !== null &&
    (selectedSprint.status === "PLANNED" || selectedSprint.status === "ACTIVE");
  const isMoving = mutations.assignTickets.isPending || mutations.removeTicket.isPending;
  const openTicket = (ticketKey: string) =>
    onNavigate(`/p/${encKey}/tickets/${encodeURIComponent(ticketKey)}`);

  const handleAssignTicket = (ticketId: string) => {
    if (!selectedSprint) return;
    setActionError(null);
    mutations.assignTickets.mutate(
      { sprintId: selectedSprint.id, ticketIds: [ticketId] },
      { onError: (err) => setActionError(formatSprintError(err, "Failed to add ticket to sprint.")) }
    );
  };

  const handleRemoveTicket = (ticketId: string) => {
    if (!selectedSprint) return;
    setActionError(null);
    mutations.removeTicket.mutate(
      { sprintId: selectedSprint.id, ticketId },
      { onError: (err) => setActionError(formatSprintError(err, "Failed to remove ticket from sprint.")) }
    );
  };

  const handleSaveSprintForm = (payload: SprintCreatePayload | SprintUpdatePayload) => {
    setActionError(null);
    if (formModal.mode === "create") {
      mutations.createSprint.mutate(payload as SprintCreatePayload, {
        onSuccess: (created) => {
          setSelectedSprintId(created.id);
          setFormModal({ open: false, mode: "create" });
        },
        onError: (err) => setActionError(formatSprintError(err, "Failed to create sprint.")),
      });
    } else if (selectedSprint) {
      mutations.updateSprint.mutate(
        { sprintId: selectedSprint.id, payload },
        {
          onSuccess: () => setFormModal({ open: false, mode: "edit" }),
          onError: (err) => setActionError(formatSprintError(err, "Failed to update sprint.")),
        }
      );
    }
  };

  const sprintTickets = sprintTicketsQuery.data?.items ?? [];
  const sprintCommittedPts = sprintTickets.reduce((sum, t) => sum + (t.story_points ?? 0), 0);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs px-2 py-0.5 rounded bg-surface-2 border border-border-hairline">{projectKey}</span>
            <h1 className="text-lg font-semibold text-ink-primary">Sprint Planning</h1>
          </div>
          <p className="text-xs text-ink-secondary mt-0.5">
            Move tickets between backlog and sprint with drag-and-drop, arrow buttons, or Alt+Left/Right.
          </p>
        </div>
        {canManageSprints && (
          <button
            type="button"
            onClick={() => { setActionError(null); setFormModal({ open: true, mode: "create" }); }}
            className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover inline-flex items-center gap-1.5"
          >
            <Plus className="w-3.5 h-3.5" strokeWidth={1.75} />
            <span>New Sprint</span>
          </button>
        )}
      </div>

      {actionError && !formModal.open && !startModalOpen && !completeModalOpen && (
        <div role="alert" className="p-2.5 rounded bg-signal-danger-bg text-signal-danger text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" strokeWidth={1.75} />
          <span>{actionError}</span>
        </div>
      )}

      <SprintSelectorStrip sprints={sprints} selectedSprintId={selectedSprint?.id ?? null} onSelect={setSelectedSprintId} />

      {selectedSprint && (
        <SprintHeaderBar
          sprint={selectedSprint}
          activeSprint={activeSprint}
          canManageSprints={canManageSprints}
          onEdit={() => { setActionError(null); setFormModal({ open: true, mode: "edit" }); }}
          onStart={() => { setActionError(null); setStartModalOpen(true); }}
          onCancel={() => {
            setActionError(null);
            mutations.cancelSprint.mutate(selectedSprint.id, {
              onError: (err) => setActionError(formatSprintError(err, "Failed to cancel sprint.")),
            });
          }}
          onComplete={() => { setActionError(null); setCompletionResult(null); setCompleteModalOpen(true); }}
          onArchive={() => {
            setActionError(null);
            mutations.archiveSprint.mutate(selectedSprint.id, {
              onError: (err) => setActionError(formatSprintError(err, "Failed to archive sprint.")),
            });
          }}
        />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <SprintTicketPane
          pane="backlog" title="Backlog" subtitle="Unassigned sprint tickets"
          tickets={filteredBacklog} isLoading={backlogQuery.isLoading}
          canMove={canMoveTickets} isMoving={isMoving}
          emptyText="No backlog tickets match the filter."
          headerExtra={
            <input type="search" aria-label="Filter backlog tickets" placeholder="Filter backlog by key or title..."
              value={backlogFilter} onChange={(e) => setBacklogFilter(e.target.value)}
              className="w-full h-8 px-2.5 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary" />
          }
          onMoveTicket={handleAssignTicket} onDropFromOppositePane={handleRemoveTicket} onOpenTicket={openTicket}
        />
        <SprintTicketPane
          pane="sprint" title={selectedSprint ? selectedSprint.name : "No Sprint Selected"}
          subtitle={selectedSprint ? `${selectedSprint.status} sprint` : "Create a sprint to start planning"}
          tickets={selectedSprint ? sprintTickets : []}
          isLoading={Boolean(selectedSprint) && sprintTicketsQuery.isLoading}
          capacityPoints={selectedSprint?.capacity_points ?? null}
          canMove={canMoveTickets} isMoving={isMoving}
          emptyText={selectedSprint ? "Drag tickets here or click the arrow on a backlog ticket to plan this sprint." : "No sprints yet. Click New Sprint to create one."}
          onMoveTicket={handleRemoveTicket} onDropFromOppositePane={handleAssignTicket} onOpenTicket={openTicket}
        />
      </div>

      <SprintFormModal
        open={formModal.open} mode={formModal.mode} initialSprint={formModal.mode === "edit" ? selectedSprint : null}
        isSubmitting={mutations.createSprint.isPending || mutations.updateSprint.isPending} errorMessage={actionError}
        onClose={() => setFormModal((prev) => ({ ...prev, open: false }))} onSubmit={handleSaveSprintForm}
      />
      <StartSprintModal
        open={startModalOpen} sprint={selectedSprint} ticketCount={sprintTickets.length} committedPoints={sprintCommittedPts}
        isSubmitting={mutations.startSprint.isPending} errorMessage={actionError}
        onClose={() => setStartModalOpen(false)}
        onConfirm={(payload) => {
          if (!selectedSprint) return;
          setActionError(null);
          mutations.startSprint.mutate({ sprintId: selectedSprint.id, payload }, {
            onSuccess: () => setStartModalOpen(false),
            onError: (err) => setActionError(formatSprintError(err, "Failed to start sprint.")),
          });
        }}
      />
      <CompleteSprintModal
        open={completeModalOpen} sprint={selectedSprint} plannedTargets={plannedTargets}
        isSubmitting={mutations.completeSprint.isPending} errorMessage={actionError} completionResult={completionResult}
        onClose={() => { setCompleteModalOpen(false); setCompletionResult(null); }}
        onConfirm={(payload) => {
          if (!selectedSprint) return;
          setActionError(null);
          mutations.completeSprint.mutate({ sprintId: selectedSprint.id, payload }, {
            onSuccess: (res) => setCompletionResult(res),
            onError: (err) => setActionError(formatSprintError(err, "Failed to complete sprint.")),
          });
        }}
      />
    </div>
  );
}
