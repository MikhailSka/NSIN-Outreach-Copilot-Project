import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatHours, formatHoursMinutes, formatMinutes } from "../../../lib/format";
import { actionTypeLabel } from "../../../lib/labels";

import type { TimeSavedCardProps } from "./TimeSavedCard.types";

/**
 * The FR-13 before/after centerpiece (hero stat). Shows the headline time-saved
 * figure as a per-action WEIGHTED sum (ADR-016) — `minutesSaved`, also in hours
 * — over `actionsCounted` value-bearing actions. Below it, a per-action
 * breakdown (one row per `action_type`: count × (manual − assisted) = minutes
 * saved) drives a small bar chart, and a "How this is calculated" baseline map
 * states each action's manual/assisted minutes so the saved-time claim stays
 * transparent and auditable on the chart.
 */
export function TimeSavedCard({ timeSaved }: TimeSavedCardProps) {
  const { minutesSaved, actionsCounted, breakdown, baselines } = timeSaved;

  // Bars: only actions that actually contributed minutes, biggest first.
  const chartData = breakdown
    .filter((item) => item.minutesSaved > 0)
    .map((item) => ({ label: actionTypeLabel(item.actionType), minutes: item.minutesSaved }))
    .sort((a, b) => b.minutes - a.minutes);

  return (
    <section
      data-testid="analytics-time-saved"
      className="accent-grad overflow-hidden rounded-[18px] border border-line-strong p-6 text-white shadow-[0_18px_50px_-24px_rgba(124,92,255,0.7)]"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-white/80">
          Time saved
        </h2>
        <p className="text-xs text-white/70">weighted per action · stored data only</p>
      </div>

      <div className="mt-3 flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span
          data-testid="time-saved-minutes"
          className="text-4xl font-semibold tracking-tight text-white"
        >
          {formatHoursMinutes(minutesSaved)}
        </span>
        <span data-testid="time-saved-hours" className="text-lg font-medium text-white/85">
          {formatHours(minutesSaved)}
        </span>
        <span className="text-sm text-white/80">
          across{" "}
          <span data-testid="time-saved-actions-counted" className="font-medium text-white">
            {actionsCounted}
          </span>{" "}
          action{actionsCounted === 1 ? "" : "s"}
        </span>
      </div>

      {/* Per-action breakdown: count × (manual − assisted) = minutes saved (FR-13). */}
      <div
        data-testid="time-saved-breakdown"
        className="mt-4 overflow-hidden rounded-[13px] bg-white/10 backdrop-blur-sm"
      >
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs uppercase tracking-wide text-white/65">
              <th scope="col" className="px-3 py-2 font-medium">
                Action
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Count
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Per action
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Saved
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/10">
            {breakdown.length === 0 ? (
              <tr data-testid="time-saved-breakdown-empty">
                <td colSpan={4} className="px-3 py-3 text-center text-white/75">
                  No actions recorded yet.
                </td>
              </tr>
            ) : (
              breakdown.map((item) => {
                const perAction = item.manualMinutes - item.assistedMinutes;
                return (
                  <tr key={item.actionType} data-testid={`time-saved-row-${item.actionType}`}>
                    <th
                      scope="row"
                      data-testid={`time-saved-row-${item.actionType}-label`}
                      className="px-3 py-2 text-left font-normal text-white"
                    >
                      {actionTypeLabel(item.actionType)}
                    </th>
                    <td
                      data-testid={`time-saved-row-${item.actionType}-count`}
                      className="px-3 py-2 text-right tabular-nums text-white/75"
                    >
                      {item.count}
                    </td>
                    <td
                      data-testid={`time-saved-row-${item.actionType}-per-action`}
                      className="px-3 py-2 text-right tabular-nums text-white/75"
                    >
                      {item.count} × {perAction} min
                    </td>
                    <td
                      data-testid={`time-saved-row-${item.actionType}-minutes`}
                      className="px-3 py-2 text-right font-medium tabular-nums text-white"
                    >
                      {formatMinutes(item.minutesSaved)}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Small bars: minutes saved per action (skips zero-contribution actions). */}
      {chartData.length > 0 ? (
        <div className="mt-4 h-44 rounded-[13px] bg-white/10 p-2 backdrop-blur-sm">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} layout="vertical" margin={{ left: 24, right: 40, top: 4 }}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="rgba(255,255,255,0.18)" />
              <XAxis type="number" hide />
              <YAxis
                type="category"
                dataKey="label"
                width={120}
                tickLine={false}
                axisLine={false}
                tick={{ fill: "rgba(255,255,255,0.85)", fontSize: 12 }}
              />
              <Tooltip
                formatter={(value: number) => formatMinutes(value)}
                contentStyle={{
                  borderRadius: 8,
                  border: "1px solid rgba(255,255,255,0.18)",
                  background: "#1a1726",
                  color: "#ece9fb",
                  fontSize: 12,
                }}
              />
              <Bar dataKey="minutes" name="Minutes saved" fill="#ece9fb" radius={[0, 4, 4, 0]}>
                <LabelList dataKey="minutes" position="right" fill="#ffffff" />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      ) : null}

      {/* Active baseline map — makes the before/after claim transparent (FR-13). */}
      <div
        data-testid="time-saved-baseline"
        className="mt-4 overflow-hidden rounded-[13px] border border-white/15 bg-white/5 backdrop-blur-sm"
      >
        <p className="px-3 pt-2 text-xs font-semibold uppercase tracking-wide text-white/65">
          How this is calculated
        </p>
        <p className="px-3 pb-2 text-xs text-white/75">
          Manual vs assisted minutes per action. Saved = count × (manual − assisted).
        </p>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs uppercase tracking-wide text-white/65">
              <th scope="col" className="px-3 py-1.5 font-medium">
                Action
              </th>
              <th scope="col" className="px-3 py-1.5 text-right font-medium">
                Manual
              </th>
              <th scope="col" className="px-3 py-1.5 text-right font-medium">
                Assisted
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/10">
            {baselines.length === 0 ? (
              <tr data-testid="time-saved-baseline-empty">
                <td colSpan={3} className="px-3 py-3 text-center text-white/75">
                  No baselines configured.
                </td>
              </tr>
            ) : (
              baselines.map((baseline) => (
                <tr
                  key={baseline.actionType}
                  data-testid={`time-saved-baseline-${baseline.actionType}`}
                >
                  <th
                    scope="row"
                    className="px-3 py-1.5 text-left font-normal text-white"
                  >
                    {actionTypeLabel(baseline.actionType)}
                  </th>
                  <td
                    data-testid={`time-saved-baseline-${baseline.actionType}-manual`}
                    className="px-3 py-1.5 text-right tabular-nums text-white/75"
                  >
                    {formatMinutes(baseline.manualMinutes)}
                  </td>
                  <td
                    data-testid={`time-saved-baseline-${baseline.actionType}-assisted`}
                    className="px-3 py-1.5 text-right tabular-nums text-white/75"
                  >
                    {formatMinutes(baseline.assistedMinutes)}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
