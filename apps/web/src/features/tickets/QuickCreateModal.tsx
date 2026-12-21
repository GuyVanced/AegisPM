import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import type { components } from "../../api/generated";
import { ApiError, apiFetch } from "../../shared/apiClient";
import type { NavProject } from "../../shared/AppShell";
import { queryKeys } from "../../shared/queryKeys";

type TicketCreatePayload = components["schemas"]["TicketCreateRequest"];
export type CreatedTicketDetail = components["schemas"]["TicketDetailResponse"];
type TicketType = NonNullable<TicketCreatePayload["type"]>;
type TicketPriority = NonNullable<TicketCreatePayload["priority"]>;

const TICKET_TYPES: TicketType[] = ["TASK", "BUG", "STORY", "EPIC", "DESIGN", "OPS"];
const TICKET_PRIORITIES: TicketPriority[] = ["URGENT", "HIGH", "MEDIUM", "LOW"];

export interface QuickCreateModalProps {
  open: boolean;
  projects: NavProject[];
  defaultProjectKey: string | null;
  onClose: () => void;
  onCreated?: (ticket: CreatedTicketDetail) => void;
  onNavigate?: (path: string) => void;
}

export function QuickCreateModal({
  open,
  projects,
  defaultProjectKey,
  onClose,
  onCreated,
  onNavigate,
}: QuickCreateModalProps) {
  const queryClient = useQueryClient();
  const titleInputRef = useRef<HTMLInputElement | null>(null);
  const [projectKey, setProjectKey] = useState("");
  const [title, setTitle] = useState("");
  const [ticketType, setTicketType] = useState<TicketType>("TASK");
  const [priority, setPriority] = useState<TicketPriority>("MEDIUM");
  const [descriptionMd, setDescriptionMd] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [showDetails, setShowDetails] = useState(false);
  const [createAnother, setCreateAnother] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [lastCreated, setLastCreated] = useState<{ key: string; projectKey: string; title: string } | null>(null);

  useEffect(() => {
    if (!open) return;
    const validDefault =
      defaultProjectKey && projects.some((p) => p.key === defaultProjectKey)
        ? defaultProjectKey
        : projects[0]?.key ?? "";
    setProjectKey(validDefault);
    setValidationError(null);
    setLastCreated(null);
    const id = window.setTimeout(() => titleInputRef.current?.focus(), 0);
    return () => window.clearTimeout(id);
  }, [open, defaultProjectKey, projects]);

  const createMutation = useMutation({
    mutationFn: async (vars: { targetProjectKey: string; payload: TicketCreatePayload }) =>
      apiFetch<CreatedTicketDetail>(`/api/v1/projects/${encodeURIComponent(vars.targetProjectKey)}/tickets`, {
        method: "POST",
        body: JSON.stringify(vars.payload),
      }),
    onSuccess: (ticket) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.tickets.allForProject(ticket.project_key) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.myWork });
      onCreated?.(ticket);
      setTitle("");
      setDescriptionMd("");
      if (createAnother) {
        setLastCreated({ key: ticket.key, projectKey: ticket.project_key, title: ticket.title });
        setValidationError(null);
        window.setTimeout(() => titleInputRef.current?.focus(), 0);
      } else {
        setDueDate("");
        setShowDetails(false);
        onClose();
      }
    },
  });

  if (!open) return null;

  const submitTicket = () => {
    const trimmedTitle = title.trim();
    if (!projectKey) {
      setValidationError("Select a project before creating a ticket.");
      return;
    }
    if (!trimmedTitle) {
      setValidationError("Title is required.");
      titleInputRef.current?.focus();
      return;
    }
    setValidationError(null);
    createMutation.mutate({
      targetProjectKey: projectKey,
      payload: {
        title: trimmedTitle,
        type: ticketType,
        priority,
        description_md: descriptionMd,
        due_date: dueDate || null,
      },
    });
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    submitTicket();
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      onClose();
    } else if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      e.stopPropagation();
      submitTicket();
    }
  };

  const apiErrorMessage =
    createMutation.error instanceof ApiError
      ? createMutation.error.detail
      : createMutation.error instanceof Error
        ? createMutation.error.message
        : null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-surface-inverse/50 pt-20 px-4"
      onClick={onClose}
      onKeyDown={handleKeyDown}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="quick-create-title"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-lg rounded-lg bg-surface-1 border border-border-strong shadow-lg overflow-hidden"
      >
        <div className="flex items-center justify-between px-4 py-3 border-b border-border-hairline">
          <div className="flex items-center gap-2">
            <Plus className="w-4 h-4 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />
            <h2 id="quick-create-title" className="text-sm font-semibold text-ink-primary">Quick Create Ticket</h2>
          </div>
          <button type="button" onClick={onClose} aria-label="Close quick create modal" className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-2">
            <X className="w-4 h-4" strokeWidth={1.75} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-4 space-y-3">
          {lastCreated && (
            <div className="flex items-center justify-between gap-2 px-3 py-2 rounded bg-signal-success-bg text-signal-success text-xs">
              <span>
                Created <span className="font-mono font-semibold">{lastCreated.key}</span> — {lastCreated.title}
              </span>
              {onNavigate && (
                <button
                  type="button"
                  onClick={() => {
                    onClose();
                    onNavigate(`/p/${lastCreated.projectKey}/tickets/${lastCreated.key}`);
                  }}
                  className="underline font-medium shrink-0"
                >
                  Open
                </button>
              )}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">Project</span>
              <select
                aria-label="Project"
                value={projectKey}
                onChange={(e) => setProjectKey(e.target.value)}
                disabled={projects.length === 0}
                className="w-full h-8 px-2 text-xs font-mono rounded bg-surface-canvas border border-border-strong text-ink-primary"
              >
                {projects.length === 0 ? (
                  <option value="">No projects</option>
                ) : (
                  projects.map((p) => (
                    <option key={p.id} value={p.key}>
                      {p.key} — {p.name}
                    </option>
                  ))
                )}
              </select>
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">Type</span>
              <select
                aria-label="Ticket type"
                value={ticketType}
                onChange={(e) => setTicketType(e.target.value as TicketType)}
                className="w-full h-8 px-2 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary"
              >
                {TICKET_TYPES.map((t) => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </select>
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">Priority</span>
              <select
                aria-label="Priority"
                value={priority}
                onChange={(e) => setPriority(e.target.value as TicketPriority)}
                className="w-full h-8 px-2 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary"
              >
                {TICKET_PRIORITIES.map((p) => (
                  <option key={p} value={p}>{p}</option>
                ))}
              </select>
            </label>
          </div>

          <label className="block space-y-1">
            <span className="text-xs font-medium text-ink-secondary">Title</span>
            <input
              ref={titleInputRef}
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Summarize the work item..."
              maxLength={300}
              className="w-full h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong text-ink-primary focus:outline-none focus:border-border-focus"
            />
          </label>

          {showDetails ? (
            <div className="space-y-2">
              <label className="block space-y-1">
                <span className="text-xs font-medium text-ink-secondary">Description (Markdown)</span>
                <textarea
                  rows={3}
                  value={descriptionMd}
                  onChange={(e) => setDescriptionMd(e.target.value)}
                  placeholder="Optional details, acceptance notes, or links..."
                  className="w-full px-3 py-2 text-sm rounded bg-surface-canvas border border-border-strong text-ink-primary focus:outline-none focus:border-border-focus"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-xs font-medium text-ink-secondary">Due Date</span>
                <input
                  type="date"
                  value={dueDate}
                  onChange={(e) => setDueDate(e.target.value)}
                  className="h-8 px-2 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary"
                />
              </label>
            </div>
          ) : (
            <button type="button" onClick={() => setShowDetails(true)} className="text-xs text-ink-muted hover:text-ink-primary underline">
              Add description or due date
            </button>
          )}

          {(validationError || apiErrorMessage) && (
            <p role="alert" className="text-xs text-signal-danger">{validationError ?? apiErrorMessage}</p>
          )}

          <div className="flex items-center justify-between pt-2 border-t border-border-hairline">
            <label className="flex items-center gap-2 text-xs text-ink-secondary cursor-pointer">
              <input type="checkbox" checked={createAnother} onChange={(e) => setCreateAnother(e.target.checked)} className="rounded border-border-strong" />
              <span>Create another</span>
            </label>
            <div className="flex items-center gap-2">
              <span className="text-xs text-ink-muted hidden sm:inline font-mono">Ctrl+Enter</span>
              <button type="button" onClick={onClose} className="h-8 px-3 text-xs rounded border border-border-strong text-ink-secondary hover:bg-surface-2">
                Cancel
              </button>
              <button
                type="submit"
                disabled={createMutation.isPending || projects.length === 0}
                className="h-8 px-3 text-xs font-medium rounded bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover disabled:opacity-50"
              >
                {createMutation.isPending ? "Creating..." : "Create Ticket"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
