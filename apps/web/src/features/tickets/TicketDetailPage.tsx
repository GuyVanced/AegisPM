import { ArrowLeft } from "lucide-react";
import { TicketDetailView } from "./TicketDetailView";

export interface TicketDetailPageProps {
  projectKey: string;
  ticketKey: string;
  currentUserId: string;
  onNavigate: (path: string) => void;
}

export function TicketDetailPage({
  projectKey,
  ticketKey,
  currentUserId,
  onNavigate,
}: TicketDetailPageProps) {
  return (
    <div className="max-w-6xl mx-auto space-y-4">
      <div className="flex items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => onNavigate(`/p/${encodeURIComponent(projectKey)}/backlog`)}
          className="inline-flex items-center gap-1.5 text-xs text-ink-secondary hover:text-ink-primary"
        >
          <ArrowLeft className="w-3.5 h-3.5" strokeWidth={1.75} />
          <span>Back to {projectKey} Backlog</span>
        </button>
      </div>

      <TicketDetailView
        ticketKey={ticketKey}
        projectKey={projectKey}
        currentUserId={currentUserId}
        onNavigate={onNavigate}
      />
    </div>
  );
}
