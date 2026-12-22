import { Clock, Eye, EyeOff, Tag } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  ProjectMemberItem,
  TICKET_PRIORITIES,
  TICKET_TYPES,
  TicketUpdatePayload,
} from "./backlogFilters";
import {
  AllowedTransitionRead,
  computeCycleAndLeadTime,
  TicketDetailResponse,
  TicketWatcherListResponse,
  TransitionInput,
} from "./ticketDetailTypes";
import { TicketStatusControl } from "./TicketStatusControl";

export interface TicketMetadataRailProps {
  ticket: TicketDetailResponse;
  statuses: Array<{ status_key: string; display_name: string }>;
  allowedTransitions: AllowedTransitionRead[];
  members: ProjectMemberItem[];
  labels: Array<{ id: string; name: string; color_token: string }>;
  watchers?: TicketWatcherListResponse;
  sprintsEnabled?: boolean;
  canEdit: boolean;
  isUpdating: boolean;
  isTransitioning: boolean;
  isTogglingWatch: boolean;
  onPatch: (payload: TicketUpdatePayload) => void;
  onTransition: (payload: TransitionInput) => void;
  onToggleWatch: (watching: boolean) => void;
}

const RAIL_INPUT =
  "w-full h-8 px-2 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary disabled:opacity-60";

