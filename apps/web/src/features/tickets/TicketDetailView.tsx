import { AlertCircle, Eye, Pencil, Save, ShieldAlert } from "lucide-react";
import { ReactNode, useState } from "react";
import { ApiError } from "../../shared/apiClient";
import { FALLBACK_STATUSES } from "./backlogFilters";
import { ConflictBanner } from "./ConflictBanner";
import { TicketAttachmentsPanel } from "./TicketAttachmentsPanel";
import { TicketDiscussionPanel } from "./TicketDiscussionPanel";
import { TicketMetadataRail } from "./TicketMetadataRail";
import { TicketSubtasksAndLinks } from "./TicketSubtasksAndLinks";
import { useTicketDetail } from "./useTicketDetail";

export interface TicketDetailViewProps {
  ticketKey: string;
  projectKey?: string | null;
  currentUserId: string;
  onNavigate: (path: string) => void;
  onOpenTicket?: (ticketKey: string, projectKey: string) => void;
  compact?: boolean;
}

function renderMarkdownPreview(md: string): ReactNode {
  if (!md.trim()) return <p className="text-xs text-ink-muted italic">No description provided.</p>;
  return md.split("\n").map((line, idx) => {
    if (line.startsWith("### ")) return <h4 key={idx} className="text-xs font-semibold text-ink-primary mt-2">{line.slice(4)}</h4>;
    if (line.startsWith("## ")) return <h3 key={idx} className="text-sm font-semibold text-ink-primary mt-2">{line.slice(3)}</h3>;
    if (line.startsWith("# ")) return <h2 key={idx} className="text-base font-semibold text-ink-primary mt-2">{line.slice(2)}</h2>;
    if (line.startsWith("- ") || line.startsWith("* ")) return <div key={idx} className="text-xs text-ink-primary pl-3">· {line.slice(2)}</div>;
    if (!line.trim()) return <div key={idx} className="h-2" />;
    return <p key={idx} className="text-xs text-ink-primary whitespace-pre-wrap break-words">{line}</p>;
  });
}

