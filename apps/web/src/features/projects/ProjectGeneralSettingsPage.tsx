import { Archive, Plus, Trash2 } from "lucide-react";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, apiFetch } from "../../shared/apiClient";
import { ProjectOverviewData } from "./ProjectOverviewPage";

interface ProjectGeneralSettingsPageProps {
  projectKey: string;
  onProjectMutated: () => void;
}

export function ProjectGeneralSettingsPage({ projectKey, onProjectMutated }: ProjectGeneralSettingsPageProps) {
  const [overview, setOverview] = useState<ProjectOverviewData | null>(null);
  const [name, setName] = useState("");
  const [sprintsEnabled, setSprintsEnabled] = useState(true);
  const [qaGateEnabled, setQaGateEnabled] = useState(true);
  const [labelName, setLabelName] = useState("");
  const [labelColor, setLabelColor] = useState("cobalt");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    const res = await apiFetch<ProjectOverviewData>(`/api/v1/projects/${projectKey}/overview`);
    setOverview(res);
    setName(res.project.name);
    setSprintsEnabled(res.project.sprints_enabled);
    setQaGateEnabled(res.project.qa_gate_enabled);
  }, [projectKey]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!overview) {
    return <div aria-busy="true" className="h-40 rounded bg-surface-2 animate-pulse max-w-5xl mx-auto" />;
  }

  const canEditSettings = Boolean(overview.permissions.can_update_settings);
  const canManageLabels = Boolean(overview.permissions.can_manage_labels);

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setStatusMsg(null);
    try {
      await apiFetch(`/api/v1/projects/${projectKey}/settings`, {
        method: "PATCH",
        body: JSON.stringify({
          name,
          sprints_enabled: sprintsEnabled,
          qa_gate_enabled: qaGateEnabled,
        }),
      });
      setStatusMsg("Project settings updated.");
      await load();
      onProjectMutated();
    } catch (err) {
      setStatusMsg(err instanceof ApiError ? err.detail : "Update failed.");
    }
  };

  const handleAddLabel = async (e: FormEvent) => {
    e.preventDefault();
    if (!labelName.trim()) return;
    await apiFetch(`/api/v1/projects/${projectKey}/labels`, {
      method: "POST",
      body: JSON.stringify({ name: labelName.trim(), color_token: labelColor }),
    });
    setLabelName("");
    await load();
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <h1 className="text-xl font-semibold">Project Settings — {overview.project.key}</h1>

      <form onSubmit={handleSave} className="bg-surface-1 border border-border-hairline rounded-md p-5 space-y-4">
        <div>
          <label htmlFor="proj-name" className="block text-xs font-medium text-ink-secondary mb-1">
            Project name
          </label>
          <input
            id="proj-name"
            disabled={!canEditSettings}
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="w-full h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong disabled:opacity-60"
          />
        </div>
        <div className="flex items-center gap-6">
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              disabled={!canEditSettings}
              checked={sprintsEnabled}
              onChange={(e) => setSprintsEnabled(e.target.checked)}
            />
            <span>Enable Sprints</span>
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              disabled={!canEditSettings}
              checked={qaGateEnabled}
              onChange={(e) => setQaGateEnabled(e.target.checked)}
            />
            <span>Require QA Review Gate</span>
          </label>
        </div>
        {statusMsg && <p className="text-xs text-ink-secondary">{statusMsg}</p>}
        <button
          type="submit"
          disabled={!canEditSettings}
          title={canEditSettings ? "Save settings" : "Requires Project Admin"}
          className="h-9 px-4 rounded text-sm font-medium bg-accent-primary text-ink-inverse disabled:opacity-50"
        >
          Save Settings
        </button>
      </form>

      <section className="bg-surface-1 border border-border-hairline rounded-md p-5 space-y-3">
        <h2 className="text-sm font-semibold">Labels</h2>
        <form onSubmit={handleAddLabel} className="flex gap-2">
          <input
            disabled={!canManageLabels}
            value={labelName}
            onChange={(e) => setLabelName(e.target.value)}
            placeholder="Label name"
            className="flex-1 h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong"
          />
          <select
            aria-label="Label color"
            disabled={!canManageLabels}
            value={labelColor}
            onChange={(e) => setLabelColor(e.target.value)}
            className="h-9 px-2 text-sm rounded bg-surface-canvas border border-border-strong"
          >
            <option value="slate">slate</option>
            <option value="cobalt">cobalt</option>
            <option value="amber">amber</option>
            <option value="crimson">crimson</option>
            <option value="emerald">emerald</option>
            <option value="sky">sky</option>
          </select>
          <button
            type="submit"
            disabled={!canManageLabels}
            className="h-9 px-3 rounded text-sm bg-accent-primary text-ink-inverse flex items-center gap-1 disabled:opacity-50"
          >
            <Plus className="w-4 h-4" strokeWidth={1.75} />
            <span>Add</span>
          </button>
        </form>
        <div className="divide-y divide-border-hairline">
          {overview.labels.map((lb) => (
            <div key={lb.id} className="py-2 flex items-center justify-between text-xs">
              <span className="font-mono">
                {lb.name} ({lb.color_token})
              </span>
              {canManageLabels && (
                <button
                  type="button"
                  onClick={async () => {
                    await apiFetch(`/api/v1/projects/${projectKey}/labels/${lb.id}`, { method: "DELETE" });
                    await load();
                  }}
                  aria-label={`Delete label ${lb.name}`}
                  className="text-signal-danger"
                >
                  <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                </button>
              )}
            </div>
          ))}
        </div>
      </section>

      {overview.permissions.can_archive && (
        <section className="bg-surface-1 border border-border-hairline rounded-md p-5 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold">Archive Project</h2>
            <p className="text-xs text-ink-secondary">Marks project read-only. Reversible by ORG_ADMIN.</p>
          </div>
          <button
            type="button"
            onClick={async () => {
              await apiFetch(`/api/v1/projects/${projectKey}/archive`, { method: "POST" });
              await load();
              onProjectMutated();
            }}
            className="h-9 px-3 rounded text-xs font-medium bg-signal-blocked-bg text-signal-blocked flex items-center gap-1.5"
          >
            <Archive className="w-4 h-4" strokeWidth={1.75} />
            <span>Archive Project</span>
          </button>
        </section>
      )}
    </div>
  );
}
