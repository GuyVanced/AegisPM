import { AlertTriangle } from "lucide-react";
import { DragEvent, useState } from "react";
import { BoardCard } from "./BoardCard";
import type { BoardTicket, BoardWorkflowStatus, DensityMode } from "./boardTypes";

export interface BoardColumnProps {
  status: BoardWorkflowStatus;
  columnIndex: number;
  totalColumns: number;
  tickets: BoardTicket[];
  totalColumnCount: number;
  showHeader: boolean;
  memberMap: Map<string, string>;
  sprintsEnabled: boolean;
  density: DensityMode;
  canMove: boolean;
  onOpenTicket: (ticketKey: string) => void;
  onDropTicket: (ticketKey: string, targetStatus: string) => void;
  onMoveColumn: (ticket: BoardTicket, direction: "left" | "right") => void;
  onReorderWithinColumn: (ticket: BoardTicket, direction: "up" | "down") => void;
  onDragStartTicket: (e: DragEvent<HTMLElement>, ticket: BoardTicket) => void;
}

export function BoardColumn({
  status,
  columnIndex,
  totalColumns,
  tickets,
  totalColumnCount,
  showHeader,
  memberMap,
  sprintsEnabled,
  density,
  canMove,
  onOpenTicket,
  onDropTicket,
  onMoveColumn,
  onReorderWithinColumn,
  onDragStartTicket,
}: BoardColumnProps) {
  const [isDragOver, setIsDragOver] = useState(false);
  const wipLimit = status.wip_limit;
  const isWipExceeded = wipLimit !== null && totalColumnCount > wipLimit;

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    if (!canMove) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
    if (!isDragOver) setIsDragOver(true);
  };

  const handleDragLeave = () => {
    setIsDragOver(false);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(false);
    if (!canMove) return;
    const ticketKey = e.dataTransfer.getData("text/plain");
    if (ticketKey) {
      onDropTicket(ticketKey, status.status_key);
    }
  };

  return (
    <section
      aria-label={`${status.display_name} column`}
      data-column-status={status.status_key}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      className={`min-w-64 w-72 shrink-0 flex flex-col rounded-md border transition-colors ${
        isDragOver
          ? "border-accent-primary bg-accent-primary-soft"
          : isWipExceeded
            ? "border-signal-blocked bg-surface-2"
            : "border-border-hairline bg-surface-2"
      }`}
    >
      {showHeader && (
        <header className="px-3 py-2.5 border-b border-border-hairline flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-ink-primary truncate">
              {status.display_name}
            </h2>
            <span className="px-1.5 py-0.5 rounded bg-surface-3 font-mono text-[11px] text-ink-secondary">
              {wipLimit !== null ? `${totalColumnCount}/${wipLimit}` : totalColumnCount}
            </span>
          </div>

          {isWipExceeded && (
            <span
              data-testid={`wip-warning-${status.status_key}`}
              title={`Column has ${totalColumnCount} tickets (WIP limit: ${wipLimit})`}
              className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-signal-blocked-bg text-signal-blocked text-[11px] font-medium shrink-0"
            >
              <AlertTriangle className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
              <span>WIP exceeded</span>
            </span>
          )}
        </header>
      )}

      <div className="p-2 flex-1 space-y-2 min-h-24">
        {tickets.length === 0 ? (
          <div className="h-16 rounded border border-dashed border-border-hairline flex items-center justify-center text-xs text-ink-muted">
            No tickets
          </div>
        ) : (
          tickets.map((ticket, index) => (
            <BoardCard
              key={ticket.id}
              ticket={ticket}
              assigneeName={ticket.assignee_id ? memberMap.get(ticket.assignee_id) ?? "Assigned" : null}
              sprintsEnabled={sprintsEnabled}
              density={density}
              canMove={canMove}
              canMoveLeft={columnIndex > 0}
              canMoveRight={columnIndex < totalColumns - 1}
              canMoveUp={index > 0}
              canMoveDown={index < tickets.length - 1}
              onOpenTicket={onOpenTicket}
              onMoveColumn={onMoveColumn}
              onReorderWithinColumn={onReorderWithinColumn}
              onDragStart={onDragStartTicket}
            />
          ))
        )}
      </div>
    </section>
  );
}
