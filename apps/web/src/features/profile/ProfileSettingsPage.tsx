import { KeyRound, Monitor, Plus, Trash2 } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import { ApiError, apiFetch } from "../../shared/apiClient";
import { NavUser } from "../../shared/AppShell";

interface SessionItem {
  id: string;
  ip_address: string | null;
  user_agent: string | null;
  last_used_at: string;
  is_current: boolean;
}

interface PatItem {
  id: string;
  name: string;
  token_prefix: string;
  expires_at: string | null;
  revoked_at: string | null;
}

interface ProfileSettingsPageProps {
  user: NavUser;
  onUserUpdated: (user: NavUser) => void;
}

export function ProfileSettingsPage({ user, onUserUpdated }: ProfileSettingsPageProps) {
  const [displayName, setDisplayName] = useState(user.display_name);
  const [timezone, setTimezone] = useState(user.timezone);
  const [density, setDensity] = useState(String(user.preferences_json?.density ?? "comfortable"));
  const [slackHandle, setSlackHandle] = useState("");
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [pats, setPats] = useState<PatItem[]>([]);
  const [patName, setPatName] = useState("");
  const [newPlaintextPat, setNewPlaintextPat] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadCredentials = async () => {
    const [sList, pList] = await Promise.all([
      apiFetch<SessionItem[]>("/api/v1/auth/sessions"),
      apiFetch<PatItem[]>("/api/v1/tokens"),
    ]);
    setSessions(sList);
    setPats(pList);
  };

  useEffect(() => {
    void loadCredentials();
  }, []);

  const handleSaveProfile = async (e: FormEvent) => {
    e.preventDefault();
    setStatusMsg(null);
    try {
      const updated = await apiFetch<NavUser>("/api/v1/users/me/preferences", {
        method: "PATCH",
        body: JSON.stringify({
          display_name: displayName,
          timezone,
          density,
          slack_user_id: slackHandle || null,
        }),
      });
      onUserUpdated(updated);
      setStatusMsg("Profile preferences saved.");
    } catch (err) {
      setStatusMsg(err instanceof ApiError ? err.detail : "Failed to save profile.");
    }
  };

  const handleCreatePat = async (e: FormEvent) => {
    e.preventDefault();
    if (!patName.trim()) return;
    const res = await apiFetch<{ token: PatItem; plaintext_token: string }>("/api/v1/tokens", {
      method: "POST",
      body: JSON.stringify({ name: patName.trim(), scopes: ["api:read", "api:write"], expires_days: 90 }),
    });
    setNewPlaintextPat(res.plaintext_token);
    setPatName("");
    await loadCredentials();
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Profile & Access Credentials</h1>
        <p className="text-sm text-ink-secondary">Manage timezone, UI density, active sessions, and PATs.</p>
      </div>

      <form onSubmit={handleSaveProfile} className="bg-surface-1 border border-border-hairline rounded-md p-5 space-y-4">
        <h2 className="text-sm font-semibold">Preferences</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label htmlFor="prof-name" className="block text-xs font-medium text-ink-secondary mb-1">
              Display name
            </label>
            <input
              id="prof-name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              className="w-full h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong"
            />
          </div>
          <div>
            <label htmlFor="prof-tz" className="block text-xs font-medium text-ink-secondary mb-1">
              IANA Timezone
            </label>
            <input
              id="prof-tz"
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
              className="w-full h-9 px-3 text-sm font-mono rounded bg-surface-canvas border border-border-strong"
            />
          </div>
          <div>
            <label htmlFor="prof-density" className="block text-xs font-medium text-ink-secondary mb-1">
              UI Density
            </label>
            <select
              id="prof-density"
              value={density}
              onChange={(e) => setDensity(e.target.value)}
              className="w-full h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong"
            >
              <option value="comfortable">Comfortable (44px rows)</option>
              <option value="compact">Compact (34px rows)</option>
            </select>
          </div>
          <div>
            <label htmlFor="prof-slack" className="block text-xs font-medium text-ink-secondary mb-1">
              Slack User ID (optional)
            </label>
            <input
              id="prof-slack"
              value={slackHandle}
              onChange={(e) => setSlackHandle(e.target.value)}
              placeholder="U04..."
              className="w-full h-9 px-3 text-sm font-mono rounded bg-surface-canvas border border-border-strong"
            />
          </div>
        </div>
        {statusMsg && <p className="text-xs text-ink-secondary">{statusMsg}</p>}
        <button
          type="submit"
          className="h-9 px-4 rounded text-sm font-medium bg-accent-primary hover:bg-accent-primary-hover text-ink-inverse"
        >
          Save Preferences
        </button>
      </form>

      <section className="bg-surface-1 border border-border-hairline rounded-md p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Monitor className="w-4 h-4 text-ink-secondary" strokeWidth={1.75} />
          <h2 className="text-sm font-semibold">Active Sessions ({sessions.length})</h2>
        </div>
        <div className="divide-y divide-border-hairline">
          {sessions.map((s) => (
            <div key={s.id} className="py-2 flex items-center justify-between text-xs">
              <div>
                <span className="font-mono">{s.ip_address ?? "unknown"}</span>
                {s.is_current && (
                  <span className="ml-2 px-1.5 py-0.5 rounded bg-accent-primary-soft text-accent-primary">
                    Current
                  </span>
                )}
              </div>
              {!s.is_current && (
                <button
                  type="button"
                  onClick={async () => {
                    await apiFetch(`/api/v1/auth/sessions/${s.id}`, { method: "DELETE" });
                    await loadCredentials();
                  }}
                  className="text-signal-danger hover:underline"
                >
                  Revoke
                </button>
              )}
            </div>
          ))}
        </div>
      </section>

      <section className="bg-surface-1 border border-border-hairline rounded-md p-5 space-y-3">
        <div className="flex items-center gap-2">
          <KeyRound className="w-4 h-4 text-ink-secondary" strokeWidth={1.75} />
          <h2 className="text-sm font-semibold">Personal Access Tokens (PATs)</h2>
        </div>
        <form onSubmit={handleCreatePat} className="flex gap-2">
          <input
            value={patName}
            onChange={(e) => setPatName(e.target.value)}
            placeholder="Token name (e.g. aegis-cli)"
            className="flex-1 h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong"
          />
          <button
            type="submit"
            className="h-9 px-3 rounded text-sm font-medium bg-accent-primary text-ink-inverse flex items-center gap-1.5"
          >
            <Plus className="w-4 h-4" strokeWidth={1.75} />
            <span>Create Token</span>
          </button>
        </form>
        {newPlaintextPat && (
          <div className="p-3 rounded bg-signal-blocked-bg text-signal-blocked text-xs font-mono break-all">
            Copy now (shown once): {newPlaintextPat}
          </div>
        )}
        <div className="divide-y divide-border-hairline">
          {pats.map((p) => (
            <div key={p.id} className="py-2 flex items-center justify-between text-xs">
              <div>
                <span className="font-medium">{p.name}</span>
                <span className="ml-2 font-mono text-ink-muted">{p.token_prefix}...</span>
                {p.revoked_at && <span className="ml-2 text-signal-danger">Revoked</span>}
              </div>
              {!p.revoked_at && (
                <button
                  type="button"
                  onClick={async () => {
                    await apiFetch(`/api/v1/tokens/${p.id}`, { method: "DELETE" });
                    await loadCredentials();
                  }}
                  aria-label={`Revoke token ${p.name}`}
                  className="text-signal-danger flex items-center gap-1"
                >
                  <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                  <span>Revoke</span>
                </button>
              )}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
