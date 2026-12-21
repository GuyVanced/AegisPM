import { FormEvent, useEffect, useMemo, useState } from "react";
import type { AllowedTransitionRead, TicketDetailResponse, TransitionInput } from "./ticketDetailTypes";

export interface TicketStatusControlProps {
  ticket: TicketDetailResponse;
  statuses: Array<{ status_key: string; display_name: string }>;
  allowedTransitions: AllowedTransitionRead[];
  isTransitioning: boolean;
  onTransition: (payload: TransitionInput) => void;
}

const INPUT_CLASS =
  "w-full h-8 px-2 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary disabled:opacity-60";

export function TicketStatusControl({
  ticket,
  statuses,
  allowedTransitions,
  isTransitioning,
  onTransition,
}: TicketStatusControlProps) {
  const [pendingTransition, setPendingTransition] = useState<AllowedTransitionRead | null>(null);
  const [blockerReason, setBlockerReason] = useState("");
  const [resolution, setResolution] = useState("FIXED");
  const [reason, setReason] = useState("");

  useEffect(() => {
    setPendingTransition(null);
  }, [ticket.id, ticket.status_key]);

  const statusNameMap = useMemo(() => {
    const map = new Map<string, string>();
    for (const st of statuses) map.set(st.status_key, st.display_name);
    return map;
  }, [statuses]);

  const statusLabel = (key: string) => statusNameMap.get(key) ?? key;

  const handleStatusSelect = (nextStatus: string) => {
    if (nextStatus === ticket.status_key) return;
    const rule = allowedTransitions.find((t) => t.to_status === nextStatus);
    if (!rule) return;
    if (
      rule.requires_blocker_reason ||
      rule.requires_resolution ||
      rule.requires_reason ||
      rule.requires_fast_close
    ) {
      setPendingTransition(rule);
      setBlockerReason(ticket.blocker_reason ?? "");
      setResolution(ticket.resolution ?? "FIXED");
      setReason("");
      return;
    }
    onTransition({ to_status: nextStatus });
  };

  const handleConfirm = (e: FormEvent) => {
    e.preventDefault();
    if (!pendingTransition) return;
    const payload: TransitionInput = {
      to_status: pendingTransition.to_status,
    };
    if (pendingTransition.requires_blocker_reason) payload.blocker_reason = blockerReason.trim();
    if (pendingTransition.requires_resolution) payload.resolution = resolution.trim();
    if (pendingTransition.requires_reason) payload.reason = reason.trim();
    if (pendingTransition.requires_fast_close) payload.fast_close = true;
    onTransition(payload);
    setPendingTransition(null);
  };

  return (
    <div className="space-y-1.5">
      <label htmlFor="ticket-status-select" className="block text-[11px] font-medium text-ink-muted">
        Status
      </label>
      <select
        id="ticket-status-select"
        aria-label="Ticket status"
        disabled={isTransitioning || allowedTransitions.length === 0}
        value={pendingTransition?.to_status ?? ticket.status_key}
        onChange={(e) => handleStatusSelect(e.target.value)}
        className={INPUT_CLASS}
      >
        <option value={ticket.status_key}>{statusLabel(ticket.status_key)}</option>
        {allowedTransitions
          .filter((t) => t.to_status !== ticket.status_key)
          .map((t) => (
            <option key={t.to_status} value={t.to_status}>
              {statusLabel(t.to_status)}
            </option>
          ))}
      </select>

      {pendingTransition && (
        <form
          onSubmit={handleConfirm}
          className="mt-2 p-2.5 rounded border border-border-strong bg-surface-2 space-y-2"
        >
          <div className="font-medium text-ink-primary">
            Move to {statusLabel(pendingTransition.to_status)}
          </div>
          {pendingTransition.requires_blocker_reason && (
            <input
              type="text"
              required
              aria-label="Blocker reason"
              placeholder="Blocker reason (required)"
              value={blockerReason}
              onChange={(e) => setBlockerReason(e.target.value)}
              className={INPUT_CLASS}
            />
          )}
          {pendingTransition.requires_resolution && (
            <input
              type="text"
              required
              aria-label="Resolution"
              placeholder="Resolution (e.g. FIXED, WONT_FIX)"
              value={resolution}
              onChange={(e) => setResolution(e.target.value)}
              className={INPUT_CLASS}
            />
          )}
          {pendingTransition.requires_reason && (
            <input
              type="text"
              required
              aria-label="Transition reason"
              placeholder="Reason (required)"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className={INPUT_CLASS}
            />
          )}
          <div className="flex items-center justify-end gap-1.5">
            <button
              type="button"
              onClick={() => setPendingTransition(null)}
              className="h-7 px-2 rounded border border-border-strong bg-surface-1 text-ink-secondary hover:text-ink-primary"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isTransitioning}
              className="h-7 px-2.5 rounded bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover font-medium disabled:opacity-50"
            >
              Confirm Transition
            </button>
          </div>
        </form>
      )}

      {ticket.blocker_reason && (
        <p className="text-[11px] text-signal-blocked">Blocked: {ticket.blocker_reason}</p>
      )}
    </div>
  );
}
