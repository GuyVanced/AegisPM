import { AlertTriangle, TrendingDown } from "lucide-react";
import { SprintBurndownResponse } from "./types";

interface BurndownChartProps {
  data: SprintBurndownResponse;
}

export function BurndownChart({ data }: BurndownChartProps) {
  if (!data.sprint_id || data.points.length === 0) {
    return (
      <div className="bg-surface-1 border border-border-hairline rounded p-6 text-sm text-ink-secondary">
        No burndown snapshots recorded yet for this sprint. Start a sprint to begin daily tracking.
      </div>
    );
  }

  const width = 680;
  const height = 240;
  const padL = 44;
  const padR = 20;
  const padT = 18;
  const padB = 34;
  const innerW = width - padL - padR;
  const innerH = height - padT - padB;

  const maxY = Math.max(
    1,
    data.committed_points,
    ...data.points.map((p) => Math.max(p.ideal_points, p.remaining_points, p.total_points)),
  );
  const count = data.points.length;
  const xFor = (idx: number) => (count === 1 ? padL + innerW / 2 : padL + (idx / (count - 1)) * innerW);
  const yFor = (val: number) => padT + innerH - (val / maxY) * innerH;

  const idealPath = data.points
    .map((p, i) => `${i === 0 ? "M" : "L"}${xFor(i).toFixed(1)},${yFor(p.ideal_points).toFixed(1)}`)
    .join(" ");
  const actualPath = data.points
    .map((p, i) => `${i === 0 ? "M" : "L"}${xFor(i).toFixed(1)},${yFor(p.remaining_points).toFixed(1)}`)
    .join(" ");

  const yTicks = [0, Math.round(maxY / 2), maxY];
  const latest = data.points[data.points.length - 1];

  return (
    <section className="bg-surface-1 border border-border-hairline rounded p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-ink-primary flex items-center gap-2">
            <TrendingDown className="w-4 h-4 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />
            <span>Sprint Burndown — {data.sprint_name}</span>
          </h2>
          <p className="text-xs text-ink-secondary mt-0.5 tabular-nums">
            {data.start_date ?? "—"} to {data.end_date ?? "—"} · Committed {data.committed_points} pts · Remaining{" "}
            {latest?.remaining_points ?? 0} pts ({latest?.remaining_tickets ?? 0} tickets)
          </p>
        </div>
        <div className="flex items-center gap-4 text-xs text-ink-secondary">
          <span className="flex items-center gap-1.5">
            <span className="inline-block w-4 h-0.5 border-t-2 border-dashed border-ink-muted" />
            Ideal
          </span>
          <span className="flex items-center gap-1.5">
            <span className="inline-block w-4 h-0.5 bg-accent-primary" />
            Actual Remaining
          </span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label={`Sprint burndown chart for ${data.sprint_name}`}
          className="w-full max-w-3xl h-auto"
        >
          {yTicks.map((t) => (
            <g key={t}>
              <line
                x1={padL}
                y1={yFor(t)}
                x2={width - padR}
                y2={yFor(t)}
                stroke="var(--border-hairline)"
                strokeWidth="1"
              />
              <text
                x={padL - 8}
                y={yFor(t) + 4}
                textAnchor="end"
                fill="var(--ink-muted)"
                fontSize="11"
                fontFamily="JetBrains Mono, monospace"
              >
                {t}
              </text>
            </g>
          ))}

          <path d={idealPath} fill="none" stroke="var(--ink-muted)" strokeWidth="2" strokeDasharray="5 4" />
          <path d={actualPath} fill="none" stroke="var(--accent-primary)" strokeWidth="2.5" />

          {data.points.map((p, i) => (
            <g key={p.point_date}>
              <circle
                cx={xFor(i)}
                cy={yFor(p.remaining_points)}
                r="3.5"
                fill="var(--accent-primary)"
              >
                <title>
                  {p.point_date}: Remaining {p.remaining_points} pts (Ideal {p.ideal_points})
                </title>
              </circle>
              {(i === 0 || i === count - 1 || count <= 8 || i % Math.ceil(count / 6) === 0) && (
                <text
                  x={xFor(i)}
                  y={height - 10}
                  textAnchor="middle"
                  fill="var(--ink-muted)"
                  fontSize="10"
                  fontFamily="JetBrains Mono, monospace"
                >
                  {p.point_date.slice(5)}
                </text>
              )}
            </g>
          ))}
        </svg>
      </div>

      {data.scope_markers.length > 0 && (
        <div className="border-t border-border-hairline pt-3 space-y-1.5">
          <div className="text-xs font-medium text-ink-secondary flex items-center gap-1.5">
            <AlertTriangle className="w-3.5 h-3.5 text-signal-blocked" strokeWidth={1.75} aria-hidden="true" />
            <span>Mid-Sprint Scope Changes ({data.scope_markers.length})</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {data.scope_markers.map((m, idx) => (
              <span
                key={`${m.ticket_key}-${idx}`}
                className="text-xs font-mono px-2 py-0.5 rounded bg-surface-2 border border-border-hairline text-ink-primary"
              >
                {m.event_date.slice(5)} · {m.change_type === "ADDED" ? "+" : "-"}
                {m.story_points}pt ({m.ticket_key})
              </span>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
