import { ArrowLeft, ArrowRight, GripVertical } from "lucide-react";
import { DragEvent, KeyboardEvent, ReactNode, useState } from "react";
import { computeTicketTotals, SprintTicketItem } from "./sprintTypes";

export type PaneKind = "backlog" | "sprint";

interface SprintTicketPaneProps {
  pane: PaneKind;
  title: string;
  subtitle?: string;
  tickets: SprintTicketItem[];
  isLoading: boolean;
  capacityPoints?: number | null;
  canMove: boolean;
  isMoving: boolean;
  emptyText: string;
  headerExtra?: ReactNode;
  onMoveTicket: (ticketId: string) => void;
  onDropFromOppositePane: (ticketId: string) => void;
  onOpenTicket: (ticketKey: string) => void;
}

const DRAG_MIME = "application/x-aegis-sprint-ticket";

export function SprintTicketPane({
  pane,
  title,
  subtitle,
  tickets,
  isLoading,
  capacityPoints,
  canMove,
  isMoving,
  emptyText,
  headerExtra,
  onMoveTicket,
  onDropFromOppositePane,
  onOpenTicket,
}: SprintTicketPaneProps) {
  const [dragOver, setDragOver] = useState(false);
  const { count, points } = computeTicketTotals(tickets);

  const hasCapacity = pane === "sprint" && capacityPoints !== null && capacityPoints !== undefined;
  const overCapacity = hasCapacity && points > (capacityPoints ?? 0);
  const capacityPct =
    hasCapacity && (capacityPoints ?? 0) > 0
      ? Math.min(100, Math.round((points / (capacityPoints ?? 1)) * 100))
      : 0;

  const handleDragStart = (e: DragEvent<HTMLDivElement>, ticketId: string) => {
    if (!canMove) return;
    e.dataTransfer.setData(DRAG_MIME, JSON.stringify({ ticketId, sourcePane: pane }));
    e.dataTransfer.effectAllowed = "move";
  };

  const handleDragOver = (e: DragEvent<HTMLElement>) => {
    if (!canMove) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
    if (!dragOver) setDragOver(true);
  };

  const handleDrop = (e: DragEvent<HTMLElement>) => {
    e.preventDefault();
    setDragOver(false);
    if (!canMove) return;
    const raw = e.dataTransfer.getData(DRAG_MIME);
    if (!raw) return;
    try {
      const parsed = JSON.parse(raw) as { ticketId?: string; sourcePane?: PaneKind };
      if (parsed.ticketId && parsed.sourcePane && parsed.sourcePane !== pane) {
        onDropFromOppositePane(parsed.ticketId);
      }
    } catch {
      // Ignore unrelated drag payloads
    }
  };

  const handleRowKeyDown = (e: KeyboardEvent<HTMLDivElement>, ticketId: string) => {
    if (!canMove || isMoving || !e.altKey) return;
    if (pane === "backlog" && e.key === "ArrowRight") {
      e.preventDefault();
      onMoveTicket(ticketId);
    } else if (pane === "sprint" && e.key === "ArrowLeft") {
      e.preventDefault();
      onMoveTicket(ticketId);
    }
  };

  return (
    <section
      aria-label={title}
      data-pane={pane}
      onDragOver={handleDragOver}
      onDragLeave={() => setDragOver(false)}
      onDrop={handleDrop}
      className={`flex flex-col bg-surface-1 border rounded-md transition-colors min-h-80 ${
        dragOver ? "border-accent-primary bg-accent-primary-soft/20" : "border-border-hairline"
      }`}
    >
      <div className="p-3 border-b border-border-hairline space-y-2">
        <div className="flex items-start justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-ink-primary">{title}</h2>
            {subtitle && <p className="text-xs text-ink-muted mt-0.5">{subtitle}</p>}
          </div>
          <div className="flex items-center gap-2 shrink-0 font-mono text-xs">
            <span className="px-2 py-0.5 rounded bg-surface-2 text-ink-secondary">
              {count} {count === 1 ? "ticket" : "tickets"}
            </span>
            <span
              className={`px-2 py-0.5 rounded ${
                overCapacity
                  ? "bg-signal-blocked-bg text-signal-blocked font-semibold"
                  : "bg-surface-2 text-ink-primary"
              }`}
            >
              {points}
              {hasCapacity ? ` / ${capacityPoints}` : ""} pts
            </span>
          </div>
        </div>

        {hasCapacity && (
          <div className="space-y-1">
            <div className="h-1.5 w-full rounded bg-surface-2 overflow-hidden">
              <div
                className={`h-full transition-all ${
                  overCapacity ? "bg-signal-blocked" : "bg-accent-primary"
                }`}
                style={{ width: `${capacityPct}%` }}
              />
            </div>
            {overCapacity && (
              <p className="text-[11px] text-signal-blocked">
                Over capacity by {points - (capacityPoints ?? 0)} pts
              </p>
            )}
          </div>
        )}

        {headerExtra}
      </div>

      <div className="flex-1 p-2 space-y-1.5 overflow-y-auto">
        {isLoading ? (
          <div aria-busy="true" className="space-y-2 p-2">
            <div className="h-10 rounded bg-surface-2 animate-pulse" />
            <div className="h-10 rounded bg-surface-2 animate-pulse" />
          </div>
        ) : tickets.length === 0 ? (
          <div className="p-6 text-center text-xs text-ink-muted border border-dashed border-border-hairline rounded">
            {emptyText}
          </div>
        ) : (
          tickets.map((ticket) => (
            <div
              key={ticket.id}
              tabIndex={0}
              draggable={canMove && !isMoving}
              onDragStart={(e) => handleDragStart(e, ticket.id)}
              onKeyDown={(e) => handleRowKeyDown(e, ticket.id)}
              data-ticket-key={ticket.key}
              className="flex items-center gap-2 px-2.5 py-2 rounded border border-border-hairline bg-surface-canvas hover:bg-surface-2 focus:outline-none focus:border-accent-primary text-xs"
            >
              {canMove && (
                <GripVertical className="w-3.5 h-3.5 text-ink-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
              )}
              <button
                type="button"
                onClick={() => onOpenTicket(ticket.key)}
                className="font-mono text-accent-primary hover:underline shrink-0"
              >
                {ticket.key}
              </button>
              <button
                type="button"
                onClick={() => onOpenTicket(ticket.key)}
                className="text-left text-ink-primary hover:text-accent-primary truncate flex-1 font-medium"
              >
                {ticket.title}
              </button>
              <span className="px-1.5 py-0.5 rounded bg-surface-2 font-mono text-[11px] text-ink-secondary shrink-0">
                {ticket.status_key}
              </span>
              <span className="w-10 text-right font-mono text-ink-secondary shrink-0">
                {ticket.story_points ?? "—"} pt
              </span>
              {canMove && (
                <button
                  type="button"
                  disabled={isMoving}
                  aria-label={
                    pane === "backlog"
                      ? `Move ${ticket.key} to sprint`
                      : `Remove ${ticket.key} from sprint`
                  }
                  onClick={() => onMoveTicket(ticket.id)}
                  className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-3 disabled:opacity-40 shrink-0"
                >
                  {pane === "backlog" ? (
                    <ArrowRight className="w-3.5 h-3.5" strokeWidth={1.75} />
                  ) : (
                    <ArrowLeft className="w-3.5 h-3.5" strokeWidth={1.75} />
                  )}
                </button>
              )}
            </div>
          ))
        )}
      </div>
    </section>
  );
}
