import { useMutation } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, FileUp, Play, SearchCheck } from "lucide-react";
import { ChangeEvent, useState } from "react";
import { ApiError, apiFetch } from "../../shared/apiClient";

type ImportFormat = "aegis-csv" | "jira-csv" | "trello-json";

interface ImportRowError {
  row_number: number;
  field: string;
  message: string;
  external_ref: string | null;
}

interface ImportRowPreview {
  row_number: number;
  external_ref: string | null;
  title: string;
  type: string;
  status_key: string;
  priority: string;
  assignee_email: string | null;
  story_points: number | null;
  due_date: string | null;
  action: "CREATE" | "SKIP_DUPLICATE" | "ERROR";
}

interface ImportDryRunResponse {
  project_key: string;
  format: ImportFormat;
  total_rows: number;
  valid_count: number;
  duplicate_count: number;
  error_count: number;
  unmapped_assignees: string[];
  errors: ImportRowError[];
  preview: ImportRowPreview[];
}

interface ImportExecuteResponse {
  project_key: string;
  format: ImportFormat;
  created_count: number;
  skipped_duplicate_count: number;
  error_count: number;
  created_keys: string[];
  slack_suppressed: boolean;
}

interface ProjectImportPageProps {
  projectKey: string;
  onNavigate: (path: string) => void;
}

