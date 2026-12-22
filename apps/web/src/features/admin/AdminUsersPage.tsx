import { KeyRound, UserPlus, UserX } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import { ApiError, apiFetch } from "../../shared/apiClient";

interface AdminUserItem {
  id: string;
  email: string;
  display_name: string;
  global_role: string;
  status: string;
}

export function AdminUsersPage() {
  const [users, setUsers] = useState<AdminUserItem[]>([]);
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState("ORG_MEMBER");
  const [oneTimeLink, setOneTimeLink] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const load = async () => {
    const res = await apiFetch<AdminUserItem[]>("/api/v1/admin/users");
    setUsers(res);
  };

  useEffect(() => {
    void load();
  }, []);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setOneTimeLink(null);
    try {
      const res = await apiFetch<{ setup_url: string }>("/api/v1/admin/users", {
        method: "POST",
        body: JSON.stringify({ email, display_name: displayName, global_role: role }),
      });
      setOneTimeLink(res.setup_url);
      setEmail("");
      setDisplayName("");
      await load();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "User creation failed.");
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <h1 className="text-xl font-semibold">User Directory</h1>

      {errorMsg && (
        <div role="alert" className="px-3 py-2 rounded text-xs bg-signal-danger-bg text-signal-danger">
          {errorMsg}
        </div>
      )}

      <form onSubmit={handleCreate} className="bg-surface-1 border border-border-hairline rounded-md p-4 flex flex-wrap gap-2">
        <input
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="new.user@office.local"
          className="flex-1 min-w-48 h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong"
        />
        <input
          required
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          placeholder="Display name"
          className="flex-1 min-w-40 h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong"
        />
        <select
          value={role}
          onChange={(e) => setRole(e.target.value)}
          className="h-9 px-2 text-sm rounded bg-surface-canvas border border-border-strong"
        >
          <option value="ORG_MEMBER">ORG_MEMBER</option>
          <option value="ORG_AUDITOR">ORG_AUDITOR</option>
          <option value="ORG_ADMIN">ORG_ADMIN</option>
        </select>
        <button
          type="submit"
          className="h-9 px-3 rounded text-sm font-medium bg-accent-primary text-ink-inverse flex items-center gap-1.5"
        >
          <UserPlus className="w-4 h-4" strokeWidth={1.75} />
          <span>Create User</span>
        </button>
      </form>

      {oneTimeLink && (
        <div className="p-3 rounded bg-signal-blocked-bg text-signal-blocked text-xs font-mono break-all">
          One-time setup/reset link (shown once): {oneTimeLink}
        </div>
      )}

      <div className="bg-surface-1 border border-border-hairline rounded-md divide-y divide-border-hairline">
        {users.map((u) => (
          <div key={u.id} className="p-3 flex items-center justify-between gap-4 text-sm">
            <div>
              <div className="font-medium">
                {u.display_name}{" "}
                <span className="ml-2 text-xs font-mono text-ink-muted">{u.global_role}</span>
              </div>
              <div className="text-xs font-mono text-ink-secondary">{u.email}</div>
            </div>
            <div className="flex items-center gap-2">
              <span
                className={`text-xs px-2 py-0.5 rounded font-mono ${
                  u.status === "ACTIVE"
                    ? "bg-signal-success-bg text-signal-success"
                    : "bg-signal-danger-bg text-signal-danger"
                }`}
              >
                {u.status}
              </span>
              <button
                type="button"
                onClick={async () => {
                  const r = await apiFetch<{ reset_url: string }>(`/api/v1/admin/users/${u.id}/reset-link`, {
                    method: "POST",
                  });
                  setOneTimeLink(r.reset_url);
                }}
                className="h-7 px-2 rounded text-xs border border-border-strong hover:bg-surface-2 flex items-center gap-1"
              >
                <KeyRound className="w-3.5 h-3.5" strokeWidth={1.75} />
                <span>Reset Link</span>
              </button>
              {u.status === "ACTIVE" && (
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      await apiFetch(`/api/v1/admin/users/${u.id}/deactivate`, { method: "POST" });
                      await load();
                    } catch (err) {
                      setErrorMsg(err instanceof ApiError ? err.detail : "Deactivate failed.");
                    }
                  }}
                  className="h-7 px-2 rounded text-xs bg-signal-danger-bg text-signal-danger flex items-center gap-1"
                >
                  <UserX className="w-3.5 h-3.5" strokeWidth={1.75} />
                  <span>Deactivate</span>
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
