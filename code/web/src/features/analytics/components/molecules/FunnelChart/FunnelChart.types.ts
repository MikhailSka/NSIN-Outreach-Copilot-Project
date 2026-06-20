import type { FunnelStage } from "../../../types/analytics.types";

export interface FunnelChartProps {
  /** The 7 pipeline stages in funnel order, each with its count. */
  funnel: FunnelStage[];
}
