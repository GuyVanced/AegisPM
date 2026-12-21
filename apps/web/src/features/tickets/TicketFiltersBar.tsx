import { ArrowDown, ArrowUp, BookmarkPlus, Search, Trash2, X } from "lucide-react";
import { FormEvent, useState } from "react";
import type { TicketFilterParams } from "../../shared/queryKeys";
import {
  DEFAULT_ORDER,
  DEFAULT_SORT,
  hasActiveFilters,
  ProjectMemberItem,
  SavedViewItem,
  savedViewParamsToFilters,
  serializeBacklogFilters,
  TICKET_PRIORITIES,
  TICKET_TYPES,
} from "./backlogFilters";

export interface TicketFiltersBarProps {
  filters: TicketFilterParams;
  statuses: Array<{ status_key: string; display_name: string }>;
  labels: Array<{ id: string; name: string; color_token: string }>;
  members: ProjectMemberItem[];
  savedViews: SavedViewItem[];
  canSaveProjectView: boolean;
  isSavingView: boolean;
  onChangeFilters: (next: TicketFilterParams) => void;
  onApplySavedView: (view: SavedViewItem) => void;
  onCreateSavedView: (payload: { name: string; scope: "PERSONAL" | "PROJECT" }) => void;
  onDeleteSavedView: (viewId: string) => void;
}

const SORT_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "rank", label: "Rank (Manual)" },
  { value: "priority", label: "Priority" },
  { value: "updated_at", label: "Updated" },
  { value: "created_at", label: "Created" },
  { value: "due_date", label: "Due Date" },
  { value: "ticket_number", label: "Key" },
];

const SELECT_CLASS = "h-8 px-2 text-xs rounded bg-surface-1 border border-border-strong text-ink-primary";

