import { Download, Eye } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "../../shared/apiClient";

export interface AuditEventItem {
  id: string;
  actor_id: string | null;
  project_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string;
  override_flag: boolean;
  before_json: Record<string, unknown> | null;
  after_json: Record<string, unknown> | null;
  created_at: string;
}

export function AuditLogPage() {
  const [events, setEvents] = useState<AuditEventItem[]>([]);
  const [actionFilter, setActionFilter] = useState("");
  const [overrideOnly, setOverrideOnly] = useState(false);
  const [selected, setSelected] = useState<AuditEventItem | null>(null);

  const load = useCallback(async () => {
    const params = new URLSearchParams();
    if (actionFilter.trim()) params.set("action", actionFilter.trim());
    if (overrideOnly) params.set("override_only", "true");
    const res = await apiFetch<AuditEventItem[]>(`/api/v1/admin/audit-events?${params.toString()}`);
    setEvents(res);
  }, [actionFilter, overrideOnly]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="max-w-6xl mx-auto space-y-4">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Audit Log</h1>
          <p className="text-sm text-ink-secondary">Immutable security and lifecycle event trail.</p>
        </div>
        <div className="flex gap-2">
          <a
            href="/api/v1/admin/audit-events/export?format=csv"
            className="h-8 px-3 rounded text-xs font-medium border border-border-strong bg-surface-1 hover:bg-surface-2 flex items-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5" strokeWidth={1.75} />
            <span>Export CSV</span>
          </a>
          <a
            href="/api/v1/admin/audit-events/export?format=json"
            className="h-8 px-3 rounded text-xs font-medium border border-border-strong bg-surface-1 hover:bg-surface-2 flex items-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5" strokeWidth={1.75} />
            <span>Export JSON</span>
          </a>
        </div>
      </div>

      <div className="flex items-center gap-3 bg-surface-1 border border-border-hairline rounded-md p-3">
        <input
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          placeholder="Filter exact action (e.g. auth.login)"
          className="flex-1 h-8 px-3 text-xs font-mono rounded bg-surface-canvas border border-border-strong"
        />
        <label className="flex items-center gap-1.5 text-xs">
          <input
            type="checkbox"
            checked={overrideOnly}
            onChange={(e) => setOverrideOnly(e.target.checked)}
          />
          <span>Overrides only</span>
        </label>
        <button
          type="button"
          onClick={() => void load()}
          className="h-8 px-3 rounded text-xs font-medium bg-accent-primary text-ink-inverse"
        >
          Apply
        </button>
      </div>

      <div className="bg-surface-1 border border-border-hairline rounded-md overflow-hidden">
        <table className="w-full text-left text-xs">
          <thead className="bg-surface-2 text-ink-secondary border-b border-border-hairline">
            <tr>
              <th className="py-2 px-3">Timestamp (UTC)</th>
              <th className="py-2 px-3">Action</th>
              <th className="py-2 px-3">Resource</th>
              <th className="py-2 px-3">Override</th>
              <th className="py-2 px-3">Diff</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-hairline">
            {events.map((ev) => (
              <tr key={ev.id} className="hover:bg-surface-2">
                <td className="py-2 px-3 font-mono">{ev.created_at}</td>
                <td className="py-2 px-3 font-mono font-medium">{ev.action}</td>
                <td className="py-2 px-3 font-mono">
                  {ev.resource_type}:{ev.resource_id.slice(0, 8)}
                </td>
                <td className="py-2 px-3">
                  {ev.override_flag && (
                    <span className="px-1.5 py-0.5 rounded bg-signal-blocked-bg text-signal-blocked">
                      OVERRIDE
                    </span>
                  )}
                </td>
                <td className="py-2 px-3">
                  <button
                    type="button"
                    onClick={() => setSelected(ev)}
                    className="text-accent-primary hover:underline flex items-center gap-1"
                  >
                    <Eye className="w-3.5 h-3.5" strokeWidth={1.75} />
                    <span>Inspect</span>
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {selected && (
        <section className="bg-surface-1 border border-border-strong rounded-md p-4 space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold font-mono">{selected.action}</h2>
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="text-xs text-ink-secondary hover:text-ink-primary"
            >
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs font-mono">
            <pre className="p-2 rounded bg-surface-2 overflow-auto">
              Before: {JSON.stringify(selected.before_json, null, 2)}
            </pre>
            <pre className="p-2 rounded bg-surface-2 overflow-auto">
              After: {JSON.stringify(selected.after_json, null, 2)}
            </pre>
          </div>
        </section>
      )}
    </div>
  );
}
