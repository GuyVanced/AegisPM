import { HelpCircle, X } from "lucide-react";
import { useEffect } from "react";

interface HelpShortcutsModalProps {
  open: boolean;
  onClose: () => void;
}

const SHORTCUTS: Array<{ keys: string; description: string }> = [
  { keys: "C", description: "Open Quick Create Ticket modal from any screen" },
  { keys: "Ctrl+K / Cmd+K", description: "Open Command Palette (jump to ticket, project, or toggle theme)" },
  { keys: "/", description: "Focus Global Full-Text Search" },
  { keys: "[", description: "Collapse or expand left navigation sidebar" },
  { keys: "Alt+Up / Alt+Down", description: "Reorder focused Backlog row (when sorted by Rank)" },
  { keys: "M", description: "Move focused Board card to another column without a mouse" },
  { keys: "J / K", description: "Navigate up/down in Notifications Inbox" },
  { keys: "?", description: "Open this Keyboard Shortcuts & Quick Help modal" },
  { keys: "Esc", description: "Close active modal, drawer, or popover" },
];

export function HelpShortcutsModal({ open, onClose }: HelpShortcutsModalProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="help-modal-title"
      className="fixed inset-0 z-50 bg-surface-inverse/50 flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg bg-surface-1 border border-border-strong rounded-md p-5 space-y-4 shadow-lg"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h2 id="help-modal-title" className="text-base font-semibold text-ink-primary flex items-center gap-2">
            <HelpCircle className="w-4 h-4 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />
            <span>Keyboard Shortcuts &amp; Quick Help</span>
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close help modal"
            className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-surface-2"
          >
            <X className="w-4 h-4" strokeWidth={1.75} />
          </button>
        </div>

        <ul className="divide-y divide-border-hairline text-xs">
          {SHORTCUTS.map((s) => (
            <li key={s.keys} className="py-2 flex items-center justify-between gap-4">
              <span className="text-ink-secondary">{s.description}</span>
              <kbd className="px-2 py-0.5 rounded bg-surface-2 border border-border-hairline font-mono text-ink-primary shrink-0">
                {s.keys}
              </kbd>
            </li>
          ))}
        </ul>

        <div className="pt-2 border-t border-border-hairline text-xs text-ink-secondary">
          Guides in repository: <span className="font-mono text-ink-primary">docs/guides/</span> (Employee
          Quickstart, PM &amp; Lead, Non-Dev Kanban, Admin Operations).
        </div>
      </div>
    </div>
  );
}
