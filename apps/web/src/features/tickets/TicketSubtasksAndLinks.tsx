import { CheckSquare, Link2, Plus, Trash2 } from "lucide-react";
import { FormEvent, useState } from "react";
import {
  LINK_CREATE_TYPES,
  TicketDetailResponse,
  TicketLinkCreateRequest,
  TicketLinkRead,
} from "./ticketDetailTypes";

export interface TicketSubtasksAndLinksProps {
  ticket: TicketDetailResponse;
  links: TicketLinkRead[];
  canEdit: boolean;
  isCreatingSubtask: boolean;
  isMutatingLink: boolean;
  onCreateSubtask: (title: string) => void;
  onCreateLink: (payload: TicketLinkCreateRequest) => void;
  onDeleteLink: (linkId: string) => void;
  onOpenTicket: (ticketKey: string, projectKey: string) => void;
}

export function TicketSubtasksAndLinks({
  ticket,
  links,
  canEdit,
  isCreatingSubtask,
  isMutatingLink,
  onCreateSubtask,
  onCreateLink,
  onDeleteLink,
  onOpenTicket,
}: TicketSubtasksAndLinksProps) {
  const [subtaskTitle, setSubtaskTitle] = useState("");
  const [linkType, setLinkType] = useState<TicketLinkCreateRequest["link_type"]>("RELATES_TO");
  const [targetKey, setTargetKey] = useState("");

  const handleAddSubtask = (e: FormEvent) => {
    e.preventDefault();
    const cleaned = subtaskTitle.trim();
    if (!cleaned) return;
    onCreateSubtask(cleaned);
    setSubtaskTitle("");
  };

  const handleAddLink = (e: FormEvent) => {
    e.preventDefault();
    const cleaned = targetKey.trim().toUpperCase();
    if (!cleaned) return;
    onCreateLink({ link_type: linkType, target_ticket_key: cleaned });
    setTargetKey("");
  };

  const { total, completed, percent_complete: percentComplete } = ticket.subtask_summary;

  return (
    <div className="space-y-4">
      {!ticket.parent_ticket_id && (
        <section className="bg-surface-1 border border-border-hairline rounded-md p-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-ink-primary">
              <CheckSquare className="w-4 h-4 text-ink-muted" strokeWidth={1.75} />
              <span>Subtasks</span>
              <span className="font-mono text-[11px] text-ink-muted">
                ({completed}/{total} · {percentComplete}%)
              </span>
            </div>
          </div>

          {total > 0 && (
            <div
              role="progressbar"
              aria-label="Subtask progress"
              aria-valuenow={percentComplete}
              aria-valuemin={0}
              aria-valuemax={100}
              className="w-full h-1.5 rounded bg-surface-2 overflow-hidden"
            >
              <div
                className="h-full bg-accent-primary transition-all"
                style={{ width: `${Math.min(100, Math.max(0, percentComplete))}%` }}
              />
            </div>
          )}

          {ticket.subtasks.length === 0 ? (
            <p className="text-xs text-ink-muted">No subtasks yet.</p>
          ) : (
            <ul className="divide-y divide-border-hairline border border-border-hairline rounded">
              {ticket.subtasks.map((sub) => (
                <li key={sub.id} className="flex items-center justify-between gap-2 px-3 py-2 text-xs">
                  <button
                    type="button"
                    onClick={() => onOpenTicket(sub.key, ticket.project_key)}
                    className="flex items-center gap-2 text-left hover:text-accent-primary min-w-0"
                  >
                    <span className="font-mono text-accent-primary shrink-0">{sub.key}</span>
                    <span className="truncate text-ink-primary font-medium">{sub.title}</span>
                  </button>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <span className="px-1.5 py-0.5 rounded bg-surface-2 font-mono text-[11px] text-ink-secondary">
                      {sub.status_key}
                    </span>
                    <span className="px-1.5 py-0.5 rounded bg-surface-2 font-mono text-[11px] text-ink-muted">
                      {sub.priority}
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          )}

          {canEdit && (
            <form onSubmit={handleAddSubtask} className="flex items-center gap-2">
              <input
                type="text"
                aria-label="New subtask title"
                placeholder="Add a subtask..."
                value={subtaskTitle}
                onChange={(e) => setSubtaskTitle(e.target.value)}
                className="flex-1 h-8 px-2.5 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary"
              />
              <button
                type="submit"
                disabled={isCreatingSubtask || !subtaskTitle.trim()}
                className="h-8 px-3 rounded text-xs font-medium bg-surface-2 border border-border-strong text-ink-primary hover:bg-surface-3 inline-flex items-center gap-1 disabled:opacity-50"
              >
                <Plus className="w-3.5 h-3.5" strokeWidth={1.75} />
                <span>Add Subtask</span>
              </button>
            </form>
          )}
        </section>
      )}

      <section className="bg-surface-1 border border-border-hairline rounded-md p-4 space-y-3">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-ink-primary">
          <Link2 className="w-4 h-4 text-ink-muted" strokeWidth={1.75} />
          <span>Linked Tickets ({links.length})</span>
        </div>

        {links.length === 0 ? (
          <p className="text-xs text-ink-muted">No linked tickets.</p>
        ) : (
          <ul className="divide-y divide-border-hairline border border-border-hairline rounded">
            {links.map((link) => (
              <li key={link.id} className="flex items-center justify-between gap-2 px-3 py-2 text-xs">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="px-1.5 py-0.5 rounded bg-surface-2 font-mono text-[11px] text-ink-secondary shrink-0">
                    {link.link_type}
                  </span>
                  <button
                    type="button"
                    onClick={() => onOpenTicket(link.ticket.key, link.ticket.project_key)}
                    className="flex items-center gap-1.5 text-left hover:text-accent-primary min-w-0"
                  >
                    <span className="font-mono text-accent-primary shrink-0">{link.ticket.key}</span>
                    <span className="truncate text-ink-primary">{link.ticket.title}</span>
                  </button>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="font-mono text-[11px] text-ink-muted">{link.ticket.status_key}</span>
                  {canEdit && (
                    <button
                      type="button"
                      aria-label={`Remove link ${link.ticket.key}`}
                      disabled={isMutatingLink}
                      onClick={() => onDeleteLink(link.id)}
                      className="p-1 rounded text-ink-muted hover:text-signal-danger hover:bg-surface-2 disabled:opacity-50"
                    >
                      <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}

        {canEdit && (
          <form onSubmit={handleAddLink} className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Link type"
              value={linkType}
              onChange={(e) => setLinkType(e.target.value as TicketLinkCreateRequest["link_type"])}
              className="h-8 px-2 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary"
            >
              {LINK_CREATE_TYPES.map((lt) => (
                <option key={lt.value} value={lt.value}>
                  {lt.label}
                </option>
              ))}
            </select>
            <input
              type="text"
              aria-label="Target ticket key"
              placeholder="Target key (e.g. CORE-2)"
              value={targetKey}
              onChange={(e) => setTargetKey(e.target.value)}
              className="flex-1 min-w-36 h-8 px-2.5 text-xs font-mono rounded bg-surface-canvas border border-border-strong text-ink-primary"
            />
            <button
              type="submit"
              disabled={isMutatingLink || !targetKey.trim()}
              className="h-8 px-3 rounded text-xs font-medium bg-surface-2 border border-border-strong text-ink-primary hover:bg-surface-3 inline-flex items-center gap-1 disabled:opacity-50"
            >
              <Plus className="w-3.5 h-3.5" strokeWidth={1.75} />
              <span>Add Link</span>
            </button>
          </form>
        )}
      </section>
    </div>
  );
}
