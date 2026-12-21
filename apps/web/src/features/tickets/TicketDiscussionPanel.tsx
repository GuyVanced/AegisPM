import { Activity, AtSign, MessageSquare, Pencil, Send, Trash2 } from "lucide-react";
import { FormEvent, useState } from "react";
import { ProjectMemberItem } from "./backlogFilters";
import { CommentRead, formatTimestamp, TicketActivityItem } from "./ticketDetailTypes";

export interface TicketDiscussionPanelProps {
  comments: CommentRead[];
  activity: TicketActivityItem[];
  members: ProjectMemberItem[];
  currentUserId: string;
  canComment: boolean;
  isSubmittingComment: boolean;
  onCreateComment: (bodyMd: string) => void;
  onUpdateComment: (commentId: string, bodyMd: string) => void;
  onDeleteComment: (commentId: string) => void;
}

type FeedTab = "all" | "comments" | "activity";

function summarizeChange(item: TicketActivityItem): string {
  const after = item.after ?? {};
  const before = item.before ?? {};
  const keys = Array.from(new Set([...Object.keys(before), ...Object.keys(after)]));
  if (keys.length === 0) return item.action;
  const parts = keys.slice(0, 3).map((k) => {
    const bVal = before[k];
    const aVal = after[k];
    if (bVal !== undefined && aVal !== undefined && bVal !== aVal) {
      return `${k}: ${String(bVal)} -> ${String(aVal)}`;
    }
    if (aVal !== undefined) return `${k}: ${String(aVal)}`;
    return `${k}: ${String(bVal)}`;
  });
  return parts.join(", ");
}

