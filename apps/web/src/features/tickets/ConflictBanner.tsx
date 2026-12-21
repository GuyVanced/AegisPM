import { AlertTriangle, Check, Copy, GitCompare, RefreshCw, X } from "lucide-react";
import { useMemo, useState } from "react";
import { computeConflictDiffs, TicketConflictState } from "./ticketDetailTypes";

export interface ConflictBannerProps {
  conflict: TicketConflictState;
  isForcing: boolean;
  onReloadLatest: () => void;
  onForceSave: () => void;
  onDismiss?: () => void;
}

export function ConflictBanner({
  conflict,
  isForcing,
  onReloadLatest,
  onForceSave,
  onDismiss,
}: ConflictBannerProps) {
  const [showDiff, setShowDiff] = useState(false);
  const [copied, setCopied] = useState(false);

  const diffs = useMemo(
    () => computeConflictDiffs(conflict.pendingPayload, conflict.serverState),
    [conflict.pendingPayload, conflict.serverState]
  );

  const nextVersion = conflict.serverState.version + 1;

  const handleReloadAndCopy = async () => {
    const parts: string[] = [];
    if (conflict.localDraft.title !== undefined) {
      parts.push(`Title:\n${conflict.localDraft.title}`);
    }
    if (conflict.localDraft.description_md !== undefined) {
      parts.push(`Description:\n${conflict.localDraft.description_md}`);
    }
    const textToCopy = parts.join("\n\n") || JSON.stringify(conflict.pendingPayload, null, 2);
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(textToCopy);
        setCopied(true);
      }
    } catch {
      // Clipboard unavailable in restricted browser context; still reload latest safely.
    }
    onReloadLatest();
  };

  return (
    <div
      role="alert"
      data-testid="conflict-banner"
      className="rounded-md border border-signal-blocked bg-signal-danger-bg p-3.5 space-y-3 text-xs"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 text-signal-blocked shrink-0 mt-0.5" strokeWidth={1.75} />
          <div className="space-y-0.5">
            <div className="font-semibold text-ink-primary">
              Edit Conflict — Server is at version {conflict.serverState.version} (you edited version{" "}
              {conflict.attemptedVersion})
            </div>
            <p className="text-ink-secondary">
              {conflict.detail ||
                "Another teammate saved changes to this ticket. Your unsaved edits have been preserved."}
            </p>
          </div>
        </div>
        {onDismiss && (
          <button
            type="button"
            aria-label="Dismiss conflict banner"
            onClick={onDismiss}
            className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-2"
          >
            <X className="w-3.5 h-3.5" strokeWidth={1.75} />
          </button>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => void handleReloadAndCopy()}
          className="h-7 px-2.5 rounded border border-border-strong bg-surface-1 text-ink-primary hover:bg-surface-2 font-medium inline-flex items-center gap-1.5"
        >
          {copied ? (
            <Check className="w-3.5 h-3.5 text-accent-primary" strokeWidth={1.75} />
          ) : (
            <Copy className="w-3.5 h-3.5" strokeWidth={1.75} />
          )}
          <span>Reload latest (copy my text)</span>
        </button>

        <button
          type="button"
          onClick={() => setShowDiff((prev) => !prev)}
          className="h-7 px-2.5 rounded border border-border-strong bg-surface-1 text-ink-primary hover:bg-surface-2 font-medium inline-flex items-center gap-1.5"
        >
          <GitCompare className="w-3.5 h-3.5" strokeWidth={1.75} />
          <span>Review diff &amp; force save</span>
        </button>
      </div>

      {showDiff && (
        <div className="rounded border border-border-hairline bg-surface-1 p-3 space-y-2.5">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            Field Comparison (Your unsaved edit vs. Server v{conflict.serverState.version})
          </div>
          <div className="space-y-2">
            {diffs.map((diff) => (
              <div key={diff.field} className="grid grid-cols-1 md:grid-cols-2 gap-2">
                <div className="rounded border border-border-hairline bg-surface-canvas p-2 space-y-1">
                  <div className="text-[11px] font-medium text-ink-muted">
                    {diff.label} — Your unsaved edit
                  </div>
                  <pre className="whitespace-pre-wrap break-words font-mono text-[11px] text-ink-primary">
                    {diff.localValue}
                  </pre>
                </div>
                <div className="rounded border border-border-hairline bg-surface-2 p-2 space-y-1">
                  <div className="text-[11px] font-medium text-ink-muted">
                    {diff.label} — Server v{conflict.serverState.version}
                  </div>
                  <pre className="whitespace-pre-wrap break-words font-mono text-[11px] text-ink-secondary">
                    {diff.serverValue}
                  </pre>
                </div>
              </div>
            ))}
          </div>

          <div className="flex items-center justify-end gap-2 pt-1">
            <button
              type="button"
              disabled={isForcing}
              onClick={onForceSave}
              className="h-7 px-3 rounded bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover font-medium inline-flex items-center gap-1.5 disabled:opacity-50"
            >
              <RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} />
              <span>{isForcing ? "Saving..." : `Force save as version ${nextVersion}`}</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