export function ProjectImportPage({ projectKey, onNavigate }: ProjectImportPageProps) {
  const encKey = encodeURIComponent(projectKey);
  const [format, setFormat] = useState<ImportFormat>("jira-csv");
  const [content, setContent] = useState("");
  const [statusMapText, setStatusMapText] = useState("{}");
  const [parseError, setParseError] = useState<string | null>(null);
  const [dryRunResult, setDryRunResult] = useState<ImportDryRunResponse | null>(null);
  const [execResult, setExecResult] = useState<ImportExecuteResponse | null>(null);

  const buildPayload = () => {
    setParseError(null);
    let parsedMap: Record<string, string> = {};
    if (statusMapText.trim()) {
      try {
        const obj: unknown = JSON.parse(statusMapText);
        if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
          throw new Error("Status map must be a JSON object.");
        }
        parsedMap = Object.fromEntries(
          Object.entries(obj as Record<string, unknown>).map(([k, v]) => [k, String(v)]),
        );
      } catch (err) {
        setParseError(err instanceof Error ? err.message : "Invalid status map JSON.");
        return null;
      }
    }
    if (!content.trim()) {
      setParseError("Upload a CSV/JSON file or paste import content first.");
      return null;
    }
    return { format, content, status_map: parsedMap };
  };

  const dryRunMutation = useMutation({
    mutationFn: async () => {
      const payload = buildPayload();
      if (!payload) throw new Error("INVALID_FORM");
      return apiFetch<ImportDryRunResponse>(`/api/v1/projects/${encKey}/imports/dry-run`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    onSuccess: (res) => {
      setDryRunResult(res);
      setExecResult(null);
    },
    onError: (err) => {
      if (err instanceof Error && err.message === "INVALID_FORM") return;
      setParseError(err instanceof ApiError ? err.detail : "Dry-run validation failed.");
    },
  });

  const executeMutation = useMutation({
    mutationFn: async () => {
      const payload = buildPayload();
      if (!payload) throw new Error("INVALID_FORM");
      return apiFetch<ImportExecuteResponse>(`/api/v1/projects/${encKey}/imports/execute`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    onSuccess: (res) => {
      setExecResult(res);
    },
    onError: (err) => {
      if (err instanceof Error && err.message === "INVALID_FORM") return;
      setParseError(err instanceof ApiError ? err.detail : "Import execution failed.");
    },
  });

  const handleFileUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    setContent(text);
    setDryRunResult(null);
    setExecResult(null);
    if (file.name.toLowerCase().endsWith(".json")) {
      setFormat("trello-json");
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <header>
        <h1 className="text-xl font-semibold text-ink-primary flex items-center gap-2">
          <FileUp className="w-5 h-5 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />
          <span>{projectKey} — Backlog Importer</span>
        </h1>
        <p className="text-xs text-ink-secondary mt-0.5">
          Migrate from AegisPM CSV, Jira CSV, or Trello JSON with dry-run validation, idempotent external-ID
          deduplication, and automatic Slack flood suppression.
        </p>
      </header>

      <section className="bg-surface-1 border border-border-hairline rounded p-5 space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-1">
            <label htmlFor="import-format" className="block text-xs font-medium text-ink-secondary">
              Source Format
            </label>
            <select
              id="import-format"
              value={format}
              onChange={(e) => setFormat(e.target.value as ImportFormat)}
              className="w-full h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong text-ink-primary"
            >
              <option value="aegis-csv">AegisPM CSV</option>
              <option value="jira-csv">Jira CSV Export</option>
              <option value="trello-json">Trello Board JSON</option>
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="import-file" className="block text-xs font-medium text-ink-secondary">
              Upload File (.csv / .json)
            </label>
            <input
              id="import-file"
              type="file"
              accept=".csv,.json,text/csv,application/json"
              onChange={(e) => void handleFileUpload(e)}
              className="w-full h-9 text-xs text-ink-secondary file:mr-3 file:h-9 file:px-3 file:rounded file:border-0 file:bg-surface-2 file:text-ink-primary"
            />
          </div>
        </div>

        <div className="space-y-1">
          <label htmlFor="import-content" className="block text-xs font-medium text-ink-secondary">
            Import Payload (CSV or JSON)
          </label>
          <textarea
            id="import-content"
            rows={7}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="Issue key,Summary,Issue Type,Status,Priority,Story Points"
            className="w-full p-3 text-xs font-mono rounded bg-surface-canvas border border-border-strong text-ink-primary"
          />
        </div>

        <div className="space-y-1">
          <label htmlFor="import-status-map" className="block text-xs font-medium text-ink-secondary">
            Optional Status Mapping (JSON)
          </label>
          <input
            id="import-status-map"
            type="text"
            value={statusMapText}
            onChange={(e) => setStatusMapText(e.target.value)}
            className="w-full h-9 px-3 text-xs font-mono rounded bg-surface-canvas border border-border-strong text-ink-primary"
          />
        </div>

        {parseError && (
          <div
            role="alert"
            className="p-3 rounded bg-signal-danger-bg text-signal-danger text-xs flex items-center gap-2"
          >
            <AlertCircle className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>{parseError}</span>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => dryRunMutation.mutate()}
            disabled={dryRunMutation.isPending}
            className="inline-flex items-center gap-1.5 h-9 px-4 rounded text-xs font-medium bg-surface-2 border border-border-strong text-ink-primary hover:bg-surface-3"
          >
            <SearchCheck className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            {dryRunMutation.isPending ? "Validating…" : "Dry-Run Preview"}
          </button>

          <button
            type="button"
            onClick={() => executeMutation.mutate()}
            disabled={
              executeMutation.isPending || !dryRunResult || dryRunResult.error_count > 0
            }
            className="inline-flex items-center gap-1.5 h-9 px-4 rounded text-xs font-medium bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover disabled:opacity-50"
          >
            <Play className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            {executeMutation.isPending ? "Importing…" : "Execute Import"}
          </button>
        </div>
      </section>

      {execResult && (
        <section className="bg-surface-1 border border-signal-success rounded p-4 text-xs space-y-2">
          <div className="flex items-center gap-2 font-semibold text-signal-success">
            <CheckCircle2 className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>
              Import complete: {execResult.created_count} created, {execResult.skipped_duplicate_count} duplicates
              skipped (Slack notifications suppressed).
            </span>
          </div>
          {execResult.created_keys.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {execResult.created_keys.slice(0, 20).map((k) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => onNavigate(`/p/${projectKey}/tickets/${encodeURIComponent(k)}`)}
                  className="font-mono px-2 py-0.5 rounded bg-surface-2 text-accent-primary hover:underline"
                >
                  {k}
                </button>
              ))}
            </div>
          )}
        </section>
      )}

      {dryRunResult && (
        <section className="bg-surface-1 border border-border-hairline rounded p-5 space-y-4">
          <div className="flex flex-wrap gap-4 text-xs tabular-nums">
            <span>Total rows: <strong>{dryRunResult.total_rows}</strong></span>
            <span className="text-signal-success">Create: <strong>{dryRunResult.valid_count}</strong></span>
            <span className="text-ink-secondary">Skip duplicate: <strong>{dryRunResult.duplicate_count}</strong></span>
            <span className={dryRunResult.error_count > 0 ? "text-signal-danger" : "text-ink-secondary"}>
              Errors: <strong>{dryRunResult.error_count}</strong>
            </span>
          </div>

          {dryRunResult.unmapped_assignees.length > 0 && (
            <div className="p-2.5 rounded bg-signal-blocked-bg text-signal-blocked text-xs">
              Unmapped assignees will default to Unassigned: {dryRunResult.unmapped_assignees.join(", ")}
            </div>
          )}

          {dryRunResult.errors.length > 0 && (
            <div className="space-y-1">
              <h2 className="text-xs font-semibold text-signal-danger">Validation Errors</h2>
              <ul className="text-xs text-signal-danger space-y-1 font-mono">
                {dryRunResult.errors.map((e, i) => (
                  <li key={`${e.row_number}-${e.field}-${i}`}>
                    Row {e.row_number} [{e.field}]: {e.message}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-ink-muted border-b border-border-hairline">
                  <th className="py-1.5 pr-2">Row</th>
                  <th className="py-1.5 px-2">Action</th>
                  <th className="py-1.5 px-2">Ref</th>
                  <th className="py-1.5 px-2">Title</th>
                  <th className="py-1.5 px-2">Status</th>
                  <th className="py-1.5 pl-2">Priority</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-hairline tabular-nums">
                {dryRunResult.preview.map((r) => (
                  <tr key={`${r.row_number}-${r.external_ref ?? r.title}`}>
                    <td className="py-1.5 pr-2 font-mono">{r.row_number}</td>
                    <td className="py-1.5 px-2 font-mono">
                      <span
                        className={
                          r.action === "CREATE"
                            ? "text-signal-success"
                            : r.action === "ERROR"
                              ? "text-signal-danger font-semibold"
                              : "text-ink-muted"
                        }
                      >
                        {r.action}
                      </span>
                    </td>
                    <td className="py-1.5 px-2 font-mono text-ink-muted">{r.external_ref ?? "—"}</td>
                    <td className="py-1.5 px-2 text-ink-primary max-w-xs truncate">{r.title}</td>
                    <td className="py-1.5 px-2 font-mono">{r.status_key}</td>
                    <td className="py-1.5 pl-2 font-mono">{r.priority}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
