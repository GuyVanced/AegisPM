import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";
import { apiFetch } from "../../shared/apiClient";
import { BurndownChart } from "./BurndownChart";
import { CycleWorkloadPanels } from "./CycleWorkloadPanels";
import {
  CycleTimeReportResponse,
  SprintBurndownResponse,
  SprintVelocityResponse,
  WorkloadReportResponse,
} from "./types";
import { VelocityChart } from "./VelocityChart";

interface ProjectOverviewMinimal {
  project: {
    key: string;
    name: string;
    sprints_enabled: boolean;
  };
}

interface SprintOption {
  id: string;
  name: string;
  status: string;
}

interface ProjectReportsPageProps {
  projectKey: string;
  onNavigate: (path: string) => void;
}

type ReportTab = "burndown" | "velocity" | "cycle-time" | "workload";

export function ProjectReportsPage({ projectKey, onNavigate }: ProjectReportsPageProps) {
  const encKey = encodeURIComponent(projectKey);
  const [selectedSprintId, setSelectedSprintId] = useState<string>("");
  const [exportReport, setExportReport] = useState<ReportTab>("cycle-time");

  const overviewQuery = useQuery({
    queryKey: ["project-overview-reports", projectKey],
    queryFn: () => apiFetch<ProjectOverviewMinimal>(`/api/v1/projects/${encKey}/overview`),
  });
  const sprintsEnabled = overviewQuery.data?.project.sprints_enabled ?? false;

  const sprintsQuery = useQuery({
    queryKey: ["project-sprints-reports", projectKey],
    enabled: sprintsEnabled,
    queryFn: () => apiFetch<{ items: SprintOption[] }>(`/api/v1/projects/${encKey}/sprints`),
  });

  const burndownQuery = useQuery({
    queryKey: ["report-burndown", projectKey, selectedSprintId],
    enabled: sprintsEnabled,
    queryFn: () => {
      const qs = selectedSprintId ? `?sprint_id=${encodeURIComponent(selectedSprintId)}` : "";
      return apiFetch<SprintBurndownResponse>(`/api/v1/projects/${encKey}/reports/burndown${qs}`);
    },
  });

  const velocityQuery = useQuery({
    queryKey: ["report-velocity", projectKey],
    enabled: sprintsEnabled,
    queryFn: () => apiFetch<SprintVelocityResponse>(`/api/v1/projects/${encKey}/reports/velocity`),
  });

  const cycleQuery = useQuery({
    queryKey: ["report-cycle-time", projectKey],
    queryFn: () => apiFetch<CycleTimeReportResponse>(`/api/v1/projects/${encKey}/reports/cycle-time`),
  });

  const workloadQuery = useQuery({
    queryKey: ["report-workload", projectKey],
    queryFn: () => apiFetch<WorkloadReportResponse>(`/api/v1/projects/${encKey}/reports/workload`),
  });

  const effectiveExportReport: ReportTab =
    !sprintsEnabled && (exportReport === "burndown" || exportReport === "velocity")
      ? "cycle-time"
      : exportReport;

  const exportUrl = (fmt: "csv" | "json") => {
    const params = new URLSearchParams({ report: effectiveExportReport, format: fmt });
    if (effectiveExportReport === "burndown" && selectedSprintId) {
      params.set("sprint_id", selectedSprintId);
    }
    return `/api/v1/projects/${encKey}/reports/export?${params.toString()}`;
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-ink-primary">
            {projectKey} Reports &amp; Analytics
          </h1>
          <p className="text-xs text-ink-secondary mt-0.5">
            {sprintsEnabled
              ? "Sprint burndown, immutable velocity snapshots, cycle-time aging, and team workload."
              : "Kanban flow analytics: cycle-time, status aging, and team workload."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Report to export"
            value={effectiveExportReport}
            onChange={(e) => setExportReport(e.target.value as ReportTab)}
            className="h-8 px-2.5 text-xs rounded bg-surface-1 border border-border-strong text-ink-primary"
          >
            {sprintsEnabled && <option value="burndown">Burndown</option>}
            {sprintsEnabled && <option value="velocity">Velocity</option>}
            <option value="cycle-time">Cycle Time &amp; Aging</option>
            <option value="workload">Team Workload</option>
          </select>
          <a
            href={exportUrl("csv")}
            download
            className="inline-flex items-center gap-1.5 h-8 px-3 rounded text-xs font-medium bg-surface-1 border border-border-strong text-ink-primary hover:bg-surface-2"
          >
            <Download className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
            Export CSV
          </a>
          <a
            href={exportUrl("json")}
            download
            className="inline-flex items-center gap-1.5 h-8 px-3 rounded text-xs font-medium bg-surface-1 border border-border-strong text-ink-primary hover:bg-surface-2"
          >
            <Download className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
            Export JSON
          </a>
        </div>
      </header>

      {sprintsEnabled && (
        <div className="space-y-6">
          {(sprintsQuery.data?.items.length ?? 0) > 0 && (
            <div className="flex items-center gap-2">
              <label htmlFor="burndown-sprint-select" className="text-xs font-medium text-ink-secondary">
                Burndown Sprint:
              </label>
              <select
                id="burndown-sprint-select"
                value={selectedSprintId}
                onChange={(e) => setSelectedSprintId(e.target.value)}
                className="h-8 px-2.5 text-xs rounded bg-surface-1 border border-border-strong text-ink-primary"
              >
                <option value="">Active / Latest Sprint</option>
                {sprintsQuery.data?.items.map((sp) => (
                  <option key={sp.id} value={sp.id}>
                    {sp.name} ({sp.status})
                  </option>
                ))}
              </select>
            </div>
          )}

          {burndownQuery.data && <BurndownChart data={burndownQuery.data} />}
          {velocityQuery.data && <VelocityChart data={velocityQuery.data} />}
        </div>
      )}

      <CycleWorkloadPanels
        projectKey={projectKey}
        cycleTime={cycleQuery.data}
        workload={workloadQuery.data}
        sprintsEnabled={sprintsEnabled}
        onNavigate={onNavigate}
      />
    </div>
  );
}