export function TicketDetailView({
  ticketKey,
  projectKey,
  currentUserId,
  onNavigate,
  onOpenTicket,
  compact = false,
}: TicketDetailViewProps) {
  const [descMode, setDescMode] = useState<"edit" | "preview">("edit");
  const d = useTicketDetail(ticketKey, projectKey);
  const ticket = d.ticketQuery.data;

  if (d.ticketQuery.error instanceof ApiError && d.ticketQuery.error.status === 404) {
    return (
      <div className="max-w-lg mx-auto bg-surface-1 border border-border-hairline rounded-md p-6 space-y-2">
        <div className="flex items-center gap-2 text-ink-primary font-semibold">
          <ShieldAlert className="w-5 h-5 text-signal-blocked" strokeWidth={1.75} />
          <h1>404 — Ticket Not Found</h1>
        </div>
        <p className="text-sm text-ink-secondary">
          The requested ticket does not exist or you do not have project membership access.
        </p>
      </div>
    );
  }

  if (d.ticketQuery.isLoading || !ticket) {
    return (
      <div aria-busy="true" className="space-y-3">
        <div className="h-8 w-1/2 rounded bg-surface-2 animate-pulse" />
        <div className="h-32 rounded bg-surface-2 animate-pulse" />
      </div>
    );
  }

  const encProj = encodeURIComponent(d.resolvedProjectKey);
  const perms = d.overviewQuery.data?.permissions;
  const canEdit = perms ? perms.can_create_ticket !== false : true;
  const isDirtyText = d.titleDraft.trim() !== ticket.title || d.descDraft !== ticket.description_md;
  const handleOpenRelated = (key: string, pKey: string) => {
    if (onOpenTicket) onOpenTicket(key, pKey);
    else onNavigate(`/p/${encodeURIComponent(pKey)}/tickets/${encodeURIComponent(key)}`);
  };

  return (
    <div className={`grid grid-cols-1 ${compact ? "gap-4" : "lg:grid-cols-3 gap-6"}`}>
      <div className={compact ? "space-y-4" : "lg:col-span-2 space-y-4"}>
        {d.conflict && (
          <ConflictBanner
            conflict={d.conflict}
            isForcing={d.patchMutation.isPending}
            onReloadLatest={d.reloadFromConflict}
            onForceSave={() => {
              if (!d.conflict) return;
              d.patchMutation.mutate({
                version: d.conflict.serverState.version,
                payload: d.conflict.pendingPayload,
              });
            }}
            onDismiss={() => d.setConflict(null)}
          />
        )}

        {d.mutationError && (
          <div role="alert" className="p-3 rounded bg-signal-danger-bg text-signal-danger text-xs flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" strokeWidth={1.75} />
            <span>{d.mutationError}</span>
          </div>
        )}

        <section className="bg-surface-1 border border-border-hairline rounded-md p-4 space-y-3">
          <div className="flex items-center gap-2 text-xs font-mono text-ink-muted">
            <button type="button" onClick={() => onNavigate(`/p/${encProj}/backlog`)} className="hover:text-accent-primary">
              {ticket.project_key}
            </button>
            <span>/</span>
            <span className="text-ink-primary font-semibold">{ticket.key}</span>
          </div>

          <input
            type="text"
            aria-label="Ticket title"
            disabled={!canEdit}
            value={d.titleDraft}
            onChange={(e) => d.setTitleDraft(e.target.value)}
            className="w-full px-2.5 py-1.5 text-lg font-semibold rounded bg-surface-canvas border border-border-hairline focus:border-border-strong text-ink-primary"
          />

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-ink-muted">Description (Markdown)</span>
              <div className="inline-flex rounded border border-border-hairline bg-surface-2 p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setDescMode("edit")}
                  className={`px-2 py-0.5 rounded inline-flex items-center gap-1 ${
                    descMode === "edit" ? "bg-surface-1 text-ink-primary" : "text-ink-secondary"
                  }`}
                >
                  <Pencil className="w-3 h-3" strokeWidth={1.75} /> Edit
                </button>
                <button
                  type="button"
                  onClick={() => setDescMode("preview")}
                  className={`px-2 py-0.5 rounded inline-flex items-center gap-1 ${
                    descMode === "preview" ? "bg-surface-1 text-ink-primary" : "text-ink-secondary"
                  }`}
                >
                  <Eye className="w-3 h-3" strokeWidth={1.75} /> Preview
                </button>
              </div>
            </div>

            {descMode === "edit" ? (
              <textarea
                aria-label="Ticket description"
                rows={5}
                disabled={!canEdit}
                value={d.descDraft}
                onChange={(e) => d.setDescDraft(e.target.value)}
                placeholder="Describe acceptance criteria, steps to reproduce, or technical notes..."
                className="w-full p-2.5 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary resize-y"
              />
            ) : (
              <div className="min-h-24 p-3 rounded border border-border-hairline bg-surface-canvas space-y-1">
                {renderMarkdownPreview(d.descDraft)}
              </div>
            )}

            {canEdit && (
              <div className="flex items-center justify-end gap-2">
                {isDirtyText && (
                  <button
                    type="button"
                    onClick={() => {
                      d.setTitleDraft(ticket.title);
                      d.setDescDraft(ticket.description_md);
                    }}
                    className="h-8 px-3 rounded border border-border-strong bg-surface-2 text-xs text-ink-secondary hover:text-ink-primary"
                  >
                    Discard
                  </button>
                )}
                <button
                  type="button"
                  disabled={!isDirtyText || !d.titleDraft.trim() || d.patchMutation.isPending}
                  onClick={() =>
                    d.patchMutation.mutate({
                      version: ticket.version,
                      payload: { title: d.titleDraft.trim(), description_md: d.descDraft },
                    })
                  }
                  className="h-8 px-3 rounded bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover text-xs font-medium inline-flex items-center gap-1.5 disabled:opacity-50"
                >
                  <Save className="w-3.5 h-3.5" strokeWidth={1.75} />
                  <span>{d.patchMutation.isPending ? "Saving..." : "Save Changes"}</span>
                </button>
              </div>
            )}
          </div>
        </section>

        <TicketSubtasksAndLinks
          ticket={ticket}
          links={d.linksQuery.data?.items ?? []}
          canEdit={canEdit}
          isCreatingSubtask={d.createSubtaskMutation.isPending}
          isMutatingLink={d.createLinkMutation.isPending || d.deleteLinkMutation.isPending}
          onCreateSubtask={(title) => d.createSubtaskMutation.mutate(title)}
          onCreateLink={(payload) => d.createLinkMutation.mutate(payload)}
          onDeleteLink={(linkId) => d.deleteLinkMutation.mutate(linkId)}
          onOpenTicket={handleOpenRelated}
        />

        <TicketAttachmentsPanel
          attachments={d.attachmentsQuery.data?.items ?? []}
          canUpload={canEdit}
          isUploading={d.uploadAttachmentMutation.isPending}
          isDeleting={d.deleteAttachmentMutation.isPending}
          onUpload={(file) => d.uploadAttachmentMutation.mutate(file)}
          onDelete={(id) => d.deleteAttachmentMutation.mutate(id)}
        />

        <TicketDiscussionPanel
          comments={d.commentsQuery.data?.items ?? []}
          activity={d.activityQuery.data?.items ?? []}
          members={d.membersQuery.data ?? []}
          currentUserId={currentUserId}
          canComment={canEdit}
          isSubmittingComment={d.createCommentMutation.isPending}
          onCreateComment={(bodyMd) => d.createCommentMutation.mutate(bodyMd)}
          onUpdateComment={(id, bodyMd) => d.updateCommentMutation.mutate({ id, bodyMd })}
          onDeleteComment={(id) => d.deleteCommentMutation.mutate(id)}
        />
      </div>

      <div>
        <TicketMetadataRail
          ticket={ticket}
          statuses={d.overviewQuery.data?.statuses.length ? d.overviewQuery.data.statuses : FALLBACK_STATUSES}
          allowedTransitions={d.transitionsQuery.data?.transitions ?? []}
          members={d.membersQuery.data ?? []}
          labels={d.overviewQuery.data?.labels ?? []}
          watchers={d.watchersQuery.data}
          sprintsEnabled={d.overviewQuery.data?.project.sprints_enabled ?? true}
          canEdit={canEdit}
          isUpdating={d.patchMutation.isPending}
          isTransitioning={d.transitionMutation.isPending}
          isTogglingWatch={d.toggleWatchMutation.isPending}
          onPatch={(payload) => d.patchMutation.mutate({ version: ticket.version, payload })}
          onTransition={(payload) => d.transitionMutation.mutate({ version: ticket.version, payload })}
          onToggleWatch={(watching) => d.toggleWatchMutation.mutate(watching)}
        />
      </div>
    </div>
  );
}
