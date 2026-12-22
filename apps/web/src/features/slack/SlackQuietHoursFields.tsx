interface SlackQuietHoursFieldsProps {
  enabled: boolean;
  start: string;
  end: string;
  timezone: string;
  weekends: boolean;
  urgentBypass: boolean;
  disabled: boolean;
  onEnabledChange: (v: boolean) => void;
  onStartChange: (v: string) => void;
  onEndChange: (v: string) => void;
  onTimezoneChange: (v: string) => void;
  onWeekendsChange: (v: boolean) => void;
  onUrgentBypassChange: (v: boolean) => void;
}

export function SlackQuietHoursFields({
  enabled,
  start,
  end,
  timezone,
  weekends,
  urgentBypass,
  disabled,
  onEnabledChange,
  onStartChange,
  onEndChange,
  onTimezoneChange,
  onWeekendsChange,
  onUrgentBypassChange,
}: SlackQuietHoursFieldsProps) {
  return (
    <div className="p-3 rounded bg-surface-canvas border border-border-hairline space-y-3">
      <label className="flex items-center gap-2 text-xs font-medium text-ink-primary">
        <input
          type="checkbox"
          disabled={disabled}
          checked={enabled}
          onChange={(e) => onEnabledChange(e.target.checked)}
        />
        <span>Enable Quiet Hours (defer non-urgent Slack alerts)</span>
      </label>
      {enabled && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <label htmlFor="qh-start" className="block text-xs text-ink-secondary mb-1">
              Start (HH:MM)
            </label>
            <input
              id="qh-start"
              type="time"
              disabled={disabled}
              value={start}
              onChange={(e) => onStartChange(e.target.value)}
              className="w-full h-8 px-2 text-xs font-mono rounded bg-surface-1 border border-border-strong"
            />
          </div>
          <div>
            <label htmlFor="qh-end" className="block text-xs text-ink-secondary mb-1">
              End (HH:MM)
            </label>
            <input
              id="qh-end"
              type="time"
              disabled={disabled}
              value={end}
              onChange={(e) => onEndChange(e.target.value)}
              className="w-full h-8 px-2 text-xs font-mono rounded bg-surface-1 border border-border-strong"
            />
          </div>
          <div>
            <label htmlFor="qh-tz" className="block text-xs text-ink-secondary mb-1">
              Timezone
            </label>
            <input
              id="qh-tz"
              type="text"
              disabled={disabled}
              value={timezone}
              onChange={(e) => onTimezoneChange(e.target.value)}
              className="w-full h-8 px-2 text-xs font-mono rounded bg-surface-1 border border-border-strong"
            />
          </div>
          <label className="flex items-center gap-2 text-xs text-ink-secondary">
            <input
              type="checkbox"
              disabled={disabled}
              checked={weekends}
              onChange={(e) => onWeekendsChange(e.target.checked)}
            />
            <span>Mute weekends</span>
          </label>
          <label className="flex items-center gap-2 text-xs text-ink-secondary md:col-span-2">
            <input
              type="checkbox"
              disabled={disabled}
              checked={urgentBypass}
              onChange={(e) => onUrgentBypassChange(e.target.checked)}
            />
            <span>Allow URGENT priority alerts to bypass quiet hours</span>
          </label>
        </div>
      )}
    </div>
  );
}