export function TicketFiltersBar({
  filters,
  statuses,
  labels,
  members,
  savedViews,
  canSaveProjectView,
  isSavingView,
  onChangeFilters,
  onApplySavedView,
  onCreateSavedView,
  onDeleteSavedView,
}: TicketFiltersBarProps) {
  const [showSaveForm, setShowSaveForm] = useState(false);
  const [viewName, setViewName] = useState("");
  const [viewScope, setViewScope] = useState<"PERSONAL" | "PROJECT">("PERSONAL");

  const currentQuery = serializeBacklogFilters(filters);
  const sortField = filters.sort ?? DEFAULT_SORT;
  const sortOrder = filters.order ?? DEFAULT_ORDER;
  const assigneeValue = filters.unassigned ? "__unassigned__" : (filters.assignee_id ?? "");

  const handleSaveSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = viewName.trim();
    if (!trimmed) return;
    onCreateSavedView({ name: trimmed, scope: viewScope });
    setViewName("");
    setViewScope("PERSONAL");
    setShowSaveForm(false);
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-1.5 border-b border-border-hairline pb-2">
        <button
          type="button"
          onClick={() => onChangeFilters({})}
          className={`h-7 px-2.5 rounded text-xs font-medium transition-colors ${
            currentQuery === ""
              ? "bg-accent-primary-soft text-accent-primary"
              : "text-ink-secondary hover:text-ink-primary hover:bg-surface-2"
          }`}
        >
          All Tickets
        </button>

        {savedViews.map((view) => {
          const viewQuery = serializeBacklogFilters(savedViewParamsToFilters(view.query_params ?? {}));
          const isActive = viewQuery !== "" && viewQuery === currentQuery;
          return (
            <div
              key={view.id}
              className={`inline-flex items-center rounded text-xs transition-colors ${
                isActive
                  ? "bg-accent-primary-soft text-accent-primary"
                  : "bg-surface-1 border border-border-hairline text-ink-secondary hover:text-ink-primary"
              }`}
            >
              <button type="button" onClick={() => onApplySavedView(view)} className="h-7 pl-2.5 pr-1.5 flex items-center gap-1.5 font-medium">
                <span>{view.name}</span>
                <span className="text-[10px] font-mono uppercase opacity-70">{view.scope}</span>
              </button>
              <button
                type="button"
                onClick={() => onDeleteSavedView(view.id)}
                aria-label={`Delete saved view ${view.name}`}
                className="h-7 px-1.5 text-ink-muted hover:text-signal-danger"
              >
                <Trash2 className="w-3 h-3" strokeWidth={1.75} />
              </button>
            </div>
          );
        })}

        <button
          type="button"
          onClick={() => setShowSaveForm((prev) => !prev)}
          className="ml-auto h-7 px-2.5 rounded text-xs font-medium bg-surface-1 border border-border-strong text-ink-primary hover:bg-surface-2 inline-flex items-center gap-1.5"
        >
          <BookmarkPlus className="w-3.5 h-3.5" strokeWidth={1.75} />
          <span>Save View</span>
        </button>
      </div>

      {showSaveForm && (
        <form onSubmit={handleSaveSubmit} className="flex flex-wrap items-center gap-2 p-2.5 rounded-md bg-surface-1 border border-border-strong">
          <input
            type="text"
            aria-label="Saved view name"
            placeholder="Saved view name (e.g. Urgent Bugs)"
            value={viewName}
            onChange={(e) => setViewName(e.target.value)}
            maxLength={120}
            className="h-8 flex-1 min-w-44 px-2.5 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary"
          />
          <select
            aria-label="Saved view scope"
            value={viewScope}
            onChange={(e) => setViewScope(e.target.value as "PERSONAL" | "PROJECT")}
            className="h-8 px-2 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary"
          >
            <option value="PERSONAL">Personal</option>
            {canSaveProjectView && <option value="PROJECT">Project</option>}
          </select>
          <button
            type="submit"
            disabled={isSavingView || !viewName.trim()}
            className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover disabled:opacity-50"
          >
            Save
          </button>
          <button type="button" onClick={() => setShowSaveForm(false)} className="h-8 px-2.5 rounded text-xs text-ink-secondary hover:bg-surface-2">
            Cancel
          </button>
        </form>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-48">
          <Search className="w-3.5 h-3.5 text-ink-muted absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" strokeWidth={1.75} aria-hidden="true" />
          <input
            type="search"
            aria-label="Filter tickets by text"
            placeholder="Filter by key or title..."
            value={filters.q ?? ""}
            onChange={(e) => onChangeFilters({ ...filters, q: e.target.value || undefined })}
            className="w-full h-8 pl-8 pr-2.5 text-xs rounded bg-surface-1 border border-border-strong text-ink-primary"
          />
        </div>

        <select
          aria-label="Filter by status"
          value={filters.status?.[0] ?? ""}
          onChange={(e) => onChangeFilters({ ...filters, status: e.target.value ? [e.target.value] : undefined })}
          className={SELECT_CLASS}
        >
          <option value="">All Statuses</option>
          {statuses.map((s) => <option key={s.status_key} value={s.status_key}>{s.display_name}</option>)}
        </select>

        <select
          aria-label="Filter by priority"
          value={filters.priority?.[0] ?? ""}
          onChange={(e) => onChangeFilters({ ...filters, priority: e.target.value ? [e.target.value] : undefined })}
          className={SELECT_CLASS}
        >
          <option value="">All Priorities</option>
          {TICKET_PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
        </select>

        <select
          aria-label="Filter by type"
          value={filters.type?.[0] ?? ""}
          onChange={(e) => onChangeFilters({ ...filters, type: e.target.value ? [e.target.value] : undefined })}
          className={SELECT_CLASS}
        >
          <option value="">All Types</option>
          {TICKET_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
        </select>

        <select
          aria-label="Filter by assignee"
          value={assigneeValue}
          onChange={(e) => {
            const val = e.target.value;
            if (val === "__unassigned__") onChangeFilters({ ...filters, unassigned: true, assignee_id: undefined });
            else if (val) onChangeFilters({ ...filters, unassigned: undefined, assignee_id: val });
            else onChangeFilters({ ...filters, unassigned: undefined, assignee_id: undefined });
          }}
          className={SELECT_CLASS}
        >
          <option value="">All Assignees</option>
          <option value="__unassigned__">Unassigned</option>
          {members.map((m) => <option key={m.user_id} value={m.user_id}>{m.display_name}</option>)}
        </select>

        {labels.length > 0 && (
          <select
            aria-label="Filter by label"
            value={filters.label_id ?? ""}
            onChange={(e) => onChangeFilters({ ...filters, label_id: e.target.value || undefined })}
            className={SELECT_CLASS}
          >
            <option value="">All Labels</option>
            {labels.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
        )}

        <div className="inline-flex items-center gap-1">
          <select
            aria-label="Sort tickets by"
            value={sortField}
            onChange={(e) => onChangeFilters({ ...filters, sort: e.target.value })}
            className={SELECT_CLASS}
          >
            {SORT_OPTIONS.map((opt) => <option key={opt.value} value={opt.value}>Sort: {opt.label}</option>)}
          </select>
          <button
            type="button"
            aria-label="Toggle sort order"
            onClick={() => onChangeFilters({ ...filters, order: sortOrder === "asc" ? "desc" : "asc" })}
            className="h-8 w-8 inline-flex items-center justify-center rounded bg-surface-1 border border-border-strong text-ink-secondary hover:text-ink-primary hover:bg-surface-2"
            title={sortOrder === "asc" ? "Ascending" : "Descending"}
          >
            {sortOrder === "asc" ? <ArrowUp className="w-3.5 h-3.5" strokeWidth={1.75} /> : <ArrowDown className="w-3.5 h-3.5" strokeWidth={1.75} />}
          </button>
        </div>

        {hasActiveFilters(filters) && (
          <button
            type="button"
            onClick={() => onChangeFilters({})}
            className="h-8 px-2.5 rounded text-xs text-ink-secondary hover:text-ink-primary hover:bg-surface-2 inline-flex items-center gap-1"
          >
            <X className="w-3.5 h-3.5" strokeWidth={1.75} />
            <span>Clear</span>
          </button>
        )}
      </div>
    </div>
  );
}
