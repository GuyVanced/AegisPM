import { Maximize2, X } from "lucide-react";
import { useEffect } from "react";
import { TicketDetailView } from "./TicketDetailView";

export interface TicketDetailDrawerProps {
  ticketKey: string;
  projectKey?: string | null;
  currentUserId: string;
  onClose: () => void;
  onNavigate: (path: string) => void;
}

export function TicketDetailDrawer({
  ticketKey,
  projectKey,
  currentUserId,
  onClose,
  onNavigate,
}: TicketDetailDrawerProps) {
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const inferredProjectKey = projectKey || ticketKey.split("-")[0] || "";

  const handleOpenFullPage = () => {
    if (!inferredProjectKey) return;
    onNavigate(`/p/${encodeURIComponent(inferredProjectKey)}/tickets/${encodeURIComponent(ticketKey)}`);
  };

  return (
    <div
      className="fixed inset-0 z-40 flex justify-end bg-surface-canvas/70"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Ticket detail ${ticketKey}`}
        className="w-full max-w-2xl h-full bg-surface-canvas border-l border-border-strong flex flex-col shadow-lg"
      >
        <div className="flex items-center justify-between gap-2 px-4 py-3 border-b border-border-hairline bg-surface-1 shrink-0">
          <span className="font-mono text-xs font-semibold text-ink-primary">{ticketKey}</span>
          <div className="flex items-center gap-1.5">
            {inferredProjectKey && (
              <button
                type="button"
                onClick={handleOpenFullPage}
                className="h-7 px-2 rounded border border-border-strong bg-surface-2 text-xs text-ink-secondary hover:text-ink-primary inline-flex items-center gap-1"
              >
                <Maximize2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                <span>Full Page</span>
              </button>
            )}
            <button
              type="button"
              aria-label="Close ticket drawer"
              onClick={onClose}
              className="p-1.5 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-2"
            >
              <X className="w-4 h-4" strokeWidth={1.75} />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          <TicketDetailView
            ticketKey={ticketKey}
            projectKey={projectKey}
            currentUserId={currentUserId}
            onNavigate={onNavigate}
            compact
          />
        </div>
      </div>
    </div>
  );
}
