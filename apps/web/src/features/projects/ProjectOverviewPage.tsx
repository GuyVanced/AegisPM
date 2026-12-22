import { AlertCircle, Layers, ShieldAlert, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { ApiError, apiFetch } from "../../shared/apiClient";

export interface ProjectOverviewData {
  project: {
    id: string;
    key: string;
    name: string;
    description: string | null;
    template_type: string;
    status: string;
    sprints_enabled: boolean;
    qa_gate_enabled: boolean;
    auditor_visible: boolean;
  };
  permissions: Record<string, boolean>;
  statuses: Array<{
    status_key: string;
    display_name: string;
    category: string;
    position: number;
  }>;
  member_count: number;
  labels: Array<{ id: string; name: string; color_token: string }>;
  my_role: string | null;
}

interface ProjectOverviewPageProps {
  projectKey: string;
  onNavigate: (path: string) => void;
}

export function ProjectOverviewPage({ projectKey, onNavigate }: ProjectOverviewPageProps) {
  const [data, setData] = useState<ProjectOverviewData | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setNotFound(false);
    setErrorMsg(null);
    setData(null);

    apiFetch<ProjectOverviewData>(`/api/v1/projects/${projectKey}/overview`)
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 404) {
          setNotFound(true);
        } else {
          setErrorMsg(err instanceof ApiError ? err.detail : "Failed to load project.");
        }
      });

    return () => {
      active = false;
    };
  }, [projectKey]);

  if (notFound) {
    return (
      <div className="max-w-lg mx-auto bg-surface-1 border border-border-hairline rounded-md p-6 space-y-2">
        <div className="flex items-center gap-2 text-ink-primary font-semibold">
          <ShieldAlert className="w-5 h-5 text-signal-blocked" strokeWidth={1.75} />
          <h1>404 — Project Not Found</h1>
        </div>
        <p className="text-sm text-ink-secondary">
          The requested project does not exist or you do not have membership access.
        </p>
        <button
          type="button"
          onClick={() => onNavigate("/my-work")}
          className="h-8 px-3 rounded text-xs font-medium bg-surface-2 hover:bg-surface-3 text-ink-primary"
        >
          Return to My Work
        </button>
      </div>
    );
  }

  if (errorMsg) {
    return (
      <div role="alert" className="max-w-5xl mx-auto p-4 rounded bg-signal-danger-bg text-signal-danger text-sm flex items-center gap-2">
        <AlertCircle className="w-4 h-4" strokeWidth={1.75} />
        <span>{errorMsg}</span>
      </div>
    );
  }

  if (!data) {
    return (
      <div aria-busy="true" className="max-w-5xl mx-auto space-y-4">
        <div className="h-8 w-64 rounded bg-surface-2 animate-pulse" />
        <div className="h-32 rounded bg-surface-2 animate-pulse" />
      </div>
    );
  }

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs px-2 py-0.5 rounded bg-surface-2 border border-border-hairline">
              {data.project.key}
            </span>
            <span className="text-xs px-2 py-0.5 rounded bg-surface-2 text-ink-secondary">
              {data.project.template_type}
            </span>
            {data.project.status === "ARCHIVED" && (
              <span className="text-xs px-2 py-0.5 rounded bg-signal-blocked-bg text-signal-blocked">
                ARCHIVED
              </span>
            )}
          </div>
          <h1 className="text-xl font-semibold mt-2">{data.project.name}</h1>
          {data.project.description && (
            <p className="text-sm text-ink-secondary mt-1">{data.project.description}</p>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={!data.permissions.can_update_settings}
            title={data.permissions.can_update_settings ? "Edit project settings" : "Requires Project Admin"}
            onClick={() => onNavigate(`/p/${data.project.key}/settings/general`)}
            className="h-8 px-3 rounded text-xs font-medium border border-border-strong bg-surface-1 hover:bg-surface-2 disabled:opacity-50"
          >
            Settings
          </button>
          <button
            type="button"
            onClick={() => onNavigate(`/p/${data.project.key}/settings/members`)}
            className="h-8 px-3 rounded text-xs font-medium border border-border-strong bg-surface-1 hover:bg-surface-2 flex items-center gap-1.5"
          >
            <Users className="w-3.5 h-3.5" strokeWidth={1.75} />
            <span>Members ({data.member_count})</span>
          </button>
        </div>
      </div>

      <section className="bg-surface-1 border border-border-hairline rounded-md p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Layers className="w-4 h-4 text-ink-secondary" strokeWidth={1.75} />
          <h2 className="text-sm font-semibold">Workflow States</h2>
        </div>
        <div className="flex flex-wrap gap-2">
          {data.statuses.map((st) => (
            <div
              key={st.status_key}
              className="px-2.5 py-1 rounded text-xs bg-surface-2 border border-border-hairline"
            >
              <span className="font-medium">{st.display_name}</span>
              <span className="ml-1.5 font-mono text-ink-muted">{st.category}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="bg-surface-1 border border-border-hairline rounded-md p-5 space-y-2">
        <h2 className="text-sm font-semibold">Labels ({data.labels.length})</h2>
        {data.labels.length === 0 ? (
          <p className="text-xs text-ink-muted">No labels defined yet for this project.</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {data.labels.map((lb) => (
              <span
                key={lb.id}
                className="px-2 py-0.5 rounded text-xs bg-surface-2 border border-border-hairline font-mono"
              >
                {lb.name} ({lb.color_token})
              </span>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
