import { AlertCircle, CheckCircle2, KeyRound, Lock, Send, ShieldCheck, Trash2 } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import { ApiError } from "../../shared/apiClient";
import { SlackBindForm } from "./SlackBindForm";
import { SlackQuietHoursFields } from "./SlackQuietHoursFields";
import type {
  QuietHoursConfig,
  SlackBindingCreateRequest,
  SlackBindingRead,
  SlackBindingUpdateRequest,
  SlackTestRequest,
  SlackTestResponse,
} from "./slackTypes";

interface SlackBindingCardProps {
  activeBinding: SlackBindingRead | null;
  canConfigure: boolean;
  isBusy: boolean;
  onCreate: (payload: SlackBindingCreateRequest) => Promise<SlackBindingRead>;
  onUpdate: (bindingId: string, payload: SlackBindingUpdateRequest) => Promise<SlackBindingRead>;
  onDisable: (bindingId: string) => Promise<void>;
  onTest: (payload: SlackTestRequest) => Promise<SlackTestResponse>;
}

function formatError(err: unknown): { code: string | null; detail: string } {
  if (err instanceof ApiError) {
    return { code: err.errorCode, detail: err.detail };
  }
  return { code: null, detail: err instanceof Error ? err.message : "Slack operation failed." };
}

export function SlackBindingCard({
  activeBinding,
  canConfigure,
  isBusy,
  onCreate,
  onUpdate,
  onDisable,
  onTest,
}: SlackBindingCardProps) {
  const [channelId, setChannelId] = useState("");
  const [allowPublic, setAllowPublic] = useState(false);
  const [overrideToken, setOverrideToken] = useState("");
  const [digestTime, setDigestTime] = useState("09:15");
  const [quietEnabled, setQuietEnabled] = useState(false);
  const [quietStart, setQuietStart] = useState("22:00");
  const [quietEnd, setQuietEnd] = useState("08:00");
  const [quietTz, setQuietTz] = useState("Asia/Kathmandu");
  const [quietWeekends, setQuietWeekends] = useState(false);
  const [urgentBypass, setUrgentBypass] = useState(true);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorState, setErrorState] = useState<{ code: string | null; detail: string } | null>(null);

  useEffect(() => {
    if (!activeBinding) return;
    setAllowPublic(activeBinding.allow_public_channel);
    setDigestTime(activeBinding.digest_time_local || "09:15");
    const qh = activeBinding.quiet_hours_json || {};
    setQuietEnabled(Boolean(qh.enabled));
    setQuietStart(qh.start || "22:00");
    setQuietEnd(qh.end || "08:00");
    setQuietTz(qh.timezone || "Asia/Kathmandu");
    setQuietWeekends(Boolean(qh.weekends));
    setUrgentBypass(qh.urgent_bypass !== false);
  }, [activeBinding]);

  const buildQuietHours = (): QuietHoursConfig =>
    quietEnabled
      ? {
          enabled: true,
          start: quietStart,
          end: quietEnd,
          timezone: quietTz.trim() || "UTC",
          weekends: quietWeekends,
          urgent_bypass: urgentBypass,
        }
      : { enabled: false };

  const runAction = async (fn: () => Promise<string>) => {
    setFeedback(null);
    setErrorState(null);
    try {
      setFeedback(await fn());
    } catch (err) {
      setErrorState(formatError(err));
    }
  };

  const handleBind = (e: FormEvent) => {
    e.preventDefault();
    if (!channelId.trim()) return;
    void runAction(async () => {
      const created = await onCreate({
        slack_channel_id: channelId.trim(),
        allow_public_channel: allowPublic,
        override_bot_token: overrideToken.trim() || null,
        quiet_hours_json: buildQuietHours(),
        digest_time_local: digestTime,
      });
      setChannelId("");
      setOverrideToken("");
      return `Bound channel ${created.slack_channel_name || created.slack_channel_id}.`;
    });
  };

  const handleSaveSettings = (e: FormEvent) => {
    e.preventDefault();
    if (!activeBinding) return;
    void runAction(async () => {
      await onUpdate(activeBinding.id, {
        allow_public_channel: allowPublic,
        override_bot_token: overrideToken.trim() || undefined,
        quiet_hours_json: buildQuietHours(),
        digest_time_local: digestTime,
      });
      setOverrideToken("");
      return "Slack channel schedule and quiet-hours settings saved.";
    });
  };

  const handleTest = () =>
    void runAction(async () => {
      const payload = activeBinding
        ? { binding_id: activeBinding.id }
        : { slack_channel_id: channelId.trim(), allow_public_channel: allowPublic, override_bot_token: overrideToken.trim() || null };
      const res = await onTest(payload);
      return `Verified channel ${res.channel_name || res.channel_id} (message ts: ${res.message_ts ?? "ok"}).`;
    });

  const handleClearToken = () =>
    activeBinding &&
    void runAction(async () => {
      await onUpdate(activeBinding.id, { clear_override_token: true });
      return "Per-project override token cleared; reverted to workspace default.";
    });

  const handleDisable = () =>
    activeBinding &&
    void runAction(async () => {
      await onDisable(activeBinding.id);
      return "Slack channel binding disabled. Unbound projects emit in-app notifications only.";
    });

  return (
    <section className="bg-surface-1 border border-border-hairline rounded-md p-5 space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />
            <h2 className="text-sm font-semibold text-ink-primary">Isolated Slack Channel Binding</h2>
          </div>
          <p className="text-xs text-ink-secondary mt-1">
            Each private channel binds to at most one project with zero default-channel fallback.
          </p>
        </div>
        {activeBinding && (
          <div className="flex items-center gap-2">
            <span className="text-xs font-mono px-2 py-0.5 rounded bg-surface-2 border border-border-hairline">
              {activeBinding.status}
            </span>
            <span className="text-xs px-2 py-0.5 rounded bg-surface-2 text-ink-secondary flex items-center gap-1">
              <Lock className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
              {activeBinding.is_private ? "Private" : "Public"}
            </span>
          </div>
        )}
      </div>

      {errorState && (
        <div role="alert" className="p-3 rounded bg-signal-danger-bg text-signal-danger text-xs space-y-1">
          <div className="flex items-center gap-1.5 font-medium">
            <AlertCircle className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>{errorState.code ?? "SLACK_ERROR"}</span>
          </div>
          <p>{errorState.detail}</p>
        </div>
      )}

      {feedback && (
        <div role="status" className="p-3 rounded bg-surface-2 border border-border-hairline text-xs text-ink-primary flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-signal-success shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span>{feedback}</span>
        </div>
      )}

      {activeBinding ? (
        <form onSubmit={handleSaveSettings} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 p-3 rounded bg-surface-canvas border border-border-hairline text-xs">
            <div>
              <div className="text-ink-muted">Bound Channel</div>
              <div className="font-mono font-medium text-ink-primary mt-0.5">
                {activeBinding.slack_channel_name ? `#${activeBinding.slack_channel_name}` : activeBinding.slack_channel_id}
              </div>
              <div className="font-mono text-ink-muted">{activeBinding.slack_channel_id}</div>
            </div>
            <div>
              <div className="text-ink-muted">Bot Token</div>
              <div className="font-mono text-ink-primary mt-0.5 flex items-center gap-1">
                <KeyRound className="w-3.5 h-3.5 text-ink-secondary" strokeWidth={1.75} aria-hidden="true" />
                <span>
                  {activeBinding.token_configured
                    ? activeBinding.token_fingerprint ?? "Configured (masked)"
                    : "Workspace default"}
                </span>
              </div>
              {activeBinding.token_configured && canConfigure && (
                <button type="button" disabled={isBusy} onClick={handleClearToken} className="text-signal-danger hover:underline mt-0.5">
                  Clear override token
                </button>
              )}
            </div>
            <div>
              <div className="text-ink-muted">Last Verified</div>
              <div className="font-mono text-ink-primary mt-0.5">
                {activeBinding.last_verified_at ? new Date(activeBinding.last_verified_at).toLocaleString() : "Never"}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label htmlFor="slack-digest-time" className="block text-xs font-medium text-ink-secondary mb-1">
                Daily Digest Time (HH:MM)
              </label>
              <input
                id="slack-digest-time"
                type="time"
                disabled={!canConfigure || isBusy}
                value={digestTime}
                onChange={(e) => setDigestTime(e.target.value)}
                className="w-full h-9 px-3 text-sm font-mono rounded bg-surface-canvas border border-border-strong disabled:opacity-60"
              />
            </div>
            <div>
              <label htmlFor="slack-rotate-token" className="block text-xs font-medium text-ink-secondary mb-1">
                Rotate Override Bot Token (optional)
              </label>
              <input
                id="slack-rotate-token"
                type="password"
                autoComplete="off"
                placeholder="xoxb-... (stored encrypted, never shown)"
                disabled={!canConfigure || isBusy}
                value={overrideToken}
                onChange={(e) => setOverrideToken(e.target.value)}
                className="w-full h-9 px-3 text-sm font-mono rounded bg-surface-canvas border border-border-strong disabled:opacity-60"
              />
            </div>
          </div>

          <SlackQuietHoursFields
            enabled={quietEnabled}
            start={quietStart}
            end={quietEnd}
            timezone={quietTz}
            weekends={quietWeekends}
            urgentBypass={urgentBypass}
            disabled={!canConfigure || isBusy}
            onEnabledChange={setQuietEnabled}
            onStartChange={setQuietStart}
            onEndChange={setQuietEnd}
            onTimezoneChange={setQuietTz}
            onWeekendsChange={setQuietWeekends}
            onUrgentBypassChange={setUrgentBypass}
          />

          <div className="flex flex-wrap items-center gap-2">
            <button type="submit" disabled={!canConfigure || isBusy} className="h-9 px-4 rounded text-xs font-medium bg-accent-primary text-ink-inverse disabled:opacity-50">
              Save Channel Settings
            </button>
            <button type="button" disabled={!canConfigure || isBusy} onClick={handleTest} className="h-9 px-3 rounded text-xs font-medium border border-border-strong bg-surface-canvas hover:bg-surface-2 flex items-center gap-1.5 disabled:opacity-50">
              <Send className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
              <span>Test Delivery</span>
            </button>
            <button type="button" disabled={!canConfigure || isBusy} onClick={handleDisable} className="h-9 px-3 rounded text-xs font-medium bg-signal-blocked-bg text-signal-blocked flex items-center gap-1.5 disabled:opacity-50 ml-auto">
              <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
              <span>Disable Binding</span>
            </button>
          </div>
        </form>
      ) : (
        <SlackBindForm
          channelId={channelId}
          overrideToken={overrideToken}
          digestTime={digestTime}
          allowPublic={allowPublic}
          canConfigure={canConfigure}
          isBusy={isBusy}
          onChannelIdChange={setChannelId}
          onOverrideTokenChange={setOverrideToken}
          onDigestTimeChange={setDigestTime}
          onAllowPublicChange={setAllowPublic}
          onSubmit={handleBind}
          onTest={handleTest}
        />
      )}
    </section>
  );
}
