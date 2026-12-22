import { Plus, Radio, Search, WifiOff } from "lucide-react";
import type { ProjectEventStatus } from "../../shared/useProjectEvents";
import type { BoardSprintSummary, DensityMode, SwimlaneMode } from "./boardTypes";

export interface BoardToolbarProps {
  projectKey: string;
  ticketCount: number | null;
  sseStatus: ProjectEventStatus;
  isOffline: boolean;
  sprintsEnabled: boolean;
  sprints: BoardSprintSummary[];
  activeSprint: BoardSprintSummary | null;
  selectedSprintScope: string;
  swimlane: SwimlaneMode;
  density: DensityMode;
  searchQuery: string;
  canCreateTicket: boolean;
  onChangeSearch: (q: string) => void;
  onChangeSprintScope: (scope: string) => void;
  onChangeSwimlane: (mode: SwimlaneMode) => void;
  onChangeDensity: (mode: DensityMode) => void;
  onOpenQuickCreate?: () => void;
}

const CONTROL_SELECT =
  "h-8 px-2.5 text-xs rounded bg-surface-1 border border-border-strong text-ink-primary focus:outline-none focus:ring-2 focus:ring-border-focus";

export function BoardToolbar({
  projectKey,
  ticketCount,
  sseStatus,
  isOffline,
  sprintsEnabled,
  sprints,
  activeSprint,
  selectedSprintScope,
  swimlane,
  density,
  searchQuery,
  canCreateTicket,
  onChangeSearch,
  onChangeSprintScope,
  onChangeSwimlane,
  onChangeDensity,
  onOpenQuickCreate,
}: BoardToolbarProps) {
  return (
    <>
      {isOffline && (
        <div
          role="alert"
          data-testid="sse-offline-banner"
          className="px-3 py-2 rounded-md bg-signal-blocked-bg border border-signal-blocked text-signal-blocked text-xs flex items-center gap-2"
        >
          <WifiOff className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span>Connection lost — viewing cached data. Changes will retry when reconnected.</span>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold text-ink-primary">{projectKey} Board</h1>
            <span
              data-testid="sse-status-pill"
              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-medium ${
                sseStatus === "connected" && !isOffline
                  ? "bg-signal-success-bg text-signal-success"
                  : "bg-signal-blocked-bg text-signal-blocked"
              }`}
            >
              <Radio className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
              <span>
                {sseStatus === "connected" && !isOffline ? "Live" : isOffline ? "Disconnected" : "Connecting"}
              </span>
            </span>
          </div>
          <p className="text-xs text-ink-secondary mt-0.5">
            {ticketCount !== null
              ? `${ticketCount} tickets shown · Focus a card and use Alt+Arrows to move or reorder`
              : "Loading board..."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search
              className="w-3.5 h-3.5 text-ink-muted absolute left-2.5 top-2.5"
              strokeWidth={1.75}
              aria-hidden="true"
            />
            <input
              type="search"
              aria-label="Filter board tickets"
              placeholder="Filter board..."
              value={searchQuery}
              onChange={(e) => onChangeSearch(e.target.value)}
              className="h-8 pl-8 pr-2.5 w-44 text-xs rounded bg-surface-1 border border-border-strong text-ink-primary focus:outline-none focus:ring-2 focus:ring-border-focus"
            />
          </div>

          {sprintsEnabled && (
            <select
              aria-label="Sprint scope"
              value={selectedSprintScope}
              onChange={(e) => onChangeSprintScope(e.target.value)}
              className={CONTROL_SELECT}
            >
              <option value="ACTIVE">
                {activeSprint ? `Active: ${activeSprint.name}` : "All Project Tickets"}
              </option>
              <option value="ALL">All Project Tickets</option>
              {sprints
                .filter((s) => s.status === "PLANNED" || s.status === "ACTIVE")
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.status})
                  </option>
                ))}
            </select>
          )}

          <select
            aria-label="Swimlane grouping"
            value={swimlane}
            onChange={(e) => onChangeSwimlane(e.target.value as SwimlaneMode)}
            className={CONTROL_SELECT}
          >
            <option value="none">Swimlanes: None</option>
            <option value="assignee">Swimlanes: Assignee</option>
            <option value="epic">Swimlanes: Epic</option>
            <option value="priority">Swimlanes: Priority</option>
          </select>

          <select
            aria-label="Card density"
            value={density}
            onChange={(e) => onChangeDensity(e.target.value as DensityMode)}
            className={CONTROL_SELECT}
          >
            <option value="comfortable">Comfortable</option>
            <option value="compact">Compact</option>
          </select>

          {onOpenQuickCreate && canCreateTicket && (
            <button
              type="button"
              onClick={onOpenQuickCreate}
              className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover inline-flex items-center gap-1.5"
            >
              <Plus className="w-3.5 h-3.5" strokeWidth={1.75} />
              <span>New Ticket</span>
            </button>
          )}
        </div>
      </div>
    </>
  );
}
