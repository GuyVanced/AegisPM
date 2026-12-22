import {
  AlertOctagon,
  AlertTriangle,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Bug,
  CheckSquare,
  CircleDot,
  Flame,
  Layers,
  Minus,
  RotateCcw,
} from "lucide-react";
import { DragEvent, KeyboardEvent } from "react";
import type { BoardTicket, DensityMode } from "./boardTypes";

export interface BoardCardProps {
  ticket: BoardTicket;
  assigneeName: string | null;
  sprintsEnabled: boolean;
  density: DensityMode;
  canMove: boolean;
  canMoveLeft: boolean;
  canMoveRight: boolean;
  canMoveUp: boolean;
  canMoveDown: boolean;
  onOpenTicket: (ticketKey: string) => void;
  onMoveColumn: (ticket: BoardTicket, direction: "left" | "right") => void;
  onReorderWithinColumn: (ticket: BoardTicket, direction: "up" | "down") => void;
  onDragStart: (e: DragEvent<HTMLElement>, ticket: BoardTicket) => void;
}

function PriorityBadge({ priority }: { priority: string }) {
  if (priority === "URGENT") {
    return (
      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[11px] font-medium bg-signal-danger-bg text-signal-danger">
        <Flame className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
        <span>Urgent</span>
      </span>
    );
  }
  if (priority === "HIGH") {
    return (
      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[11px] font-medium bg-signal-blocked-bg text-signal-blocked">
        <AlertTriangle className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
        <span>High</span>
      </span>
    );
  }
  if (priority === "LOW") {
    return (
      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[11px] font-medium bg-surface-2 text-ink-muted">
        <Minus className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
        <span>Low</span>
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[11px] font-medium bg-signal-review-bg text-signal-review">
      <CircleDot className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
      <span>Medium</span>
    </span>
  );
}

function TypeIcon({ type }: { type: string }) {
  if (type === "BUG") return <Bug className="w-3.5 h-3.5 text-signal-danger shrink-0" strokeWidth={1.75} aria-hidden="true" />;
  if (type === "EPIC") return <Layers className="w-3.5 h-3.5 text-accent-primary shrink-0" strokeWidth={1.75} aria-hidden="true" />;
  return <CheckSquare className="w-3.5 h-3.5 text-ink-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />;
}

export function BoardCard({
  ticket,
  assigneeName,
  sprintsEnabled,
  density,
  canMove,
  canMoveLeft,
  canMoveRight,
  canMoveUp,
  canMoveDown,
  onOpenTicket,
  onMoveColumn,
  onReorderWithinColumn,
  onDragStart,
}: BoardCardProps) {
  const handleKeyDown = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key === "Enter" && e.target === e.currentTarget) {
      e.preventDefault();
      onOpenTicket(ticket.key);
      return;
    }
    if (!e.altKey || !canMove) return;
    if (e.key === "ArrowLeft" && canMoveLeft) {
      e.preventDefault();
      onMoveColumn(ticket, "left");
    } else if (e.key === "ArrowRight" && canMoveRight) {
      e.preventDefault();
      onMoveColumn(ticket, "right");
    } else if (e.key === "ArrowUp" && canMoveUp) {
      e.preventDefault();
      onReorderWithinColumn(ticket, "up");
    } else if (e.key === "ArrowDown" && canMoveDown) {
      e.preventDefault();
      onReorderWithinColumn(ticket, "down");
    }
  };

  const isCompact = density === "compact";

  return (
    <article
      tabIndex={0}
      draggable={canMove}
      data-ticket-key={ticket.key}
      onDragStart={(e) => onDragStart(e, ticket)}
      onKeyDown={handleKeyDown}
      aria-label={`${ticket.key} ${ticket.title}, status ${ticket.status_key}, priority ${ticket.priority}`}
      className={`group rounded-md border bg-surface-1 transition-colors focus:outline-none focus:ring-2 focus:ring-border-focus ${
        ticket.status_key === "BLOCKED"
          ? "border-signal-blocked"
          : "border-border-hairline hover:border-border-strong"
      } ${isCompact ? "p-2 space-y-1.5" : "p-3 space-y-2"} ${canMove ? "cursor-grab active:cursor-grabbing" : ""}`}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 min-w-0">
          <TypeIcon type={ticket.type} />
          <button
            type="button"
            onClick={() => onOpenTicket(ticket.key)}
            className="font-mono text-xs font-medium text-accent-primary hover:underline truncate"
          >
            {ticket.key}
          </button>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          {sprintsEnabled && ticket.story_points !== null && (
            <span
              data-testid={`card-points-${ticket.key}`}
              className="px-1.5 py-0.5 rounded bg-surface-2 font-mono text-[11px] text-ink-secondary"
            >
              {ticket.story_points} pts
            </span>
          )}
          <PriorityBadge priority={ticket.priority} />
        </div>
      </div>

      <button
        type="button"
        onClick={() => onOpenTicket(ticket.key)}
        className={`block w-full text-left font-medium text-ink-primary hover:text-accent-primary leading-snug ${
          isCompact ? "text-xs" : "text-sm"
        }`}
      >
        {ticket.title}
      </button>

      {ticket.blocker_reason && (
        <div className="flex items-start gap-1.5 px-2 py-1 rounded bg-signal-blocked-bg text-signal-blocked text-[11px]">
          <AlertOctagon className="w-3.5 h-3.5 shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
          <span className="line-clamp-2">{ticket.blocker_reason}</span>
        </div>
      )}

      {!isCompact && ticket.labels.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {ticket.labels.slice(0, 3).map((lbl) => (
            <span
              key={lbl.id}
              className="px-1.5 py-0.5 rounded bg-surface-2 text-[11px] text-ink-secondary"
            >
              {lbl.name}
            </span>
          ))}
        </div>
      )}

      <div className="flex items-center justify-between gap-2 pt-1 border-t border-border-hairline text-[11px] text-ink-muted">
        <div className="flex items-center gap-2 min-w-0">
          <span className="truncate">{assigneeName ?? "Unassigned"}</span>
          {ticket.subtask_summary.total > 0 && (
            <span className="font-mono shrink-0">
              {ticket.subtask_summary.completed}/{ticket.subtask_summary.total}
            </span>
          )}
          {sprintsEnabled && ticket.rollover_count > 0 && (
            <span
              title={`Rolled over ${ticket.rollover_count} time(s)`}
              className="inline-flex items-center gap-0.5 text-signal-blocked font-mono shrink-0"
            >
              <RotateCcw className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
              {ticket.rollover_count}
            </span>
          )}
        </div>

        {canMove && (
          <div className="inline-flex items-center gap-0.5 shrink-0">
            <button
              type="button"
              aria-label={`Move ${ticket.key} left`}
              disabled={!canMoveLeft}
              onClick={() => onMoveColumn(ticket, "left")}
              className="p-0.5 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-2 disabled:opacity-30"
            >
              <ArrowLeft className="w-3 h-3" strokeWidth={1.75} />
            </button>
            <button
              type="button"
              aria-label={`Move ${ticket.key} up`}
              disabled={!canMoveUp}
              onClick={() => onReorderWithinColumn(ticket, "up")}
              className="p-0.5 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-2 disabled:opacity-30"
            >
              <ArrowUp className="w-3 h-3" strokeWidth={1.75} />
            </button>
            <button
              type="button"
              aria-label={`Move ${ticket.key} down`}
              disabled={!canMoveDown}
              onClick={() => onReorderWithinColumn(ticket, "down")}
              className="p-0.5 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-2 disabled:opacity-30"
            >
              <ArrowDown className="w-3 h-3" strokeWidth={1.75} />
            </button>
            <button
              type="button"
              aria-label={`Move ${ticket.key} right`}
              disabled={!canMoveRight}
              onClick={() => onMoveColumn(ticket, "right")}
              className="p-0.5 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-2 disabled:opacity-30"
            >
              <ArrowRight className="w-3 h-3" strokeWidth={1.75} />
            </button>
          </div>
        )}
      </div>
    </article>
  );
}
