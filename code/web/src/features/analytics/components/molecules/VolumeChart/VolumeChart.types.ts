import type { VolumePoint } from "../../../types/analytics.types";

export interface VolumeChartProps {
  /** The day-by-day conversation volume series, oldest first. */
  volumeOverTime: VolumePoint[];
}
