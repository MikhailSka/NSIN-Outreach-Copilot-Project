import type { CSSProperties } from "react";

import { humanizeStage } from "../../../lib/labels";

import type { FunnelChartProps } from "./FunnelChart.types";

/** CSS background for a stage bar by its key. */
function stageBarStyle(stage: string): CSSProperties {
  switch (stage) {
    case "interview":
      return { background: "var(--color-good)" };
    case "offer":
      return { background: "var(--color-warn)" };
    case "closed":
      return { background: "var(--color-muted-soft)" };
    default:
      // new / researching / replied / in_conversation → accent gradient
      return {
        background:
          "linear-gradient(135deg, var(--color-accent-bright) 0%, var(--color-accent) 100%)",
      };
  }
}

/** Dot color matching the bar fill. */
function stageDotStyle(stage: string): CSSProperties {
  switch (stage) {
    case "interview":
      return { background: "var(--color-good)" };
    case "offer":
      return { background: "var(--color-warn)" };
    case "closed":
      return { background: "var(--color-muted-soft)" };
    default:
      return { background: "var(--color-accent)" };
  }
}

/**
 * FR-13 pipeline funnel — pure CSS horizontal bars, no Recharts. One row per
 * stage in funnel order; bar width proportional to count. Empty state when all
 * counts are 0.
 */
export function FunnelChart({ funnel }: FunnelChartProps) {
  const maxCount = Math.max(...funnel.map((s) => s.count), 1);
  const allEmpty = funnel.every((s) => s.count === 0);

  return (
    <section
      data-testid="analytics-funnel"
      className="glass rounded-[18px] p-[22px]"
    >
      <h2 className="mb-1 text-base font-bold tracking-[-0.2px] text-fg">Pipeline funnel</h2>
      <p className="mb-4 text-[13px] text-[color:var(--color-muted)]">
        How opportunities flow from first contact to offer
      </p>

      {allEmpty ? (
        <p className="text-sm text-[color:var(--color-muted)]">No pipeline data yet.</p>
      ) : (
        <div className="flex flex-col gap-3">
          {funnel.map((s) => {
            const widthPct = (s.count / maxCount) * 100;
            const barStyle = stageBarStyle(s.stage);
            const dotStyle = stageDotStyle(s.stage);

            return (
              <div
                key={s.stage}
                data-testid={`funnel-row-${s.stage}`}
                className="flex flex-col gap-1"
              >
                {/* Label row */}
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5">
                    <span
                      className="h-2 w-2 rounded-full"
                      style={dotStyle}
                    />
                    <span className="text-[13px] text-[color:var(--color-muted)]">
                      {humanizeStage(s.stage)}
                    </span>
                  </div>
                  <span className="text-[13px] font-semibold text-[color:var(--color-fg)]">
                    {s.count}
                  </span>
                </div>
                {/* Track */}
                <div className="h-7 overflow-hidden rounded-lg bg-[var(--color-inset)]">
                  <div
                    className="flex h-full items-center rounded-lg pl-3 text-xs font-bold text-white"
                    style={{ ...barStyle, width: `${widthPct}%` }}
                  >
                    {s.count > 0 ? s.count : null}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
