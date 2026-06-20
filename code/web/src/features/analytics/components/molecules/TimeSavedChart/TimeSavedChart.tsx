"use client";

import { formatHours } from "../../../lib/format";

import type { TimeSavedChartProps } from "./TimeSavedChart.types";

/** Format a bar value label: ≥60min → "Xh", else "Xm". */
function barLabel(minutes: number): string {
  if (minutes === 0) return "0";
  if (minutes >= 60) {
    const h = (minutes / 60).toFixed(1).replace(/\.0$/, "");
    return `${h}h`;
  }
  return `${minutes}m`;
}

/** Get a 3-char weekday abbreviation from a "YYYY-MM-DD" string. */
function dayLabel(dateStr: string): string {
  const d = new Date(dateStr);
  return d.toLocaleDateString("en-US", { weekday: "short" });
}

/**
 * FR-13 time-saved bar chart — pure CSS/Tailwind, no Recharts. Renders one
 * vertical bar per day showing minutes saved by the copilot. Empty state when
 * no daily data is present.
 */
export function TimeSavedChart({ byDay, totalMinutes }: TimeSavedChartProps) {
  const maxMinutes = byDay.reduce((m, d) => Math.max(m, d.minutes), 0);

  return (
    <section
      data-testid="analytics-time-saved-chart"
      className="glass rounded-[18px] p-[22px]"
    >
      <h2 className="text-base font-bold tracking-[-0.2px] text-fg">Time saved</h2>
      <p className="mt-1 text-[13px] text-muted">
        Hours of research &amp; drafting the copilot did for you · {formatHours(totalMinutes)} total
      </p>
      <p className="mt-1 text-xs text-[color:var(--color-muted-soft)]">
        Counts only AI work — research, drafting, structuring — not importing or capture.
      </p>

      {byDay.length === 0 ? (
        <p className="mt-6 text-sm text-[color:var(--color-muted)]">No daily data yet.</p>
      ) : (
        <div className="mt-5 flex h-48 items-end gap-2 pt-6">
          {byDay.map((point, index) => {
            const heightPct =
              maxMinutes > 0 ? Math.max((point.minutes / maxMinutes) * 100, point.minutes > 0 ? 4 : 0) : 0;
            return (
              <div
                key={point.date}
                data-testid={`time-saved-bar-${index}`}
                className="flex flex-1 flex-col items-center gap-1"
              >
                {/* Value label above bar */}
                <span className="text-[11px] text-[color:var(--color-muted)]">
                  {barLabel(point.minutes)}
                </span>
                {/* Bar */}
                <div
                  className="accent-grad w-full rounded-t-lg"
                  style={{ height: `${heightPct}%`, minHeight: point.minutes > 0 ? "4px" : "0" }}
                  aria-label={`${barLabel(point.minutes)} on ${point.date}`}
                />
                {/* Day label below bar */}
                <span className="text-[11px] text-[color:var(--color-muted-soft)]">
                  {dayLabel(point.date)}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
