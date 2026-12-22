import { FolderPlus, RotateCcw } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import { ApiError, apiFetch } from "../../shared/apiClient";

interface AdminProjectItem {
  id: string;
  key: string;
  name: string;
  template_type: string;
  status: string;
}

export function AdminProjectsPage({
  onNavigate,
  onProjectsChanged,
}: {
  onNavigate: (path: string) => void;
  onProjectsChanged: () => void;
}) {
  const [projects, setProjects] = useState<AdminProjectItem[]>([]);
  const [key, setKey] = useState("");
  const [name, setName] = useState("");
  const [templateType, setTemplateType] = useState("SOFTWARE_SCRUM");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const load = async () => {
    const res = await apiFetch<AdminProjectItem[]>("/api/v1/admin/projects");
    setProjects(res);
  };

  useEffect(() => {
    void load();
  }, []);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    try {
      await apiFetch("/api/v1/projects", {
        method: "POST",
        body: JSON.stringify({ key: key.toUpperCase(), name, template_type: templateType }),
      });
      setKey("");
      setName("");
      await load();
      onProjectsChanged();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Project creation failed.");
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <h1 className="text-xl font-semibold">Project Registry</h1>

      {errorMsg && (
        <div role="alert" className="px-3 py-2 rounded text-xs bg-signal-danger-bg text-signal-danger">
          {errorMsg}
        </div>
      )}

      <form onSubmit={handleCreate} className="bg-surface-1 border border-border-hairline rounded-md p-4 flex flex-wrap gap-2">
        <input
          required
          value={key}
          onChange={(e) => setKey(e.target.value.toUpperCase())}
          placeholder="KEY (e.g. CORE)"
          className="w-32 h-9 px-3 text-sm font-mono rounded bg-surface-canvas border border-border-strong"
        />
        <input
          required
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Project name"
          className="flex-1 min-w-48 h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong"
        />
        <select
          value={templateType}
          onChange={(e) => setTemplateType(e.target.value)}
          className="h-9 px-2 text-sm rounded bg-surface-canvas border border-border-strong"
        >
          <option value="SOFTWARE_SCRUM">Software Scrum</option>
          <option value="SOFTWARE_KANBAN">Software Kanban</option>
          <option value="DESIGN_REVIEW">Design Review</option>
          <option value="GENERAL_OPS">General Ops</option>
        </select>
        <button
          type="submit"
          className="h-9 px-3 rounded text-sm font-medium bg-accent-primary text-ink-inverse flex items-center gap-1.5"
        >
          <FolderPlus className="w-4 h-4" strokeWidth={1.75} />
          <span>Create Project</span>
        </button>
      </form>

      <div className="bg-surface-1 border border-border-hairline rounded-md divide-y divide-border-hairline">
        {projects.map((p) => (
          <div key={p.id} className="p-3 flex items-center justify-between gap-4 text-sm">
            <div>
              <button
                type="button"
                onClick={() => onNavigate(`/p/${p.key}/overview`)}
                className="font-medium hover:text-accent-primary"
              >
                <span className="font-mono mr-2">{p.key}</span>
                {p.name}
              </button>
              <div className="text-xs text-ink-muted">{p.template_type}</div>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-mono px-2 py-0.5 rounded bg-surface-2">{p.status}</span>
              {p.status === "ARCHIVED" && (
                <button
                  type="button"
                  onClick={async () => {
                    await apiFetch(`/api/v1/projects/${p.key}/unarchive`, { method: "POST" });
                    await load();
                    onProjectsChanged();
                  }}
                  className="h-7 px-2 rounded text-xs border border-border-strong hover:bg-surface-2 flex items-center gap-1"
                >
                  <RotateCcw className="w-3.5 h-3.5" strokeWidth={1.75} />
                  <span>Unarchive</span>
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
