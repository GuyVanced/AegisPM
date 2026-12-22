import { Archive, Calendar, CheckSquare, Edit3, Play, Trash2 } from "lucide-react";
import { SprintRead } from "./sprintTypes";

const STATUS_BADGE: Record<string, string> = {
  ACTIVE: "bg-accent-primary-soft text-accent-primary",
  PLANNED: "bg-surface-2 text-ink-secondary",
  COMPLETED: "bg-surface-2 text-ink-primary",
  ARCHIVED: "bg-surface-2 text-ink-muted",
};

interface SprintSelectorStripProps {
  sprints: SprintRead[];
  selectedSprintId: string | null;
  onSelect: (sprintId: string) => void;
}

export function SprintSelectorStrip({
  sprints,
  selectedSprintId,
  onSelect,
}: SprintSelectorStripProps) {
  if (sprints.length === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5 border-b border-border-hairline pb-2">
      {sprints.map((s) => (
        <button
          key={s.id}
          type="button"
          onClick={() => onSelect(s.id)}
          className={`h-8 px-2.5 rounded text-xs inline-flex items-center gap-1.5 border transition-colors ${
            s.id === selectedSprintId
              ? "bg-accent-primary-soft text-accent-primary border-accent-primary font-medium"
              : "bg-surface-1 text-ink-secondary border-border-hairline hover:bg-surface-2"
          }`}
        >
          <span>{s.name}</span>
          <span className={`px-1.5 py-0.5 rounded font-mono text-[10px] ${STATUS_BADGE[s.status] ?? ""}`}>
            {s.status}
          </span>
        </button>
      ))}
    </div>
  );
}

interface SprintHeaderBarProps {
  sprint: SprintRead;
  activeSprint: SprintRead | null;
  canManageSprints: boolean;
  onEdit: () => void;
  onStart: () => void;
  onCancel: () => void;
  onComplete: () => void;
  onArchive: () => void;
}

export function SprintHeaderBar({
  sprint,
  activeSprint,
  canManageSprints,
  onEdit,
  onStart,
  onCancel,
  onComplete,
  onArchive,
}: SprintHeaderBarProps) {
  return (
    <div className="bg-surface-1 border border-border-hairline rounded-md p-3 flex flex-wrap items-center justify-between gap-3">
      <div className="space-y-1 min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-semibold text-ink-primary">{sprint.name}</span>
          <span className={`px-2 py-0.5 rounded font-mono text-[11px] ${STATUS_BADGE[sprint.status] ?? ""}`}>
            {sprint.status}
          </span>
          {(sprint.start_date || sprint.end_date) && (
            <span className="text-xs font-mono text-ink-muted inline-flex items-center gap-1">
              <Calendar className="w-3.5 h-3.5" strokeWidth={1.75} />
              {sprint.start_date ?? "TBD"} — {sprint.end_date ?? "TBD"}
            </span>
          )}
          {sprint.status === "ACTIVE" && (
            <span className="text-xs font-mono text-ink-secondary px-1.5 py-0.5 rounded bg-surface-2">
              Scope: +{sprint.metrics.scope_added_count} / -{sprint.metrics.scope_removed_count}
            </span>
          )}
        </div>
        {sprint.goal && <p className="text-xs text-ink-secondary">{sprint.goal}</p>}
      </div>

      {canManageSprints && (
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {(sprint.status === "PLANNED" || sprint.status === "ACTIVE") && (
            <button
              type="button"
              onClick={onEdit}
              className="h-8 px-2.5 rounded text-xs font-medium border border-border-strong bg-surface-canvas text-ink-primary hover:bg-surface-2 inline-flex items-center gap-1"
            >
              <Edit3 className="w-3.5 h-3.5" strokeWidth={1.75} />
              <span>Edit</span>
            </button>
          )}
          {sprint.status === "PLANNED" && (
            <>
              <button
                type="button"
                disabled={Boolean(activeSprint)}
                title={
                  activeSprint
                    ? `Complete "${activeSprint.name}" before starting another sprint`
                    : "Start sprint"
                }
                onClick={onStart}
                className="h-8 px-2.5 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover inline-flex items-center gap-1 disabled:opacity-50"
              >
                <Play className="w-3.5 h-3.5" strokeWidth={1.75} />
                <span>Start Sprint</span>
              </button>
              <button
                type="button"
                onClick={onCancel}
                className="h-8 px-2.5 rounded text-xs font-medium border border-border-strong bg-surface-canvas text-ink-secondary hover:bg-surface-2 inline-flex items-center gap-1"
              >
                <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                <span>Cancel</span>
              </button>
            </>
          )}
          {sprint.status === "ACTIVE" && (
            <button
              type="button"
              onClick={onComplete}
              className="h-8 px-2.5 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover inline-flex items-center gap-1"
            >
              <CheckSquare className="w-3.5 h-3.5" strokeWidth={1.75} />
              <span>Complete Sprint</span>
            </button>
          )}
          {sprint.status === "COMPLETED" && (
            <button
              type="button"
              onClick={onArchive}
              className="h-8 px-2.5 rounded text-xs font-medium border border-border-strong bg-surface-canvas text-ink-primary hover:bg-surface-2 inline-flex items-center gap-1"
            >
              <Archive className="w-3.5 h-3.5" strokeWidth={1.75} />
              <span>Archive</span>
            </button>
          )}
        </div>
      )}
    </div>
  );
}
