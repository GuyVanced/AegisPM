import { AlertTriangle, X } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import type { BoardTransitionInput, PendingGuardTransition } from "./boardTypes";

export interface TransitionGuardModalProps {
  pending: PendingGuardTransition;
  isSubmitting: boolean;
  onConfirm: (payload: BoardTransitionInput) => void;
  onCancel: () => void;
}

const RESOLUTIONS = ["FIXED", "DONE", "WONT_FIX", "DUPLICATE", "CANNOT_REPRODUCE"] as const;
const INPUT_CLASS =
  "w-full h-9 px-2.5 text-sm rounded bg-surface-canvas border border-border-strong text-ink-primary focus:outline-none focus:ring-2 focus:ring-border-focus";

export function TransitionGuardModal({
  pending,
  isSubmitting,
  onConfirm,
  onCancel,
}: TransitionGuardModalProps) {
  const [blockerReason, setBlockerReason] = useState(pending.ticket.blocker_reason ?? "");
  const [resolution, setResolution] = useState(
    pending.ticket.resolution ?? (pending.targetStatus === "CANCELLED" ? "WONT_FIX" : "FIXED")
  );
  const [reason, setReason] = useState("");
  const [fastClose, setFastClose] = useState(pending.allowFastClose);
  const [overrideSubtasks, setOverrideSubtasks] = useState(false);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCancel();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onCancel]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const payload: BoardTransitionInput = {
      to_status: pending.targetStatus,
    };
    if (pending.requiresBlockerReason) {
      payload.blocker_reason = blockerReason.trim();
    }
    if (pending.requiresResolution) {
      payload.resolution = resolution.trim();
    }
    if (pending.requiresReason || reason.trim().length > 0) {
      payload.reason = reason.trim();
    }
    if (pending.allowFastClose && fastClose) {
      payload.fast_close = true;
    }
    if (pending.unfinishedSubtasks > 0 && overrideSubtasks) {
      payload.override_unfinished_subtasks = true;
    }
    onConfirm(payload);
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="transition-guard-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-surface-inverse/50 p-4"
    >
      <div className="w-full max-w-md bg-surface-1 border border-border-strong rounded-lg shadow-lg p-5 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="transition-guard-title" className="text-base font-semibold text-ink-primary">
              Move <span className="font-mono">{pending.ticket.key}</span> to {pending.targetDisplayName}
            </h2>
            <p className="text-xs text-ink-secondary mt-0.5">
              Provide the required workflow guard details before completing this transition.
            </p>
          </div>
          <button
            type="button"
            onClick={onCancel}
            aria-label="Close transition dialog"
            className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-2"
          >
            <X className="w-4 h-4" strokeWidth={1.75} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          {pending.requiresBlockerReason && (
            <div className="space-y-1">
              <label htmlFor="board-blocker-reason" className="block text-xs font-medium text-ink-primary">
                Blocker reason
              </label>
              <textarea
                id="board-blocker-reason"
                required
                minLength={5}
                rows={3}
                value={blockerReason}
                onChange={(e) => setBlockerReason(e.target.value)}
                placeholder="Describe what is blocking this ticket (minimum 5 characters)"
                className="w-full px-2.5 py-2 text-sm rounded bg-surface-canvas border border-border-strong text-ink-primary focus:outline-none focus:ring-2 focus:ring-border-focus"
              />
            </div>
          )}

          {pending.requiresResolution && (
            <div className="space-y-1">
              <label htmlFor="board-resolution" className="block text-xs font-medium text-ink-primary">
                Resolution
              </label>
              <select
                id="board-resolution"
                required
                value={resolution}
                onChange={(e) => setResolution(e.target.value)}
                className={INPUT_CLASS}
              >
                {RESOLUTIONS.map((res) => (
                  <option key={res} value={res}>
                    {res}
                  </option>
                ))}
              </select>
            </div>
          )}

          {pending.requiresReason && (
            <div className="space-y-1">
              <label htmlFor="board-transition-reason" className="block text-xs font-medium text-ink-primary">
                Transition reason
              </label>
              <input
                id="board-transition-reason"
                type="text"
                required
                minLength={5}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Explain why this ticket is being moved (minimum 5 characters)"
                className={INPUT_CLASS}
              />
            </div>
          )}

          {pending.allowFastClose && (
            <label className="flex items-center gap-2 text-xs text-ink-secondary">
              <input
                type="checkbox"
                checked={fastClose}
                onChange={(e) => setFastClose(e.target.checked)}
                className="rounded border-border-strong"
              />
              <span>Fast-close directly to Done (Project Lead / Admin)</span>
            </label>
          )}

          {pending.unfinishedSubtasks > 0 && (
            <div className="p-2.5 rounded bg-signal-blocked-bg text-signal-blocked text-xs space-y-2">
              <div className="flex items-center gap-1.5 font-medium">
                <AlertTriangle className="w-4 h-4 shrink-0" strokeWidth={1.75} />
                <span>{pending.unfinishedSubtasks} unfinished subtask(s) remaining.</span>
              </div>
              <label className="flex items-center gap-2 text-ink-primary">
                <input
                  type="checkbox"
                  checked={overrideSubtasks}
                  onChange={(e) => setOverrideSubtasks(e.target.checked)}
                  className="rounded border-border-strong"
                />
                <span>Override unfinished subtasks check</span>
              </label>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-border-hairline">
            <button
              type="button"
              onClick={onCancel}
              className="h-8 px-3 rounded text-xs font-medium border border-border-strong bg-surface-1 text-ink-secondary hover:text-ink-primary"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover disabled:opacity-50"
            >
              {isSubmitting ? "Moving..." : "Confirm Move"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
