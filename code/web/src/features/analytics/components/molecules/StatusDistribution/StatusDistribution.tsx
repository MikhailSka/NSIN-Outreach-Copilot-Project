import { statusColors, statusLabels } from "../../../lib/labels";

import type { StatusDistributionProps } from "./StatusDistribution.types";

/**
 * FR-13 status distribution: how many conversations sit in each status. Rendered
 * as a labelled list with a proportional bar per status — no Recharts, so it
 * never clips and never divides by zero (the bar collapses to 0% when empty).
 */
export function StatusDistribution({ statusDistribution }: StatusDistributionProps) {
  const max = statusDistribution.reduce((acc, slice) => Math.max(acc, slice.count), 0);

  return (
    <section
      data-testid="analytics-status-distribution"
      className="glass overflow-hidden rounded-[18px] p-[22px]"
    >
      <h2 className="mb-4 text-base font-bold tracking-[-0.2px] text-fg">Status distribution</h2>
      <ul className="space-y-3">
        {statusDistribution.map((slice) => {
          const widthPct = max > 0 ? Math.round((slice.count / max) * 100) : 0;
          return (
            <li
              key={slice.status}
              data-testid={`status-row-${slice.status}`}
              className="grid grid-cols-[6rem_1fr_2.5rem] items-center gap-3 text-sm"
            >
              <span className="font-medium text-fg-soft">{statusLabels[slice.status]}</span>
              <span className="h-2.5 w-full overflow-hidden rounded-full bg-inset">
                <span
                  className="block h-full rounded-full"
                  style={{ width: `${widthPct}%`, backgroundColor: statusColors[slice.status] }}
                />
              </span>
              <span
                data-testid={`status-count-${slice.status}`}
                className="text-right font-semibold text-fg"
              >
                {slice.count}
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
