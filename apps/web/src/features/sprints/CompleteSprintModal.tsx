import { AlertCircle, CheckCircle2, X } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import {
  RolloverDestination,
  SprintCompletePayload,
  SprintCompleteResponse,
  SprintRead,
} from "./sprintTypes";

interface CompleteSprintModalProps {
  open: boolean;
  sprint: SprintRead | null;
  plannedTargets: SprintRead[];
  isSubmitting: boolean;
  errorMessage: string | null;
  completionResult: SprintCompleteResponse | null;
  onClose: () => void;
  onConfirm: (payload: SprintCompletePayload) => void;
}

export function CompleteSprintModal({
  open,
  sprint,
  plannedTargets,
  isSubmitting,
  errorMessage,
  completionResult,
  onClose,
  onConfirm,
}: CompleteSprintModalProps) {
  const [destination, setDestination] = useState<RolloverDestination>("BACKLOG");
  const [targetSprintId, setTargetSprintId] = useState("");
  const [validationError, setValidationError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setDestination("BACKLOG");
    setTargetSprintId(plannedTargets[0]?.id ?? "");
    setValidationError(null);
  }, [open, plannedTargets]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open || !sprint) return null;

  const hasPlannedTargets = plannedTargets.length > 0;
  const displayError = validationError ?? errorMessage;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (destination === "NEXT_SPRINT" && !targetSprintId) {
      setValidationError("Select a planned sprint for rollover.");
      return;
    }
    setValidationError(null);
    onConfirm({
      rollover_destination: destination,
      target_sprint_id: destination === "NEXT_SPRINT" ? targetSprintId : null,
    });
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="complete-sprint-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-surface-canvas/80 p-4"
    >
      <div className="w-full max-w-md bg-surface-1 border border-border-strong rounded-md shadow-lg">
        <div className="flex items-center justify-between px-4 py-3 border-b border-border-hairline">
          <h2 id="complete-sprint-modal-title" className="text-sm font-semibold text-ink-primary">
            {completionResult ? "Sprint Completed" : `Complete Sprint: ${sprint.name}`}
          </h2>
          <button
            type="button"
            aria-label="Close modal"
            onClick={onClose}
            className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-2"
          >
            <X className="w-4 h-4" strokeWidth={1.75} />
          </button>
        </div>

        {completionResult ? (
          <div className="p-4 space-y-4">
            <div className="flex items-start gap-2.5 p-3 rounded bg-surface-2 border border-border-hairline text-xs">
              <CheckCircle2 className="w-4 h-4 text-accent-primary shrink-0 mt-0.5" strokeWidth={1.75} />
              <div className="space-y-1">
                <p className="font-medium text-ink-primary">
                  Immutable snapshot frozen ({completionResult.snapshot.completed_points} /{" "}
                  {completionResult.snapshot.total_points} pts completed)
                </p>
                <p className="text-ink-secondary">
                  Rolled over {completionResult.rolled_over_ticket_count} ticket(s) to{" "}
                  {completionResult.rollover_destination === "NEXT_SPRINT"
                    ? "the selected planned sprint"
                    : "Backlog"}
                  .
                </p>
              </div>
            </div>

            {completionResult.rolled_over_ticket_keys.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-xs font-medium text-ink-secondary">Rolled-over Tickets</div>
                <div className="flex flex-wrap gap-1.5">
                  {completionResult.rolled_over_ticket_keys.map((key) => (
                    <span
                      key={key}
                      className="px-2 py-0.5 rounded bg-surface-2 border border-border-hairline font-mono text-xs text-ink-primary"
                    >
                      {key}
                    </span>
                  ))}
                </div>
              </div>
            )}

            <div className="flex justify-end pt-2 border-t border-border-hairline">
              <button
                type="button"
                onClick={onClose}
                className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover"
              >
                Done
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="p-4 space-y-4">
            {displayError && (
              <div
                role="alert"
                className="p-2.5 rounded bg-signal-danger-bg text-signal-danger text-xs flex items-start gap-2"
              >
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} />
                <span>{displayError}</span>
              </div>
            )}

            <div className="grid grid-cols-2 gap-3 p-3 rounded bg-surface-2 border border-border-hairline text-xs">
              <div>
                <div className="text-ink-muted">Completed</div>
                <div className="font-mono font-semibold text-sm text-ink-primary mt-0.5">
                  {sprint.metrics.completed_tickets} ({sprint.metrics.completed_points} pts)
                </div>
              </div>
              <div>
                <div className="text-ink-muted">Incomplete (Rollover)</div>
                <div className="font-mono font-semibold text-sm text-ink-primary mt-0.5">
                  {sprint.metrics.incomplete_tickets} ({sprint.metrics.incomplete_points} pts)
                </div>
              </div>
            </div>

            <fieldset className="space-y-2.5">
              <legend className="text-xs font-medium text-ink-secondary">
                Move incomplete tickets to
              </legend>

              <label className="flex items-start gap-2 p-2.5 rounded border border-border-hairline bg-surface-canvas cursor-pointer">
                <input
                  type="radio"
                  name="rollover-destination"
                  value="BACKLOG"
                  checked={destination === "BACKLOG"}
                  onChange={() => setDestination("BACKLOG")}
                  className="mt-0.5"
                />
                <div className="text-xs">
                  <div className="font-medium text-ink-primary">Backlog</div>
                  <div className="text-ink-secondary">
                    Return unfinished tickets to the project backlog.
                  </div>
                </div>
              </label>

              <label
                className={`flex items-start gap-2 p-2.5 rounded border border-border-hairline bg-surface-canvas ${
                  hasPlannedTargets ? "cursor-pointer" : "opacity-60 cursor-not-allowed"
                }`}
              >
                <input
                  type="radio"
                  name="rollover-destination"
                  value="NEXT_SPRINT"
                  disabled={!hasPlannedTargets}
                  checked={destination === "NEXT_SPRINT"}
                  onChange={() => setDestination("NEXT_SPRINT")}
                  className="mt-0.5"
                />
                <div className="text-xs flex-1 space-y-2">
                  <div>
                    <div className="font-medium text-ink-primary">Next Planned Sprint</div>
                    <div className="text-ink-secondary">
                      {hasPlannedTargets
                        ? "Move unfinished tickets directly into another planned sprint."
                        : "Create a planned sprint first to enable sprint-to-sprint rollover."}
                    </div>
                  </div>
                  {destination === "NEXT_SPRINT" && hasPlannedTargets && (
                    <select
                      aria-label="Target planned sprint"
                      value={targetSprintId}
                      onChange={(e) => setTargetSprintId(e.target.value)}
                      className="w-full h-8 px-2 text-xs rounded bg-surface-1 border border-border-strong text-ink-primary"
                    >
                      {plannedTargets.map((target) => (
                        <option key={target.id} value={target.id}>
                          {target.name}
                        </option>
                      ))}
                    </select>
                  )}
                </div>
              </label>
            </fieldset>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-border-hairline">
              <button
                type="button"
                onClick={onClose}
                className="h-8 px-3 rounded text-xs font-medium border border-border-strong bg-surface-canvas text-ink-secondary hover:bg-surface-2"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSubmitting}
                className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover disabled:opacity-50"
              >
                {isSubmitting ? "Completing..." : "Complete & Rollover"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
