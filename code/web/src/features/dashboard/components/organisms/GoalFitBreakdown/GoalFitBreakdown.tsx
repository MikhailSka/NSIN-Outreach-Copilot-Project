import type { GoalFitCounts } from "../../../types/dashboard.types";

const bars = [
  { key: "good", label: "Good fit", color: "var(--color-good)" },
  { key: "maybe", label: "Maybe", color: "var(--color-warn)" },
  { key: "low", label: "Low fit", color: "var(--color-muted-soft)" },
] as const;

interface GoalFitBreakdownProps {
  counts: GoalFitCounts;
}

/**
 * The dashboard's Goal-fit breakdown mini-card (prototype `mini-card`): how the
 * active conversations split across Good fit / Maybe / Low fit, as labelled bars.
 */
export function GoalFitBreakdown({ counts }: GoalFitBreakdownProps) {
  const total = counts.good + counts.maybe + counts.low;

  return (
    <section data-testid="goal-fit-breakdown" className="glass rounded-[18px] p-5">
      <h3 className="mb-4 flex items-center gap-2 text-[15px] font-bold text-fg">
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
          className="h-[18px] w-[18px] text-muted"
        >
          <path d="M3 3v18h18" />
          <rect x="7" y="11" width="3" height="7" rx="1" />
          <rect x="13" y="7" width="3" height="11" rx="1" />
          <rect x="18" y="13" width="3" height="5" rx="1" />
        </svg>
        Goal-fit breakdown
      </h3>

      <div className="space-y-3.5">
        {bars.map(({ key, label, color }) => {
          const value = counts[key];
          const pct = total > 0 ? Math.round((value / total) * 100) : 0;
          return (
            <div key={key} data-testid={`goal-fit-${key}`}>
              <div className="mb-1.5 flex items-center justify-between text-sm">
                <span className="flex items-center gap-2 font-medium text-fg-soft">
                  <span className="h-2 w-2 rounded-full" style={{ background: color }} />
                  {label}
                </span>
                <span className="tabular-nums font-semibold text-fg">{value}</span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-inset">
                <div
                  className="h-full rounded-full transition-[width] duration-500"
                  style={{ width: `${pct}%`, background: color }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