export function TicketDiscussionPanel({
  comments,
  activity,
  members,
  currentUserId,
  canComment,
  isSubmittingComment,
  onCreateComment,
  onUpdateComment,
  onDeleteComment,
}: TicketDiscussionPanelProps) {
  const [tab, setTab] = useState<FeedTab>("all");
  const [bodyDraft, setBodyDraft] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState("");

  const handleSubmitComment = (e: FormEvent) => {
    e.preventDefault();
    if (!bodyDraft.trim()) return;
    onCreateComment(bodyDraft);
    setBodyDraft("");
  };

  const insertMention = (email: string) => {
    setBodyDraft((prev) => {
      const sep = prev.length > 0 && !prev.endsWith(" ") && !prev.endsWith("\n") ? " " : "";
      return `${prev}${sep}@${email} `;
    });
  };

  const handleSaveEdit = (commentId: string) => {
    if (!editDraft.trim()) return;
    onUpdateComment(commentId, editDraft);
    setEditingId(null);
    setEditDraft("");
  };

  return (
    <section className="bg-surface-1 border border-border-hairline rounded-md p-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border-hairline pb-2.5">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-ink-primary">
          <MessageSquare className="w-4 h-4 text-ink-muted" strokeWidth={1.75} />
          <span>Comments &amp; Activity</span>
        </div>
        <div className="inline-flex rounded border border-border-hairline bg-surface-2 p-0.5 text-[11px]">
          {(
            [
              { id: "all", label: `All (${comments.length + activity.length})` },
              { id: "comments", label: `Comments (${comments.length})` },
              { id: "activity", label: `Activity (${activity.length})` },
            ] as const
          ).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`px-2 py-1 rounded font-medium ${
                tab === item.id ? "bg-surface-1 text-ink-primary" : "text-ink-secondary hover:text-ink-primary"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      {canComment && tab !== "activity" && (
        <form onSubmit={handleSubmitComment} className="space-y-2">
          <textarea
            aria-label="Add comment"
            rows={3}
            placeholder="Write a comment in Markdown... Use @email to mention a project member."
            value={bodyDraft}
            onChange={(e) => setBodyDraft(e.target.value)}
            className="w-full p-2.5 text-xs rounded bg-surface-canvas border border-border-strong text-ink-primary resize-y"
          />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1">
              {members.length > 0 && (
                <>
                  <span className="inline-flex items-center gap-1 text-[11px] text-ink-muted mr-1">
                    <AtSign className="w-3 h-3" strokeWidth={1.75} />
                    Mention:
                  </span>
                  {members.slice(0, 6).map((m) => (
                    <button
                      key={m.user_id}
                      type="button"
                      onClick={() => insertMention(m.email)}
                      className="px-1.5 py-0.5 rounded bg-surface-2 hover:bg-surface-3 border border-border-hairline text-[11px] text-ink-secondary"
                    >
                      @{m.display_name}
                    </button>
                  ))}
                </>
              )}
            </div>
            <button
              type="submit"
              disabled={isSubmittingComment || !bodyDraft.trim()}
              className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover inline-flex items-center gap-1.5 disabled:opacity-50"
            >
              <Send className="w-3.5 h-3.5" strokeWidth={1.75} />
              <span>{isSubmittingComment ? "Posting..." : "Post Comment"}</span>
            </button>
          </div>
        </form>
      )}

      {tab !== "activity" && (
        <div className="space-y-2.5">
          {comments.length === 0 ? (
            <p className="text-xs text-ink-muted">No comments yet.</p>
          ) : (
            comments.map((comment) => {
              const isOwn = comment.author_id === currentUserId;
              const isEditing = editingId === comment.id;
              return (
                <article
                  key={comment.id}
                  className="rounded border border-border-hairline bg-surface-canvas p-3 space-y-2 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-ink-primary">{comment.author_display_name}</span>
                      <span className="text-[11px] text-ink-muted">{formatTimestamp(comment.created_at)}</span>
                      {comment.is_edited && (
                        <span className="text-[11px] font-mono text-ink-muted">(edited)</span>
                      )}
                    </div>
                    {isOwn && !isEditing && (
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          aria-label={`Edit comment by ${comment.author_display_name}`}
                          onClick={() => {
                            setEditingId(comment.id);
                            setEditDraft(comment.body_md);
                          }}
                          className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-2"
                        >
                          <Pencil className="w-3.5 h-3.5" strokeWidth={1.75} />
                        </button>
                        <button
                          type="button"
                          aria-label={`Delete comment by ${comment.author_display_name}`}
                          onClick={() => onDeleteComment(comment.id)}
                          className="p-1 rounded text-ink-muted hover:text-signal-danger hover:bg-surface-2"
                        >
                          <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                        </button>
                      </div>
                    )}
                  </div>

                  {isEditing ? (
                    <div className="space-y-2">
                      <textarea
                        aria-label="Edit comment body"
                        rows={3}
                        value={editDraft}
                        onChange={(e) => setEditDraft(e.target.value)}
                        className="w-full p-2 text-xs rounded bg-surface-1 border border-border-strong text-ink-primary"
                      />
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => setEditingId(null)}
                          className="h-7 px-2.5 rounded border border-border-strong bg-surface-1 text-ink-secondary"
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          onClick={() => handleSaveEdit(comment.id)}
                          className="h-7 px-2.5 rounded bg-accent-primary text-ink-inverse font-medium"
                        >
                          Save
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="whitespace-pre-wrap break-words text-ink-primary">{comment.body_md}</div>
                  )}
                </article>
              );
            })
          )}
        </div>
      )}

      {tab !== "comments" && (
        <div className="space-y-2 pt-2 border-t border-border-hairline">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            <Activity className="w-3.5 h-3.5" strokeWidth={1.75} />
            <span>Chronological Activity</span>
          </div>
          {activity.length === 0 ? (
            <p className="text-xs text-ink-muted">No recorded activity yet.</p>
          ) : (
            <ol className="space-y-1.5 text-xs">
              {activity.map((item) => (
                <li
                  key={item.id}
                  className="flex flex-wrap items-baseline justify-between gap-2 px-2.5 py-1.5 rounded bg-surface-2"
                >
                  <div className="space-x-1.5">
                    <span className="font-medium text-ink-primary">{item.actor_display_name ?? "System"}</span>
                    <span className="font-mono text-[11px] px-1 py-0.5 rounded bg-surface-1 text-ink-secondary">
                      {item.action}
                    </span>
                    <span className="text-ink-secondary">{summarizeChange(item)}</span>
                  </div>
                  <span className="text-[11px] font-mono text-ink-muted">{formatTimestamp(item.created_at)}</span>
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </section>
  );
}
