import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Layers, X } from "lucide-react";
import { FormEvent, useState } from "react";
import { apiFetch } from "../../shared/apiClient";
import { queryKeys } from "../../shared/queryKeys";
import {
  type BacklogSprintSummary,
  type ProjectMemberItem,
  TICKET_PRIORITIES,
  type TicketBulkMutateResponse,
  formatMutationError,
} from "./backlogFilters";

export interface BulkActionBarProps {
  projectKey: string;
  selectedKeys: string[];
  statuses: Array<{ status_key: string; display_name: string }>;
  members: ProjectMemberItem[];
  labels: Array<{ id: string; name: string; color_token: string }>;
  sprints: BacklogSprintSummary[];
  sprintsEnabled: boolean;
  disabled?: boolean;
  onClearSelection: () => void;
  onSelectionUpdated: (nextKeys: string[]) => void;
}

interface BulkMutateInput {
  ticket_keys: string[];
  status_key?: string;
  blocker_reason?: string;
  resolution?: string;
  assignee_id?: string | null;
  sprint_id?: string | null;
  priority?: string;
  label_ids?: string[];
  label_mode?: "add" | "remove" | "replace";
}

const SELECT_CLASS =
  "h-8 px-2 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary focus:outline-none focus:ring-2 focus:ring-border-focus";

