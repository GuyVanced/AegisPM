import { Send } from "lucide-react";
import { FormEvent } from "react";

interface SlackBindFormProps {
  channelId: string;
  overrideToken: string;
  digestTime: string;
  allowPublic: boolean;
  canConfigure: boolean;
  isBusy: boolean;
  onChannelIdChange: (v: string) => void;
  onOverrideTokenChange: (v: string) => void;
  onDigestTimeChange: (v: string) => void;
  onAllowPublicChange: (v: boolean) => void;
  onSubmit: (e: FormEvent) => void;
  onTest: () => void;
}

export function SlackBindForm({
  channelId,
  overrideToken,
  digestTime,
  allowPublic,
  canConfigure,
  isBusy,
  onChannelIdChange,
  onOverrideTokenChange,
  onDigestTimeChange,
  onAllowPublicChange,
  onSubmit,
  onTest,
}: SlackBindFormProps) {
  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <div>
          <label htmlFor="slack-channel-id" className="block text-xs font-medium text-ink-secondary mb-1">
            Private Slack Channel ID
          </label>
          <input
            id="slack-channel-id"
            type="text"
            required
            placeholder="C07PRIVATE01"
            disabled={!canConfigure || isBusy}
            value={channelId}
            onChange={(e) => onChannelIdChange(e.target.value)}
            className="w-full h-9 px-3 text-sm font-mono rounded bg-surface-canvas border border-border-strong disabled:opacity-60"
          />
        </div>
        <div>
          <label htmlFor="slack-override-token" className="block text-xs font-medium text-ink-secondary mb-1">
            Per-Project Bot Token Override (optional)
          </label>
          <input
            id="slack-override-token"
            type="password"
            autoComplete="off"
            placeholder="xoxb-... (encrypted at rest)"
            disabled={!canConfigure || isBusy}
            value={overrideToken}
            onChange={(e) => onOverrideTokenChange(e.target.value)}
            className="w-full h-9 px-3 text-sm font-mono rounded bg-surface-canvas border border-border-strong disabled:opacity-60"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 items-center">
        <div>
          <label htmlFor="slack-bind-digest" className="block text-xs font-medium text-ink-secondary mb-1">
            Daily Digest Time (HH:MM)
          </label>
          <input
            id="slack-bind-digest"
            type="time"
            disabled={!canConfigure || isBusy}
            value={digestTime}
            onChange={(e) => onDigestTimeChange(e.target.value)}
            className="w-full h-9 px-3 text-sm font-mono rounded bg-surface-canvas border border-border-strong disabled:opacity-60"
          />
        </div>
        <label className="flex items-center gap-2 text-xs text-ink-secondary pt-4">
          <input
            type="checkbox"
            disabled={!canConfigure || isBusy}
            checked={allowPublic}
            onChange={(e) => onAllowPublicChange(e.target.checked)}
          />
          <span>Allow public channel (not recommended for confidential projects)</span>
        </label>
      </div>

      <div className="flex items-center gap-2">
        <button
          type="submit"
          disabled={!canConfigure || isBusy || !channelId.trim()}
          className="h-9 px-4 rounded text-xs font-medium bg-accent-primary text-ink-inverse disabled:opacity-50"
        >
          Bind Slack Channel
        </button>
        <button
          type="button"
          disabled={!canConfigure || isBusy || !channelId.trim()}
          onClick={onTest}
          className="h-9 px-3 rounded text-xs font-medium border border-border-strong bg-surface-canvas hover:bg-surface-2 flex items-center gap-1.5 disabled:opacity-50"
        >
          <Send className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
          <span>Test Channel</span>
        </button>
      </div>
    </form>
  );
}
