import { Bell, CheckCircle2 } from "lucide-react";
import { useEffect, useState } from "react";
import { ApiError } from "../../shared/apiClient";
import {
  EVENT_CATALOGUE_META,
  type NotificationRuleItemUpdate,
  type NotificationRuleRead,
} from "./slackTypes";

interface SlackRulesPanelProps {
  bindingId: string;
  rules: NotificationRuleRead[];
  canConfigure: boolean;
  isSaving: boolean;
  onSave: (bindingId: string, rules: NotificationRuleItemUpdate[]) => Promise<unknown>;
}

export function SlackRulesPanel({
  bindingId,
  rules,
  canConfigure,
  isSaving,
  onSave,
}: SlackRulesPanelProps) {
  const [draft, setDraft] = useState<NotificationRuleRead[]>(rules);
  const [dirty, setDirty] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    setDraft(rules);
    setDirty(false);
  }, [rules]);

  const toggleRule = (eventType: string, enabled: boolean) => {
    setDraft((prev) => prev.map((r) => (r.event_type === eventType ? { ...r, enabled } : r)));
    setDirty(true);
    setStatusMsg(null);
  };

  const changeMode = (eventType: string, delivery_mode: "REALTIME" | "DIGEST") => {
    setDraft((prev) => prev.map((r) => (r.event_type === eventType ? { ...r, delivery_mode } : r)));
    setDirty(true);
    setStatusMsg(null);
  };

  const handleSave = async () => {
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      await onSave(
        bindingId,
        draft.map((r) => ({
          event_type: r.event_type,
          enabled: r.enabled,
          delivery_mode: r.delivery_mode,
          filter_json: r.filter_json,
        }))
      );
      setDirty(false);
      setStatusMsg("Event notification rules saved.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Failed to save notification rules.");
    }
  };

  return (
    <section className="bg-surface-1 border border-border-hairline rounded-md p-5 space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Bell className="w-4 h-4 text-ink-secondary" strokeWidth={1.75} aria-hidden="true" />
            <h2 className="text-sm font-semibold text-ink-primary">Curated Event Rules</h2>
          </div>
          <p className="text-xs text-ink-secondary mt-1">
            High-signal events only. Noisy metadata edits (title/description/label tweaks) are always disabled.
          </p>
        </div>
        <button
          type="button"
          disabled={!canConfigure || !dirty || isSaving}
          onClick={() => void handleSave()}
          className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse disabled:opacity-50"
        >
          {isSaving ? "Saving..." : "Save Event Rules"}
        </button>
      </div>

      {errorMsg && (
        <div role="alert" className="p-2.5 rounded bg-signal-danger-bg text-signal-danger text-xs">
          {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div role="status" className="p-2.5 rounded bg-surface-2 border border-border-hairline text-xs flex items-center gap-1.5">
          <CheckCircle2 className="w-3.5 h-3.5 text-signal-success" strokeWidth={1.75} aria-hidden="true" />
          <span>{statusMsg}</span>
        </div>
      )}

      <div className="divide-y divide-border-hairline border border-border-hairline rounded bg-surface-canvas">
        {draft.map((rule) => {
          const meta = EVENT_CATALOGUE_META[rule.event_type] ?? {
            label: rule.event_type,
            description: "Project notification event.",
          };
          return (
            <div key={rule.event_type} className="p-3 flex flex-wrap items-center justify-between gap-3">
              <label className="flex items-start gap-2.5 cursor-pointer flex-1 min-w-60">
                <input
                  type="checkbox"
                  aria-label={`Enable ${rule.event_type}`}
                  disabled={!canConfigure || isSaving}
                  checked={rule.enabled}
                  onChange={(e) => toggleRule(rule.event_type, e.target.checked)}
                  className="mt-0.5"
                />
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-medium text-ink-primary">{meta.label}</span>
                    <span className="text-xs font-mono text-ink-muted">{rule.event_type}</span>
                    {rule.coalesce_sec > 0 && (
                      <span className="text-xs font-mono px-1.5 py-0.5 rounded bg-surface-2 text-ink-secondary">
                        coalesce {rule.coalesce_sec}s
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-ink-secondary mt-0.5">{meta.description}</p>
                </div>
              </label>

              <select
                aria-label={`Delivery mode for ${rule.event_type}`}
                disabled={!canConfigure || isSaving || !rule.enabled}
                value={rule.delivery_mode}
                onChange={(e) => changeMode(rule.event_type, e.target.value as "REALTIME" | "DIGEST")}
                className="h-8 px-2 text-xs font-mono rounded bg-surface-1 border border-border-strong disabled:opacity-50"
              >
                <option value="REALTIME">REALTIME</option>
                <option value="DIGEST">DIGEST</option>
              </select>
            </div>
          );
        })}
      </div>
    </section>
  );
}