export function BulkActionBar({
  projectKey, selectedKeys, statuses, members, labels, sprints,
  sprintsEnabled, disabled = false, onClearSelection, onSelectionUpdated,
}: BulkActionBarProps) {
  const queryClient = useQueryClient();
  const [statusKey, setStatusKey] = useState("");
  const [blockerReason, setBlockerReason] = useState("");
  const [resolution, setResolution] = useState("FIXED");
  const [assigneeChoice, setAssigneeChoice] = useState("__unchanged__");
  const [sprintChoice, setSprintChoice] = useState("__unchanged__");
  const [priority, setPriority] = useState("");
  const [labelId, setLabelId] = useState("");
  const [labelMode, setLabelMode] = useState<"add" | "remove" | "replace">("add");
  const [lastResult, setLastResult] = useState<TicketBulkMutateResponse | null>(null);
  const [requestError, setRequestError] = useState<string | null>(null);

  const encKey = encodeURIComponent(projectKey);

  const bulkMutation = useMutation({
    mutationFn: (payload: BulkMutateInput) =>
      apiFetch<TicketBulkMutateResponse>(`/api/v1/projects/${encKey}/tickets/bulk`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (res) => {
      setRequestError(null);
      setLastResult(res);
      setStatusKey("");
      setBlockerReason("");
      setAssigneeChoice("__unchanged__");
      setSprintChoice("__unchanged__");
      setPriority("");
      setLabelId("");
      onSelectionUpdated(res.failures.map((f) => f.ticket_key));
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.allForProject(projectKey) });
      if (sprintsEnabled) {
        void queryClient.invalidateQueries({ queryKey: queryKeys.sprints.allForProject(projectKey) });
      }
    },
    onError: (err) => setRequestError(formatMutationError(err, "Bulk update failed.")),
  });

  const hasPendingChange = Boolean(
    statusKey || assigneeChoice !== "__unchanged__" || (sprintsEnabled && sprintChoice !== "__unchanged__") || priority || labelId
  );

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (selectedKeys.length === 0 || !hasPendingChange) return;

    const payload: BulkMutateInput = { ticket_keys: selectedKeys };
    if (statusKey) {
      payload.status_key = statusKey;
      if (statusKey === "BLOCKED" && blockerReason.trim()) payload.blocker_reason = blockerReason.trim();
      if (statusKey === "DONE" || statusKey === "CANCELLED") payload.resolution = resolution;
    }
    if (assigneeChoice === "__unassigned__") payload.assignee_id = null;
    else if (assigneeChoice !== "__unchanged__") payload.assignee_id = assigneeChoice;

    if (sprintsEnabled) {
      if (sprintChoice === "__backlog__") payload.sprint_id = null;
      else if (sprintChoice !== "__unchanged__") payload.sprint_id = sprintChoice;
    }
    if (priority) payload.priority = priority;
    if (labelId) {
      payload.label_ids = [labelId];
      payload.label_mode = labelMode;
    }
    bulkMutation.mutate(payload);
  };

  if (selectedKeys.length === 0 && !lastResult && !requestError) return null;

  return (
    <div className="space-y-2" data-testid="bulk-action-bar">
      {selectedKeys.length > 0 && (
        <form onSubmit={handleSubmit} aria-label="Bulk ticket actions" className="bg-surface-1 border border-accent-primary rounded-md p-3 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-medium text-ink-primary">
              <Layers className="w-4 h-4 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />
              <span>{selectedKeys.length} ticket{selectedKeys.length === 1 ? "" : "s"} selected</span>
            </div>
            <button
              type="button"
              onClick={() => { setLastResult(null); setRequestError(null); onClearSelection(); }}
              className="text-xs text-ink-muted hover:text-ink-primary"
            >
              Clear selection
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select aria-label="Bulk status" value={statusKey} onChange={(e) => setStatusKey(e.target.value)} disabled={disabled || bulkMutation.isPending} className={SELECT_CLASS}>
              <option value="">Status: No change</option>
              {statuses.map((st) => <option key={st.status_key} value={st.status_key}>{st.display_name}</option>)}
            </select>

            {statusKey === "BLOCKED" && (
              <input type="text" aria-label="Bulk blocker reason" required minLength={5} placeholder="Blocker reason..." value={blockerReason} onChange={(e) => setBlockerReason(e.target.value)} className="h-8 px-2 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary w-44" />
            )}

            {(statusKey === "DONE" || statusKey === "CANCELLED") && (
              <select aria-label="Bulk resolution" value={resolution} onChange={(e) => setResolution(e.target.value)} className={SELECT_CLASS}>
                <option value="FIXED">Resolution: FIXED</option>
                <option value="DONE">Resolution: DONE</option>
                <option value="WONT_FIX">Resolution: WONT_FIX</option>
                <option value="DUPLICATE">Resolution: DUPLICATE</option>
              </select>
            )}

            <select aria-label="Bulk assignee" value={assigneeChoice} onChange={(e) => setAssigneeChoice(e.target.value)} disabled={disabled || bulkMutation.isPending} className={SELECT_CLASS}>
              <option value="__unchanged__">Assignee: No change</option>
              <option value="__unassigned__">Unassigned</option>
              {members.map((m) => <option key={m.user_id} value={m.user_id}>{m.display_name}</option>)}
            </select>

            {sprintsEnabled && (
              <select aria-label="Bulk sprint" value={sprintChoice} onChange={(e) => setSprintChoice(e.target.value)} disabled={disabled || bulkMutation.isPending} className={SELECT_CLASS}>
                <option value="__unchanged__">Sprint: No change</option>
                <option value="__backlog__">Move to Backlog</option>
                {sprints.filter((s) => s.status === "PLANNED" || s.status === "ACTIVE").map((s) => (
                  <option key={s.id} value={s.id}>{s.name} ({s.status})</option>
                ))}
              </select>
            )}

            <select aria-label="Bulk priority" value={priority} onChange={(e) => setPriority(e.target.value)} disabled={disabled || bulkMutation.isPending} className={SELECT_CLASS}>
              <option value="">Priority: No change</option>
              {TICKET_PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
            </select>

            {labels.length > 0 && (
              <>
                <select aria-label="Bulk label" value={labelId} onChange={(e) => setLabelId(e.target.value)} disabled={disabled || bulkMutation.isPending} className={SELECT_CLASS}>
                  <option value="">Label: No change</option>
                  {labels.map((lbl) => <option key={lbl.id} value={lbl.id}>{lbl.name}</option>)}
                </select>
                {labelId && (
                  <select aria-label="Bulk label mode" value={labelMode} onChange={(e) => setLabelMode(e.target.value as "add" | "remove" | "replace")} className={SELECT_CLASS}>
                    <option value="add">Add label</option>
                    <option value="remove">Remove label</option>
                    <option value="replace">Replace labels</option>
                  </select>
                )}
              </>
            )}

            <button type="submit" disabled={disabled || !hasPendingChange || bulkMutation.isPending} className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover disabled:opacity-50">
              {bulkMutation.isPending ? "Applying..." : `Apply to ${selectedKeys.length} ticket${selectedKeys.length === 1 ? "" : "s"}`}
            </button>
          </div>
        </form>
      )}

      {requestError && (
        <div role="alert" className="p-3 rounded bg-signal-danger-bg text-signal-danger text-xs flex items-center justify-between gap-2">
          <span>{requestError}</span>
          <button type="button" aria-label="Dismiss bulk error" onClick={() => setRequestError(null)}><X className="w-3.5 h-3.5" strokeWidth={1.75} /></button>
        </div>
      )}

      {lastResult && (
        <div role={lastResult.failed_count > 0 ? "alert" : "status"} data-testid="bulk-result-report" className={`p-3 rounded border text-xs space-y-2 ${lastResult.failed_count > 0 ? "bg-signal-blocked-bg border-signal-blocked text-ink-primary" : "bg-signal-success-bg border-signal-success text-signal-success"}`}>
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-medium">
              {lastResult.failed_count > 0 ? (
                <AlertTriangle className="w-4 h-4 text-signal-blocked shrink-0" strokeWidth={1.75} />
              ) : (
                <CheckCircle2 className="w-4 h-4 text-signal-success shrink-0" strokeWidth={1.75} />
              )}
              <span>
                Updated {lastResult.succeeded_count} of {lastResult.total_requested} tickets
                {lastResult.failed_count > 0 ? ` · ${lastResult.failed_count} failed` : ""}
              </span>
            </div>
            <button type="button" aria-label="Dismiss bulk report" onClick={() => setLastResult(null)} className="p-0.5 rounded hover:bg-surface-2">
              <X className="w-3.5 h-3.5" strokeWidth={1.75} />
            </button>
          </div>

          {lastResult.failures.length > 0 && (
            <ul className="space-y-1 pl-6 list-disc text-ink-primary">
              {lastResult.failures.map((f) => (
                <li key={f.ticket_key}>
                  <span className="font-mono font-medium">{f.ticket_key}</span>
                  <span className="mx-1.5 font-mono text-[11px] text-signal-danger">[{f.code}]</span>
                  <span>{f.reason}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
