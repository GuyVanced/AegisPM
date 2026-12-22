import { Trash2, UserPlus } from "lucide-react";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, apiFetch } from "../../shared/apiClient";
import { ProjectOverviewData } from "./ProjectOverviewPage";

interface MemberItem {
  id: string;
  user_id: string;
  email: string;
  display_name: string;
  role: string;
}

interface DirectoryUser {
  id: string;
  email: string;
  display_name: string;
  status: string;
}

const ROLES = ["PROJECT_ADMIN", "PROJECT_LEAD", "QA_REVIEWER", "CONTRIBUTOR", "VIEWER"];

export function ProjectMembersPage({ projectKey }: { projectKey: string }) {
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [users, setUsers] = useState<DirectoryUser[]>([]);
  const [canManage, setCanManage] = useState(false);
  const [selectedUserId, setSelectedUserId] = useState("");
  const [selectedRole, setSelectedRole] = useState("CONTRIBUTOR");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [mList, ov, uList] = await Promise.all([
      apiFetch<MemberItem[]>(`/api/v1/projects/${projectKey}/members`),
      apiFetch<ProjectOverviewData>(`/api/v1/projects/${projectKey}/overview`),
      apiFetch<DirectoryUser[]>("/api/v1/admin/users").catch(() => []),
    ]);
    setMembers(mList);
    setCanManage(Boolean(ov.permissions.can_manage_members));
    setUsers(uList.filter((u) => u.status === "ACTIVE"));
  }, [projectKey]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleAdd = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    if (!selectedUserId) return;
    try {
      await apiFetch(`/api/v1/projects/${projectKey}/members`, {
        method: "POST",
        body: JSON.stringify({ user_id: selectedUserId, role: selectedRole }),
      });
      setSelectedUserId("");
      await load();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Could not add member.");
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <h1 className="text-xl font-semibold">Members & Roles — {projectKey}</h1>

      {errorMsg && (
        <div role="alert" className="px-3 py-2 rounded text-xs bg-signal-danger-bg text-signal-danger">
          {errorMsg}
        </div>
      )}

      {canManage && users.length > 0 && (
        <form onSubmit={handleAdd} className="bg-surface-1 border border-border-hairline rounded-md p-4 flex gap-2">
          <select
            value={selectedUserId}
            onChange={(e) => setSelectedUserId(e.target.value)}
            className="flex-1 h-9 px-2 text-sm rounded bg-surface-canvas border border-border-strong"
          >
            <option value="">Select user to add...</option>
            {users.map((u) => (
              <option key={u.id} value={u.id}>
                {u.display_name} ({u.email})
              </option>
            ))}
          </select>
          <select
            value={selectedRole}
            onChange={(e) => setSelectedRole(e.target.value)}
            className="h-9 px-2 text-sm rounded bg-surface-canvas border border-border-strong"
          >
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
          <button
            type="submit"
            className="h-9 px-3 rounded text-sm font-medium bg-accent-primary text-ink-inverse flex items-center gap-1.5"
          >
            <UserPlus className="w-4 h-4" strokeWidth={1.75} />
            <span>Add Member</span>
          </button>
        </form>
      )}

      <div className="bg-surface-1 border border-border-hairline rounded-md divide-y divide-border-hairline">
        {members.map((m) => (
          <div key={m.id} className="p-3 flex items-center justify-between gap-4 text-sm">
            <div>
              <div className="font-medium">{m.display_name}</div>
              <div className="text-xs text-ink-muted font-mono">{m.email}</div>
            </div>
            <div className="flex items-center gap-2">
              <select
                aria-label={`Role for ${m.display_name}`}
                disabled={!canManage}
                value={m.role}
                onChange={async (e) => {
                  setErrorMsg(null);
                  try {
                    await apiFetch(`/api/v1/projects/${projectKey}/members/${m.user_id}`, {
                      method: "PATCH",
                      body: JSON.stringify({ role: e.target.value }),
                    });
                    await load();
                  } catch (err) {
                    setErrorMsg(err instanceof ApiError ? err.detail : "Role update failed.");
                  }
                }}
                className="h-8 px-2 text-xs font-mono rounded bg-surface-canvas border border-border-strong disabled:opacity-60"
              >
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
              {canManage && (
                <button
                  type="button"
                  aria-label={`Remove ${m.display_name}`}
                  onClick={async () => {
                    setErrorMsg(null);
                    try {
                      await apiFetch(`/api/v1/projects/${projectKey}/members/${m.user_id}`, {
                        method: "DELETE",
                      });
                      await load();
                    } catch (err) {
                      setErrorMsg(err instanceof ApiError ? err.detail : "Remove failed.");
                    }
                  }}
                  className="p-1.5 text-signal-danger hover:bg-surface-2 rounded"
                >
                  <Trash2 className="w-4 h-4" strokeWidth={1.75} />
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
