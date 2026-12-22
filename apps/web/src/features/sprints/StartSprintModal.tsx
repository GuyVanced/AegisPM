import { AlertCircle, AlertTriangle, Play, X } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import { SprintRead, SprintStartPayload } from "./sprintTypes";

interface StartSprintModalProps {
  open: boolean;
  sprint: SprintRead | null;
  ticketCount: number;
  committedPoints: number;
  isSubmitting: boolean;
  errorMessage: string | null;
  onClose: () => void;
  onConfirm: (payload: SprintStartPayload) => void;
}

const INPUT_CLASS =
  "w-full h-9 px-2.5 text-sm rounded bg-surface-canvas border border-border-strong text-ink-primary focus:outline-none focus:border-accent-primary";

export function StartSprintModal({
  open,
  sprint,
  ticketCount,
  committedPoints,
  isSubmitting,
  errorMessage,
  onClose,
  onConfirm,
}: StartSprintModalProps) {
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [goal, setGoal] = useState("");
  const [validationError, setValidationError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || !sprint) return;
    setStartDate(sprint.start_date ?? "");
    setEndDate(sprint.end_date ?? "");
    setGoal(sprint.goal ?? "");
    setValidationError(null);
  }, [open, sprint]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open || !sprint) return null;

  const overCapacity =
    sprint.capacity_points !== null && committedPoints > sprint.capacity_points;
  const displayError = validationError ?? errorMessage;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (startDate && endDate && endDate < startDate) {
      setValidationError("End date must be on or after start date.");
      return;
    }
    setValidationError(null);
    onConfirm({
      start_date: startDate || null,
      end_date: endDate || null,
      goal: goal.trim(),
    });
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="start-sprint-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-surface-canvas/80 p-4"
    >
      <div className="w-full max-w-md bg-surface-1 border border-border-strong rounded-md shadow-lg">
        <div className="flex items-center justify-between px-4 py-3 border-b border-border-hairline">
          <h2 id="start-sprint-modal-title" className="text-sm font-semibold text-ink-primary">
            Start Sprint: {sprint.name}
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

        <form onSubmit={handleSubmit} className="p-4 space-y-3">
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
              <div className="text-ink-muted">Tickets</div>
              <div className="font-mono font-semibold text-sm text-ink-primary mt-0.5">
                {ticketCount}
              </div>
            </div>
            <div>
              <div className="text-ink-muted">Committed Points</div>
              <div className="font-mono font-semibold text-sm text-ink-primary mt-0.5">
                {committedPoints}
                {sprint.capacity_points !== null ? ` / ${sprint.capacity_points}` : ""}
              </div>
            </div>
          </div>

          {overCapacity && (
            <div className="p-2.5 rounded bg-signal-blocked-bg text-signal-blocked text-xs flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} />
              <span>
                Committed points ({committedPoints}) exceed capacity ({sprint.capacity_points}).
              </span>
            </div>
          )}

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <label htmlFor="start-sprint-start" className="block text-xs font-medium text-ink-secondary">
                Start Date
              </label>
              <input
                id="start-sprint-start"
                aria-label="Start date"
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="start-sprint-end" className="block text-xs font-medium text-ink-secondary">
                End Date
              </label>
              <input
                id="start-sprint-end"
                aria-label="End date"
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
          </div>

          <div className="space-y-1">
            <label htmlFor="start-sprint-goal" className="block text-xs font-medium text-ink-secondary">
              Sprint Goal
            </label>
            <textarea
              id="start-sprint-goal"
              aria-label="Sprint goal"
              rows={2}
              maxLength={2000}
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              className="w-full px-2.5 py-2 text-sm rounded bg-surface-canvas border border-border-strong text-ink-primary focus:outline-none focus:border-accent-primary"
            />
          </div>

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
              className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover inline-flex items-center gap-1.5 disabled:opacity-50"
            >
              <Play className="w-3.5 h-3.5" strokeWidth={1.75} />
              <span>{isSubmitting ? "Starting..." : "Confirm Start"}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