export function TicketMetadataRail({
  ticket,
  statuses,
  allowedTransitions,
  members,
  labels,
  watchers,
  sprintsEnabled = true,
  canEdit,
  isUpdating,
  isTransitioning,
  isTogglingWatch,
  onPatch,
  onTransition,
  onToggleWatch,
}: TicketMetadataRailProps) {
  const [pointsDraft, setPointsDraft] = useState(
    ticket.story_points !== null && ticket.story_points !== undefined ? String(ticket.story_points) : ""
  );

  useEffect(() => {
    setPointsDraft(
      ticket.story_points !== null && ticket.story_points !== undefined ? String(ticket.story_points) : ""
    );
  }, [ticket.id, ticket.story_points]);

  const metrics = useMemo(() => computeCycleAndLeadTime(ticket), [ticket]);
  const selectedLabelIds = useMemo(() => new Set(ticket.labels.map((l) => l.id)), [ticket.labels]);

  const handleCommitPoints = () => {
    const trimmed = pointsDraft.trim();
    const parsed = trimmed === "" ? null : Number(trimmed);
    if (parsed !== null && (!Number.isInteger(parsed) || parsed < 0 || parsed > 1000)) return;
    if (parsed !== ticket.story_points) onPatch({ story_points: parsed });
  };

  const handleToggleLabel = (labelId: string) => {
    if (!canEdit || isUpdating) return;
    const nextIds = new Set(selectedLabelIds);
    if (nextIds.has(labelId)) nextIds.delete(labelId);
    else nextIds.add(labelId);
    onPatch({ label_ids: Array.from(nextIds) });
  };

  const isWatching = watchers?.is_watching ?? ticket.is_watching;
  const watcherCount = watchers?.watcher_count ?? ticket.watcher_count;

  return (
    <aside className="bg-surface-1 border border-border-hairline rounded-md p-4 space-y-4 lg:sticky lg:top-4 text-xs">
      <div className="flex items-center justify-between border-b border-border-hairline pb-2">
        <span className="font-semibold text-ink-primary uppercase tracking-wider text-[11px]">Details</span>
        <span className="font-mono text-[11px] px-1.5 py-0.5 rounded bg-surface-2 text-ink-muted">
          v{ticket.version}
        </span>
      </div>

      <TicketStatusControl
        ticket={ticket}
        statuses={statuses}
        allowedTransitions={allowedTransitions}
        isTransitioning={isTransitioning}
        onTransition={onTransition}
      />

      <div className="grid grid-cols-2 gap-2.5">
        <div className="space-y-1">
          <label htmlFor="ticket-type-select" className="block text-[11px] font-medium text-ink-muted">
            Type
          </label>
          <select
            id="ticket-type-select"
            aria-label="Ticket type"
            disabled={!canEdit || isUpdating}
            value={ticket.type}
            onChange={(e) => onPatch({ type: e.target.value as TicketUpdatePayload["type"] })}
            className={RAIL_INPUT}
          >
            {TICKET_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-1">
          <label htmlFor="ticket-priority-select" className="block text-[11px] font-medium text-ink-muted">
            Priority
          </label>
          <select
            id="ticket-priority-select"
            aria-label="Ticket priority"
            disabled={!canEdit || isUpdating}
            value={ticket.priority}
            onChange={(e) => onPatch({ priority: e.target.value as TicketUpdatePayload["priority"] })}
            className={RAIL_INPUT}
          >
            {TICKET_PRIORITIES.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="space-y-1">
        <label htmlFor="ticket-assignee-select" className="block text-[11px] font-medium text-ink-muted">
          Assignee
        </label>
        <select
          id="ticket-assignee-select"
          aria-label="Ticket assignee"
          disabled={!canEdit || isUpdating}
          value={ticket.assignee_id ?? ""}
          onChange={(e) => onPatch({ assignee_id: e.target.value || null })}
          className={RAIL_INPUT}
        >
          <option value="">Unassigned</option>
          {members.map((m) => (
            <option key={m.user_id} value={m.user_id}>
              {m.display_name}
            </option>
          ))}
        </select>
      </div>

      <div className={sprintsEnabled ? "grid grid-cols-2 gap-2.5" : "grid grid-cols-1 gap-2.5"}>
        {sprintsEnabled && (
          <div className="space-y-1">
            <label htmlFor="ticket-points-input" className="block text-[11px] font-medium text-ink-muted">
              Story Points
            </label>
            <input
              id="ticket-points-input"
              type="number"
              min={0}
              max={1000}
              aria-label="Story points"
              disabled={!canEdit || isUpdating}
              value={pointsDraft}
              onChange={(e) => setPointsDraft(e.target.value)}
              onBlur={handleCommitPoints}
              onKeyDown={(e) => {
                if (e.key === "Enter") handleCommitPoints();
              }}
              className={RAIL_INPUT}
            />
          </div>
        )}

        <div className="space-y-1">
          <label htmlFor="ticket-due-input" className="block text-[11px] font-medium text-ink-muted">
            Due Date
          </label>
          <input
            id="ticket-due-input"
            type="date"
            aria-label="Due date"
            disabled={!canEdit || isUpdating}
            value={ticket.due_date ?? ""}
            onChange={(e) => onPatch({ due_date: e.target.value || null })}
            className={RAIL_INPUT}
          />
        </div>
      </div>

      <div className="space-y-1.5">
        <div className="flex items-center gap-1 text-[11px] font-medium text-ink-muted">
          <Tag className="w-3 h-3" strokeWidth={1.75} />
          <span>Labels</span>
        </div>
        {labels.length === 0 ? (
          <p className="text-[11px] text-ink-muted">No project labels configured.</p>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {labels.map((label) => {
              const active = selectedLabelIds.has(label.id);
              return (
                <button
                  key={label.id}
                  type="button"
                  disabled={!canEdit || isUpdating}
                  aria-pressed={active}
                  onClick={() => handleToggleLabel(label.id)}
                  className={`px-2 py-0.5 rounded text-[11px] border ${
                    active
                      ? "bg-accent-primary text-ink-inverse border-accent-primary"
                      : "bg-surface-2 text-ink-secondary border-border-hairline hover:border-border-strong"
                  }`}
                >
                  {label.name}
                </button>
              );
            })}
          </div>
        )}
      </div>

      <div className="border-t border-border-hairline pt-3 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-medium text-ink-muted">Watchers ({watcherCount})</span>
          <button
            type="button"
            disabled={isTogglingWatch}
            onClick={() => onToggleWatch(!isWatching)}
            className="h-7 px-2 rounded border border-border-strong bg-surface-2 text-ink-primary hover:bg-surface-3 inline-flex items-center gap-1 disabled:opacity-50"
          >
            {isWatching ? (
              <>
                <EyeOff className="w-3 h-3" strokeWidth={1.75} />
                <span>Unwatch</span>
              </>
            ) : (
              <>
                <Eye className="w-3 h-3" strokeWidth={1.75} />
                <span>Watch</span>
              </>
            )}
          </button>
        </div>
        {Array.isArray(watchers?.items) && watchers.items.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {watchers.items.map((w) => (
              <span key={w.user_id} className="px-1.5 py-0.5 rounded bg-surface-2 text-[11px] text-ink-secondary">
                {w.display_name}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="border-t border-border-hairline pt-3 space-y-1.5">
        <div className="flex items-center gap-1 text-[11px] font-medium text-ink-muted">
          <Clock className="w-3 h-3" strokeWidth={1.75} />
          <span>Cycle &amp; Lead Time</span>
        </div>
        <dl className="grid grid-cols-3 gap-1.5 text-[11px]">
          <div className="rounded bg-surface-2 p-1.5">
            <dt className="text-ink-muted">Lead</dt>
            <dd className="font-mono text-ink-primary">{metrics.leadTime}</dd>
          </div>
          <div className="rounded bg-surface-2 p-1.5">
            <dt className="text-ink-muted">Cycle</dt>
            <dd className="font-mono text-ink-primary">{metrics.cycleTime}</dd>
          </div>
          <div className="rounded bg-surface-2 p-1.5">
            <dt className="text-ink-muted">Blocked</dt>
            <dd className="font-mono text-ink-primary">{metrics.blockedTime}</dd>
          </div>
        </dl>
      </div>
    </aside>
  );
}
