import type { TimeSavedPoint } from "../../../types/analytics.types";

export interface TimeSavedChartProps {
  /** Per-day time-saved data points for the bar chart. */
  byDay: TimeSavedPoint[];
  /** Total minutes saved for the subtitle. */
  totalMinutes: number;
}
