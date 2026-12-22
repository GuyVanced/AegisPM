import { BarChart3 } from "lucide-react";
import { SprintVelocityResponse } from "./types";

interface VelocityChartProps {
  data: SprintVelocityResponse;
}

export function VelocityChart({ data }: VelocityChartProps) {
  if (data.sprints.length === 0) {
    return (
      <div className="bg-surface-1 border border-border-hairline rounded p-6 text-sm text-ink-secondary">
        No completed sprint snapshots yet. Complete a sprint to freeze immutable velocity history.
      </div>
    );
  }

  const maxPts = Math.max(1, ...data.sprints.map((s) => Math.max(s.committed_points, s.completed_points)));
  const width = 680;
  const height = 230;
  const padL = 44;
  const padR = 20;
  const padT = 18;
  const padB = 42;
  const innerW = width - padL - padR;
  const innerH = height - padT - padB;
  const groupW = innerW / data.sprints.length;
  const barW = Math.min(28, Math.max(12, groupW * 0.28));

  const yFor = (val: number) => padT + innerH - (val / maxPts) * innerH;
  const hFor = (val: number) => (val / maxPts) * innerH;

  return (
    <section className="bg-surface-1 border border-border-hairline rounded p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-ink-primary flex items-center gap-2">
            <BarChart3 className="w-4 h-4 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />
            <span>Sprint Velocity (Last {data.sprints.length} Sprints)</span>
          </h2>
          <p className="text-xs text-ink-secondary mt-0.5 tabular-nums">
            Avg Committed {data.average_committed_points} pts · Avg Completed {data.average_completed_points} pts ·
            Completion Rate {data.completion_rate_pct}%
          </p>
        </div>
        <div className="flex items-center gap-4 text-xs text-ink-secondary">
          <span className="flex items-center gap-1.5">
            <span className="inline-block w-3 h-3 rounded-sm bg-border-strong" />
            Committed
          </span>
          <span className="flex items-center gap-1.5">
            <span className="inline-block w-3 h-3 rounded-sm bg-accent-primary" />
            Completed
          </span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label="Sprint velocity committed versus completed points chart"
          className="w-full max-w-3xl h-auto"
        >
          {[0, Math.round(maxPts / 2), maxPts].map((t) => (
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

          {data.sprints.map((s, idx) => {
            const cx = padL + idx * groupW + groupW / 2;
            return (
              <g key={s.sprint_id}>
                <rect
                  x={cx - barW - 2}
                  y={yFor(s.committed_points)}
                  width={barW}
                  height={hFor(s.committed_points)}
                  rx="2"
                  fill="var(--border-strong)"
                >
                  <title>{s.sprint_name} Committed: {s.committed_points} pts</title>
                </rect>
                <rect
                  x={cx + 2}
                  y={yFor(s.completed_points)}
                  width={barW}
                  height={hFor(s.completed_points)}
                  rx="2"
                  fill="var(--accent-primary)"
                >
                  <title>{s.sprint_name} Completed: {s.completed_points} pts</title>
                </rect>
                <text
                  x={cx}
                  y={height - 14}
                  textAnchor="middle"
                  fill="var(--ink-secondary)"
                  fontSize="11"
                >
                  {s.sprint_name.length > 12 ? `${s.sprint_name.slice(0, 11)}…` : s.sprint_name}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      <div className="overflow-x-auto border-t border-border-hairline pt-3">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-ink-muted border-b border-border-hairline">
              <th className="py-1.5 pr-3">Sprint</th>
              <th className="py-1.5 px-3 text-right">Committed</th>
              <th className="py-1.5 px-3 text-right">Completed</th>
              <th className="py-1.5 px-3 text-right">Scope +/-</th>
              <th className="py-1.5 pl-3 text-right">Rolled Over</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-hairline tabular-nums">
            {data.sprints.map((s) => (
              <tr key={s.sprint_id}>
                <td className="py-1.5 pr-3 font-medium text-ink-primary">{s.sprint_name}</td>
                <td className="py-1.5 px-3 text-right font-mono">{s.committed_points}</td>
                <td className="py-1.5 px-3 text-right font-mono font-medium text-accent-primary">
                  {s.completed_points}
                </td>
                <td className="py-1.5 px-3 text-right font-mono text-ink-secondary">
                  +{s.scope_added_points} / -{s.scope_removed_points}
                </td>
                <td className="py-1.5 pl-3 text-right font-mono">{s.rollover_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
