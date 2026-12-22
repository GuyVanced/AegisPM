import { AlertCircle, X } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import { SprintCreatePayload, SprintRead, SprintUpdatePayload } from "./sprintTypes";

interface SprintFormModalProps {
  open: boolean;
  mode: "create" | "edit";
  initialSprint?: SprintRead | null;
  isSubmitting: boolean;
  errorMessage: string | null;
  onClose: () => void;
  onSubmit: (payload: SprintCreatePayload | SprintUpdatePayload) => void;
}

const INPUT_CLASS =
  "w-full h-9 px-2.5 text-sm rounded bg-surface-canvas border border-border-strong text-ink-primary focus:outline-none focus:border-accent-primary";

export function SprintFormModal({
  open,
  mode,
  initialSprint,
  isSubmitting,
  errorMessage,
  onClose,
  onSubmit,
}: SprintFormModalProps) {
  const [name, setName] = useState("");
  const [goal, setGoal] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [capacityPoints, setCapacityPoints] = useState("");
  const [validationError, setValidationError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setName(mode === "edit" && initialSprint ? initialSprint.name : "");
    setGoal(mode === "edit" && initialSprint ? initialSprint.goal : "");
    setStartDate(mode === "edit" && initialSprint?.start_date ? initialSprint.start_date : "");
    setEndDate(mode === "edit" && initialSprint?.end_date ? initialSprint.end_date : "");
    setCapacityPoints(
      mode === "edit" && initialSprint?.capacity_points !== null && initialSprint?.capacity_points !== undefined
        ? String(initialSprint.capacity_points)
        : ""
    );
    setValidationError(null);
  }, [open, mode, initialSprint]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmedName = name.trim();
    if (!trimmedName) {
      setValidationError("Sprint name is required.");
      return;
    }
    if (startDate && endDate && endDate < startDate) {
      setValidationError("End date must be on or after start date.");
      return;
    }
    let parsedCapacity: number | null = null;
    if (capacityPoints.trim() !== "") {
      const n = Number(capacityPoints);
      if (!Number.isInteger(n) || n < 0) {
        setValidationError("Capacity points must be a non-negative integer.");
        return;
      }
      parsedCapacity = n;
    }
    setValidationError(null);
    onSubmit({
      name: trimmedName,
      goal: goal.trim(),
      start_date: startDate || null,
      end_date: endDate || null,
      capacity_points: parsedCapacity,
    });
  };

  const displayError = validationError ?? errorMessage;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="sprint-form-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-surface-canvas/80 p-4"
    >
      <div className="w-full max-w-md bg-surface-1 border border-border-strong rounded-md shadow-lg">
        <div className="flex items-center justify-between px-4 py-3 border-b border-border-hairline">
          <h2 id="sprint-form-modal-title" className="text-sm font-semibold text-ink-primary">
            {mode === "create" ? "Create Sprint" : "Edit Sprint"}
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

          <div className="space-y-1">
            <label htmlFor="sprint-name-input" className="block text-xs font-medium text-ink-secondary">
              Sprint Name
            </label>
            <input
              id="sprint-name-input"
              aria-label="Sprint name"
              type="text"
              maxLength={120}
              required
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Sprint 14 — Checkout Hardening"
              className={INPUT_CLASS}
            />
          </div>

          <div className="space-y-1">
            <label htmlFor="sprint-goal-input" className="block text-xs font-medium text-ink-secondary">
              Goal
            </label>
            <textarea
              id="sprint-goal-input"
              aria-label="Sprint goal"
              rows={3}
              maxLength={2000}
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              placeholder="What outcome should this sprint achieve?"
              className="w-full px-2.5 py-2 text-sm rounded bg-surface-canvas border border-border-strong text-ink-primary focus:outline-none focus:border-accent-primary"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <label htmlFor="sprint-start-input" className="block text-xs font-medium text-ink-secondary">
                Start Date
              </label>
              <input
                id="sprint-start-input"
                aria-label="Start date"
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="sprint-end-input" className="block text-xs font-medium text-ink-secondary">
                End Date
              </label>
              <input
                id="sprint-end-input"
                aria-label="End date"
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
          </div>

          <div className="space-y-1">
            <label htmlFor="sprint-capacity-input" className="block text-xs font-medium text-ink-secondary">
              Capacity (Points)
            </label>
            <input
              id="sprint-capacity-input"
              aria-label="Capacity points"
              type="number"
              min={0}
              step={1}
              value={capacityPoints}
              onChange={(e) => setCapacityPoints(e.target.value)}
              placeholder="Optional target points"
              className={`${INPUT_CLASS} font-mono`}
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
              className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover disabled:opacity-50"
            >
              {isSubmitting ? "Saving..." : mode === "create" ? "Create Sprint" : "Save Sprint"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
