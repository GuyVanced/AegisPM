import { ArrowDown, ArrowUp } from "lucide-react";
import { KeyboardEvent } from "react";
import {
  type ProjectMemberItem,
  TICKET_PRIORITIES,
  type TicketItem,
  type TicketUpdatePayload,
} from "./backlogFilters";

export interface BacklogRowProps {
  ticket: TicketItem;
  index: number;
  totalCount: number;
  encKey: string;
  selected: boolean;
  canReorder: boolean;
  canEditTickets: boolean;
  sprintsEnabled: boolean;
  statuses: Array<{ status_key: string; display_name: string }>;
  members: ProjectMemberItem[];
  onToggleSelect: (ticketKey: string) => void;
  onReorder: (index: number, direction: "up" | "down") => void;
  onRowKeyDown: (e: KeyboardEvent<HTMLTableRowElement>, index: number) => void;
  onNavigate: (path: string) => void;
  onTransition: (ticket: TicketItem, toStatus: string) => void;
  onPatch: (ticket: TicketItem, body: TicketUpdatePayload, optimisticPatch: Partial<TicketItem>) => void;
}

const CELL_SELECT =
  "w-full h-7 px-1.5 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary";

export function BacklogRow({
  ticket,
  index,
  totalCount,
  encKey,
  selected,
  canReorder,
  canEditTickets,
  sprintsEnabled,
  statuses,
  members,
  onToggleSelect,
  onReorder,
  onRowKeyDown,
  onNavigate,
  onTransition,
  onPatch,
}: BacklogRowProps) {
  return (
    <tr
      tabIndex={0}
      data-ticket-key={ticket.key}
      onKeyDown={(e) => onRowKeyDown(e, index)}
      className={`hover:bg-surface-2 focus:outline-none focus:bg-surface-2 ${
        selected ? "bg-accent-primary-soft" : ""
      }`}
    >
      <td className="py-1.5 px-2">
        <input
          type="checkbox"
          aria-label={`Select ${ticket.key}`}
          checked={selected}
          onChange={() => onToggleSelect(ticket.key)}
          className="rounded border-border-strong"
        />
      </td>
      <td className="py-1.5 px-2">
        <div className="inline-flex items-center gap-0.5">
          <button
            type="button"
            aria-label={`Move ${ticket.key} up`}
            disabled={!canReorder || !canEditTickets || index === 0}
            onClick={() => onReorder(index, "up")}
            className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-3 disabled:opacity-30"
          >
            <ArrowUp className="w-3 h-3" strokeWidth={1.75} />
          </button>
          <button
            type="button"
            aria-label={`Move ${ticket.key} down`}
            disabled={!canReorder || !canEditTickets || index === totalCount - 1}
            onClick={() => onReorder(index, "down")}
            className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-3 disabled:opacity-30"
          >
            <ArrowDown className="w-3 h-3" strokeWidth={1.75} />
          </button>
        </div>
      </td>
      <td className="py-1.5 px-2 font-mono">
        <button
          type="button"
          onClick={() => onNavigate(`/p/${encKey}/tickets/${encodeURIComponent(ticket.key)}`)}
          className="text-accent-primary hover:underline"
        >
          {ticket.key}
        </button>
      </td>
      <td className="py-1.5 px-2">
        <span className="px-1.5 py-0.5 rounded bg-surface-2 font-mono text-[11px] text-ink-secondary">
          {ticket.type}
        </span>
      </td>
      <td className="py-1.5 px-2">
        <button
          type="button"
          onClick={() => onNavigate(`/p/${encKey}/tickets/${encodeURIComponent(ticket.key)}`)}
          className="text-left font-medium text-ink-primary hover:text-accent-primary"
        >
          {ticket.title}
        </button>
        {ticket.subtask_summary.total > 0 && (
          <span className="ml-2 text-[11px] font-mono text-ink-muted">
            ({ticket.subtask_summary.completed}/{ticket.subtask_summary.total})
          </span>
        )}
      </td>
      <td className="py-1.5 px-2">
        <select
          aria-label={`Status for ${ticket.key}`}
          disabled={!canEditTickets}
          value={ticket.status_key}
          onChange={(e) => onTransition(ticket, e.target.value)}
          className={CELL_SELECT}
        >
          {statuses.map((s) => (
            <option key={s.status_key} value={s.status_key}>
              {s.display_name}
            </option>
          ))}
        </select>
      </td>
      <td className="py-1.5 px-2">
        <select
          aria-label={`Priority for ${ticket.key}`}
          disabled={!canEditTickets}
          value={ticket.priority}
          onChange={(e) => {
            const priority = e.target.value as TicketUpdatePayload["priority"];
            if (priority) onPatch(ticket, { priority }, { priority });
          }}
          className={CELL_SELECT}
        >
          {TICKET_PRIORITIES.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
      </td>
      <td className="py-1.5 px-2">
        <select
          aria-label={`Assignee for ${ticket.key}`}
          disabled={!canEditTickets}
          value={ticket.assignee_id ?? ""}
          onChange={(e) => {
            const assigneeId = e.target.value || null;
            onPatch(ticket, { assignee_id: assigneeId }, { assignee_id: assigneeId });
          }}
          className={CELL_SELECT}
        >
          <option value="">Unassigned</option>
          {members.map((m) => (
            <option key={m.user_id} value={m.user_id}>
              {m.display_name}
            </option>
          ))}
        </select>
      </td>
      {sprintsEnabled && (
        <td className="py-1.5 px-2 text-right font-mono text-ink-secondary">{ticket.story_points ?? "—"}</td>
      )}
      <td className="py-1.5 px-2 font-mono text-ink-muted">{ticket.due_date ?? "—"}</td>
    </tr>
  );
}
