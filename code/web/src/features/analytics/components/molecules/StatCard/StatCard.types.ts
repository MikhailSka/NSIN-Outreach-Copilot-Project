import type { ReactNode } from "react";

export interface StatCardProps {
  /** Short label describing the metric (e.g. "Total conversations"). */
  label: string;
  /** The headline value, already formatted for display. */
  value: ReactNode;
  /** Optional supporting caption shown beneath the value. */
  caption?: string;
  /**
   * Optional UI-kit `.stat-ico` glyph (a ~23px SVG) rendered in the 46px
   * violet-glass icon tile, matching the dashboard StatsStrip stat tiles.
   */
  icon?: ReactNode;
  /** Override the default test id so distinct cards are addressable. */
  "data-testid"?: string;
}
